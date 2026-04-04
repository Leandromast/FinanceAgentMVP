from __future__ import annotations

import sqlite3
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from finance_mvp.categorization.services import categorize_reconciled_transactions
from finance_mvp.domain.models import (
    AuditSummary,
    BatchFileSet,
    CategorizationResult,
    CategorizedTransaction,
    DocumentComparison,
    NormalizedTransaction,
    PdfAuditData,
    ProcessingResult,
    ReconciliationRow,
    StatementMetadata,
)
from finance_mvp.historical.service import (
    LEGACY_FINGERPRINT_VERSION,
    STABLE_FINGERPRINT_VERSION,
    build_transaction_fingerprint,
    list_import_history,
    persist_historical_ledger,
    run_historical_deduplication_maintenance,
)
from tests.support import repo_scratch_dir


def make_transaction(
    row_number: int,
    description: str,
    amount: str,
    balance: str,
    *,
    booking_date: date,
    transaction_number: str | None = None,
    row_type: str = "other",
    excluded_from_analytics: bool = False,
) -> NormalizedTransaction:
    signed_amount = Decimal(amount)
    return NormalizedTransaction(
        source_row_number=row_number,
        booking_date=booking_date,
        value_date=booking_date,
        trade_date=booking_date,
        raw_description=description,
        counterparty_guess=description.split()[0],
        debit=signed_amount if signed_amount < 0 else Decimal("0.00"),
        credit=signed_amount if signed_amount > 0 else Decimal("0.00"),
        signed_amount=signed_amount,
        running_balance=Decimal(balance),
        row_type=row_type,
        transaction_number=transaction_number,
        excluded_from_analytics=excluded_from_analytics,
        original_order_index=row_number - 1,
    )


def make_result(
    *,
    batch_date: str,
    transactions: tuple[NormalizedTransaction, ...],
    iban: str = "CH9300762011623852957",
    account_number: str = "123456789",
    period_from: date | None = None,
    period_until: date | None = None,
) -> ProcessingResult:
    period_start = period_from or transactions[0].booking_date
    period_end = period_until or transactions[-1].booking_date
    metadata = StatementMetadata(
        account_number=account_number,
        iban=iban,
        period_from=period_start,
        period_until=period_end,
        opening_balance=Decimal("1000.00"),
        closing_balance=transactions[-1].running_balance if transactions else Decimal("1000.00"),
        currency="CHF",
        transaction_count=len(transactions),
    )
    rows = tuple(
        ReconciliationRow(
            transaction=item,
            expected_balance=item.running_balance,
            reconciliation_difference=Decimal("0.00"),
            reconciliation_status="matched",
        )
        for item in transactions
    )
    comparison = DocumentComparison(
        csv_period_from=metadata.period_from,
        csv_period_until=metadata.period_until,
        pdf_created_on=period_end,
        csv_closing_balance=metadata.closing_balance,
        pdf_current_balance=metadata.closing_balance,
        csv_opening_balance=metadata.opening_balance,
        pdf_opening_balance_row_amount=metadata.opening_balance,
        csv_transaction_count=len(transactions),
        normalized_transaction_count=len(transactions),
        opening_balance_row_count=sum(1 for item in transactions if item.row_type == "opening_balance"),
        iban_match=True,
        closing_balance_match=True,
        opening_balance_match=True,
    )
    return ProcessingResult(
        batch=BatchFileSet(
            batch_date=batch_date,
            csv_path=Path(f"bank/{batch_date}transactions.csv"),
            pdf_path=Path(f"bank/{batch_date}transactions.pdf"),
        ),
        metadata=metadata,
        transactions=transactions,
        reconciliation_rows=rows,
        anomalies=(),
        pdf_audit=PdfAuditData(page_count=1, created_on=period_end, current_balance=metadata.closing_balance, iban=iban),
        document_comparison=comparison,
        audit_summary=AuditSummary(
            batch_date=batch_date,
            selected_csv=Path(f"bank/{batch_date}transactions.csv"),
            selected_pdf=Path(f"bank/{batch_date}transactions.pdf"),
            metadata=metadata,
            pdf_audit=PdfAuditData(page_count=1, created_on=period_end, current_balance=metadata.closing_balance, iban=iban),
            document_comparison=comparison,
            anomaly_count=0,
            reconciliation_failures=0,
            valid_running_balances=len(transactions),
            total_transactions=len(transactions),
        ),
        output_directory=Path(f"bank/output/{batch_date}"),
    )


def with_categorization(
    result: ProcessingResult,
    assignments: tuple[CategorizedTransaction, ...],
) -> ProcessingResult:
    categorization_result = CategorizationResult(
        assignments=assignments,
        database_path=Path("bank/categorization.sqlite3"),
    )
    return ProcessingResult(**{**result.__dict__, "categorization_result": categorization_result})


def make_assignment(
    transaction: NormalizedTransaction,
    *,
    canonical_merchant: str,
    payment_type: str,
    transaction_key: str,
    category: str = "Other",
    subcategory: str = "",
) -> CategorizedTransaction:
    return CategorizedTransaction(
        source_row_number=transaction.source_row_number,
        booking_date=transaction.booking_date,
        value_date=transaction.value_date,
        raw_description=transaction.raw_description,
        transaction_number=transaction.transaction_number,
        signed_amount=transaction.signed_amount,
        canonical_merchant=canonical_merchant,
        payment_type=payment_type,
        category=category,
        subcategory=subcategory,
        category_confidence=Decimal("0.85"),
        category_source="local_rule",
        source_detail="Test categorization",
        rule_id=1,
        rule_name="test",
        user_override=False,
        needs_review=False,
        is_recurring_candidate=False,
        excluded_from_categorization=transaction.excluded_from_analytics,
        transaction_key=transaction_key,
    )


class HistoricalLedgerTests(unittest.TestCase):
    def _force_legacy_v1_only_state(self, tmpdir: Path, *, legacy_fingerprint: str) -> None:
        connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
        try:
            connection.execute("UPDATE historical_transactions SET fingerprint = ?", (legacy_fingerprint,))
            connection.execute(
                """
                UPDATE transaction_fingerprints
                SET fingerprint = ?, fingerprint_version = ?
                """,
                (legacy_fingerprint, LEGACY_FINGERPRINT_VERSION),
            )
            connection.commit()
        finally:
            connection.close()

    def test_account_detection_reuses_existing_account_by_iban(self) -> None:
        with repo_scratch_dir() as tmpdir:
            first = make_result(
                batch_date="20260131",
                transactions=(make_transaction(1, "Salary January", "2500.00", "3500.00", booking_date=date(2026, 1, 31)),),
                period_from=date(2026, 1, 1),
                period_until=date(2026, 1, 31),
            )
            second = make_result(
                batch_date="20260228",
                transactions=(make_transaction(1, "Salary February", "2500.00", "6000.00", booking_date=date(2026, 2, 28)),),
                period_from=date(2026, 2, 1),
                period_until=date(2026, 2, 28),
            )

            first_import = persist_historical_ledger(first, tmpdir)
            persist_historical_ledger(first, tmpdir)
            persist_historical_ledger(first, tmpdir)
            second_import = persist_historical_ledger(second, tmpdir)

            self.assertEqual(first_import.account.account_id, second_import.account.account_id)
            self.assertEqual("iban", second_import.account.identity_source)

    def test_batch_registration_persists_batch_metadata_and_counts(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_result(
                batch_date="20260331",
                transactions=(make_transaction(1, "Utility Bill", "-120.00", "880.00", booking_date=date(2026, 3, 31)),),
                period_from=date(2026, 3, 1),
                period_until=date(2026, 3, 31),
            )

            historical = persist_historical_ledger(result, tmpdir)
            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                row = connection.execute("SELECT * FROM import_batches WHERE import_batch_id = ?", (historical.batch_id,)).fetchone()
            finally:
                connection.close()

            self.assertIsNotNone(row)
            self.assertEqual("20260331", row["batch_date"])
            self.assertEqual("bank/20260331transactions.csv", row["csv_path"])
            self.assertEqual("bank/20260331transactions.pdf", row["pdf_path"])
            self.assertEqual("2026-03-01", row["period_start"])
            self.assertEqual("2026-03-31", row["period_end"])
            self.assertEqual(1, row["row_count"])
            self.assertEqual(1, row["inserted_transaction_count"])
            self.assertEqual(0, row["duplicate_transaction_count"])

    def test_historical_transactions_preserve_immutable_reconciliation_fields(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_result(
                batch_date="20260430",
                transactions=(make_transaction(1, "Balance brought forward", "0.00", "1000.00", booking_date=date(2026, 4, 1), row_type="opening_balance", excluded_from_analytics=True),),
                period_from=date(2026, 4, 1),
                period_until=date(2026, 4, 30),
            )

            historical = persist_historical_ledger(result, tmpdir)
            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                row = connection.execute(
                    """
                    SELECT signed_amount, running_balance, row_type, reconciliation_status, reconciliation_difference,
                           excluded_from_analytics
                    FROM historical_transactions
                    WHERE first_seen_batch_id = ?
                    """,
                    (historical.batch_id,),
                ).fetchone()
            finally:
                connection.close()

            self.assertEqual("0.00", row["signed_amount"])
            self.assertEqual("1000.00", row["running_balance"])
            self.assertEqual("opening_balance", row["row_type"])
            self.assertEqual("matched", row["reconciliation_status"])
            self.assertEqual("0.00", row["reconciliation_difference"])
            self.assertEqual(1, row["excluded_from_analytics"])

    def test_duplicate_detection_across_batches_skips_reinsertion(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_transaction(1, "Card payment Migros Basel", "-18.50", "981.50", booking_date=date(2026, 1, 15))
            first = make_result(
                batch_date="20260131",
                transactions=(transaction,),
                period_from=date(2026, 1, 1),
                period_until=date(2026, 1, 31),
            )
            second = make_result(
                batch_date="20260215",
                transactions=(transaction,),
                period_from=date(2026, 1, 10),
                period_until=date(2026, 2, 15),
            )

            persist_historical_ledger(first, tmpdir)
            historical = persist_historical_ledger(second, tmpdir)

            self.assertEqual(0, historical.inserted_transactions)
            self.assertEqual(1, historical.duplicate_transactions)
            self.assertEqual("full_duplicate_batch", historical.overlap_summary.overlap_type)

    def test_overlap_detection_reports_partial_overlap(self) -> None:
        with repo_scratch_dir() as tmpdir:
            january = make_result(
                batch_date="20260131",
                transactions=(make_transaction(1, "Card payment SBB", "-20.00", "980.00", booking_date=date(2026, 1, 20)),),
                period_from=date(2026, 1, 1),
                period_until=date(2026, 1, 31),
            )
            overlap_batch = make_result(
                batch_date="20260228",
                transactions=(
                    make_transaction(1, "Card payment SBB", "-20.00", "980.00", booking_date=date(2026, 1, 20)),
                    make_transaction(2, "Card payment Coop", "-35.00", "945.00", booking_date=date(2026, 2, 10)),
                ),
                period_from=date(2026, 1, 20),
                period_until=date(2026, 2, 28),
            )

            persist_historical_ledger(january, tmpdir)
            historical = persist_historical_ledger(overlap_batch, tmpdir)

            self.assertEqual(1, historical.inserted_transactions)
            self.assertEqual(1, historical.duplicate_transactions)
            self.assertEqual("partial_overlap", historical.overlap_summary.overlap_type)
            self.assertTrue(historical.overlap_summary.overlap_exists)

    def test_duplicate_detection_uses_stable_identity_when_overlap_corrects_row_metadata(self) -> None:
        with repo_scratch_dir() as tmpdir:
            original = NormalizedTransaction(
                source_row_number=1,
                booking_date=None,
                value_date=date(2026, 4, 2),
                trade_date=date(2026, 4, 2),
                raw_description="EINKAUFSZENTRUM GORENMATTBINNINGEN | 20692024-0 09/28; ATM Withdrawal | Transaction no. 9999092BN1809827",
                counterparty_guess="EINKAUFSZENTRUM",
                debit=Decimal("-110.00"),
                credit=Decimal("0.00"),
                signed_amount=Decimal("-110.00"),
                running_balance=Decimal("19169.89"),
                row_type="cash_withdrawal",
                transaction_number="9999092BN1809827",
                excluded_from_analytics=False,
                original_order_index=0,
            )
            corrected = NormalizedTransaction(
                source_row_number=1,
                booking_date=date(2026, 4, 6),
                value_date=date(2026, 4, 2),
                trade_date=date(2026, 4, 2),
                raw_description="EINKAUFSZENTRUM GORENMAT;T | 20692024-0 09/28; ATM Withdrawal | Costs: Cash withdrawal at a non-UBS ATM or Postomat in Switzerland; Transaction no. 9930594BN7923001",
                counterparty_guess="EINKAUFSZENTRUM",
                debit=Decimal("-110.00"),
                credit=Decimal("0.00"),
                signed_amount=Decimal("-110.00"),
                running_balance=Decimal("19169.89"),
                row_type="cash_withdrawal",
                transaction_number="9930594BN7923001",
                excluded_from_analytics=False,
                original_order_index=0,
            )
            first = with_categorization(
                make_result(
                    batch_date="20260403",
                    transactions=(original,),
                    period_from=date(2026, 4, 1),
                    period_until=date(2026, 4, 2),
                ),
                (
                    make_assignment(
                        original,
                        canonical_merchant="Cash Withdrawal",
                        payment_type="cash",
                        transaction_key="old-row",
                    ),
                ),
            )
            second = with_categorization(
                make_result(
                    batch_date="20260404",
                    transactions=(corrected,),
                    period_from=date(2026, 4, 1),
                    period_until=date(2026, 4, 2),
                ),
                (
                    make_assignment(
                        corrected,
                        canonical_merchant="Cash Withdrawal",
                        payment_type="cash",
                        transaction_key="new-row",
                    ),
                ),
            )

            first_import = persist_historical_ledger(first, tmpdir)
            historical = persist_historical_ledger(second, tmpdir)

            self.assertEqual(1, first_import.inserted_transactions)
            self.assertEqual(0, historical.inserted_transactions)
            self.assertEqual(1, historical.duplicate_transactions)
            self.assertEqual("full_duplicate_batch", historical.overlap_summary.overlap_type)

            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                count_row = connection.execute(
                    "SELECT COUNT(*) AS count FROM historical_transactions"
                ).fetchone()
                link_row = connection.execute(
                    """
                    SELECT link_status, duplicate_reason, historical_transaction_id
                    FROM batch_transaction_links
                    WHERE import_batch_id = ?
                    """,
                    (historical.batch_id,),
                ).fetchone()
            finally:
                connection.close()

            self.assertEqual(1, int(count_row["count"]))
            self.assertEqual("duplicate", link_row["link_status"])
            self.assertEqual(1, int(link_row["historical_transaction_id"]))

    def test_v2_backfill_inserts_stable_alias_rows_for_legacy_transactions(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_transaction(
                1,
                "Debit card payment Coop",
                "-35.00",
                "965.00",
                booking_date=date(2026, 4, 3),
            )
            result = with_categorization(
                make_result(
                    batch_date="20260403",
                    transactions=(transaction,),
                    period_from=date(2026, 4, 1),
                    period_until=date(2026, 4, 3),
                ),
                (
                    make_assignment(
                        transaction,
                        canonical_merchant="Coop",
                        payment_type="card",
                        transaction_key="legacy-row",
                        category="Groceries",
                    ),
                ),
            )

            historical = persist_historical_ledger(result, tmpdir)
            self._force_legacy_v1_only_state(tmpdir, legacy_fingerprint="1" * 64)

            run_historical_deduplication_maintenance(tmpdir)

            expected_v2 = build_transaction_fingerprint(historical.account, transaction, result.categorization_result.assignments[0])
            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                v1_count = connection.execute(
                    "SELECT COUNT(*) AS count FROM transaction_fingerprints WHERE fingerprint_version = ?",
                    (LEGACY_FINGERPRINT_VERSION,),
                ).fetchone()
                v2_row = connection.execute(
                    """
                    SELECT historical_transaction_id, fingerprint_version
                    FROM transaction_fingerprints
                    WHERE fingerprint = ?
                    """,
                    (expected_v2,),
                ).fetchone()
            finally:
                connection.close()

            self.assertEqual(1, int(v1_count["count"]))
            self.assertIsNotNone(v2_row)
            self.assertEqual(STABLE_FINGERPRINT_VERSION, v2_row["fingerprint_version"])
            self.assertEqual(1, int(v2_row["historical_transaction_id"]))

    def test_v2_backfill_is_idempotent(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_transaction(
                1,
                "Salary April",
                "5000.00",
                "6000.00",
                booking_date=date(2026, 4, 30),
            )
            result = make_result(
                batch_date="20260430",
                transactions=(transaction,),
                period_from=date(2026, 4, 1),
                period_until=date(2026, 4, 30),
            )

            persist_historical_ledger(result, tmpdir)
            self._force_legacy_v1_only_state(tmpdir, legacy_fingerprint="2" * 64)

            first = run_historical_deduplication_maintenance(tmpdir)
            second = run_historical_deduplication_maintenance(tmpdir)

            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                version_counts = connection.execute(
                    """
                    SELECT fingerprint_version, COUNT(*) AS count
                    FROM transaction_fingerprints
                    GROUP BY fingerprint_version
                    ORDER BY fingerprint_version
                    """
                ).fetchall()
            finally:
                connection.close()

            counts = {row["fingerprint_version"]: int(row["count"]) for row in version_counts}
            self.assertEqual(1, len(first["accounts"]))
            self.assertEqual(1, len(second["accounts"]))
            self.assertEqual(1, counts[LEGACY_FINGERPRINT_VERSION])
            self.assertEqual(1, counts[STABLE_FINGERPRINT_VERSION])

    def test_reimport_after_v2_migration_uses_legacy_data_without_inserting_duplicates(self) -> None:
        with repo_scratch_dir() as tmpdir:
            original = NormalizedTransaction(
                source_row_number=1,
                booking_date=None,
                value_date=date(2026, 4, 2),
                trade_date=date(2026, 4, 2),
                raw_description="EINKAUFSZENTRUM GORENMATTBINNINGEN | 20692024-0 09/28; ATM Withdrawal | Transaction no. 9999092BN1809827",
                counterparty_guess="EINKAUFSZENTRUM",
                debit=Decimal("-110.00"),
                credit=Decimal("0.00"),
                signed_amount=Decimal("-110.00"),
                running_balance=Decimal("19169.89"),
                row_type="cash_withdrawal",
                transaction_number="9999092BN1809827",
                excluded_from_analytics=False,
                original_order_index=0,
            )
            corrected = NormalizedTransaction(
                source_row_number=1,
                booking_date=date(2026, 4, 6),
                value_date=date(2026, 4, 2),
                trade_date=date(2026, 4, 2),
                raw_description="EINKAUFSZENTRUM GORENMAT;T | 20692024-0 09/28; ATM Withdrawal | Costs: Cash withdrawal at a non-UBS ATM or Postomat in Switzerland; Transaction no. 9930594BN7923001",
                counterparty_guess="EINKAUFSZENTRUM",
                debit=Decimal("-110.00"),
                credit=Decimal("0.00"),
                signed_amount=Decimal("-110.00"),
                running_balance=Decimal("19169.89"),
                row_type="cash_withdrawal",
                transaction_number="9930594BN7923001",
                excluded_from_analytics=False,
                original_order_index=0,
            )
            first = with_categorization(
                make_result(
                    batch_date="20260403",
                    transactions=(original,),
                    period_from=date(2026, 4, 1),
                    period_until=date(2026, 4, 2),
                ),
                (
                    make_assignment(
                        original,
                        canonical_merchant="Cash Withdrawal",
                        payment_type="cash",
                        transaction_key="old-row",
                    ),
                ),
            )
            second = with_categorization(
                make_result(
                    batch_date="20260404",
                    transactions=(corrected,),
                    period_from=date(2026, 4, 1),
                    period_until=date(2026, 4, 2),
                ),
                (
                    make_assignment(
                        corrected,
                        canonical_merchant="Cash Withdrawal",
                        payment_type="cash",
                        transaction_key="new-row",
                    ),
                ),
            )

            persist_historical_ledger(first, tmpdir)
            self._force_legacy_v1_only_state(tmpdir, legacy_fingerprint="3" * 64)

            historical = persist_historical_ledger(second, tmpdir)

            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                count_row = connection.execute("SELECT COUNT(*) AS count FROM historical_transactions").fetchone()
                link_row = connection.execute(
                    """
                    SELECT link_status, historical_transaction_id
                    FROM batch_transaction_links
                    WHERE import_batch_id = ?
                    """,
                    (historical.batch_id,),
                ).fetchone()
            finally:
                connection.close()

            self.assertEqual(0, historical.inserted_transactions)
            self.assertEqual(1, historical.duplicate_transactions)
            self.assertEqual(1, int(count_row["count"]))
            self.assertEqual("duplicate", link_row["link_status"])
            self.assertEqual(1, int(link_row["historical_transaction_id"]))

    def test_maintenance_repairs_bad_overlap_rows_and_preserves_categorization_linkage(self) -> None:
        with repo_scratch_dir() as tmpdir:
            original = NormalizedTransaction(
                source_row_number=1,
                booking_date=None,
                value_date=date(2026, 4, 2),
                trade_date=date(2026, 4, 2),
                raw_description="EINKAUFSZENTRUM GORENMATTBINNINGEN | 20692024-0 09/28; ATM Withdrawal | Transaction no. 9999092BN1809827",
                counterparty_guess="EINKAUFSZENTRUM",
                debit=Decimal("-110.00"),
                credit=Decimal("0.00"),
                signed_amount=Decimal("-110.00"),
                running_balance=Decimal("19169.89"),
                row_type="cash_withdrawal",
                transaction_number="9999092BN1809827",
                excluded_from_analytics=False,
                original_order_index=0,
            )
            corrected = NormalizedTransaction(
                source_row_number=1,
                booking_date=date(2026, 4, 6),
                value_date=date(2026, 4, 2),
                trade_date=date(2026, 4, 2),
                raw_description="EINKAUFSZENTRUM GORENMAT;T | 20692024-0 09/28; ATM Withdrawal | Costs: Cash withdrawal at a non-UBS ATM or Postomat in Switzerland; Transaction no. 9930594BN7923001",
                counterparty_guess="EINKAUFSZENTRUM",
                debit=Decimal("-110.00"),
                credit=Decimal("0.00"),
                signed_amount=Decimal("-110.00"),
                running_balance=Decimal("19169.89"),
                row_type="cash_withdrawal",
                transaction_number="9930594BN7923001",
                excluded_from_analytics=False,
                original_order_index=0,
            )
            first = with_categorization(
                make_result(
                    batch_date="20260403",
                    transactions=(original,),
                    period_from=date(2026, 4, 1),
                    period_until=date(2026, 4, 3),
                ),
                (
                    make_assignment(
                        original,
                        canonical_merchant="Cash Withdrawal",
                        payment_type="cash",
                        transaction_key="first-key",
                        category="Groceries",
                    ),
                ),
            )
            second = with_categorization(
                make_result(
                    batch_date="20260404",
                    transactions=(corrected,),
                    period_from=date(2026, 4, 1),
                    period_until=date(2026, 4, 3),
                ),
                (
                    make_assignment(
                        corrected,
                        canonical_merchant="Cash Withdrawal",
                        payment_type="cash",
                        transaction_key="second-key",
                        category="Groceries",
                    ),
                ),
            )

            persist_historical_ledger(first, tmpdir)
            second_import = persist_historical_ledger(second, tmpdir)

            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            try:
                connection.execute("DELETE FROM transaction_fingerprints WHERE fingerprint_version = ?", (STABLE_FINGERPRINT_VERSION,))
                connection.execute(
                    "UPDATE transaction_fingerprints SET fingerprint = ?, fingerprint_version = ? WHERE historical_transaction_id = ?",
                    ("4" * 64, LEGACY_FINGERPRINT_VERSION, 1),
                )
                connection.execute(
                    """
                    INSERT INTO historical_transactions (
                        account_id,
                        first_seen_batch_id,
                        fingerprint,
                        categorization_transaction_key,
                        source_row_number,
                        transaction_number,
                        booking_date,
                        value_date,
                        trade_date,
                        raw_description,
                        counterparty_guess,
                        debit,
                        credit,
                        signed_amount,
                        running_balance,
                        row_type,
                        reconciliation_status,
                        reconciliation_difference,
                        excluded_from_analytics,
                        canonical_merchant,
                        payment_type,
                        category,
                        subcategory,
                        category_confidence,
                        category_source
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        second_import.account.account_id,
                        second_import.batch_id,
                        "5" * 64,
                        "second-key",
                        1,
                        corrected.transaction_number,
                        corrected.booking_date.isoformat(),
                        corrected.value_date.isoformat(),
                        corrected.trade_date.isoformat(),
                        corrected.raw_description,
                        corrected.counterparty_guess,
                        f"{corrected.debit:.2f}",
                        f"{corrected.credit:.2f}",
                        f"{corrected.signed_amount:.2f}",
                        f"{corrected.running_balance:.2f}",
                        corrected.row_type,
                        "matched",
                        "0.00",
                        0,
                        "Cash Withdrawal",
                        "cash",
                        "Groceries",
                        "",
                        "0.85",
                        "local_rule",
                    ),
                )
                duplicate_id = int(connection.execute("SELECT last_insert_rowid()").fetchone()[0])
                connection.execute(
                    """
                    INSERT INTO transaction_fingerprints (
                        account_id,
                        fingerprint,
                        historical_transaction_id,
                        fingerprint_version,
                        duplicate_reason
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        second_import.account.account_id,
                        "5" * 64,
                        duplicate_id,
                        LEGACY_FINGERPRINT_VERSION,
                        "fingerprint_match_existing_transaction",
                    ),
                )
                connection.execute(
                    """
                    UPDATE batch_transaction_links
                    SET historical_transaction_id = ?, link_status = 'inserted', duplicate_reason = NULL
                    WHERE import_batch_id = ?
                    """,
                    (duplicate_id, second_import.batch_id),
                )
                connection.execute(
                    """
                    UPDATE import_batches
                    SET inserted_transaction_count = 1, duplicate_transaction_count = 0, overlap_status = 'date_range_overlap'
                    WHERE import_batch_id = ?
                    """,
                    (second_import.batch_id,),
                )
                connection.commit()
            finally:
                connection.close()

            maintenance = run_historical_deduplication_maintenance(tmpdir)

            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                history_rows = connection.execute(
                    """
                    SELECT historical_transaction_id, record_status, replacement_historical_transaction_id, category,
                           canonical_merchant, payment_type
                    FROM historical_transactions
                    ORDER BY historical_transaction_id
                    """
                ).fetchall()
                batch_row = connection.execute(
                    """
                    SELECT inserted_transaction_count, duplicate_transaction_count, overlap_status
                    FROM import_batches
                    WHERE import_batch_id = ?
                    """,
                    (second_import.batch_id,),
                ).fetchone()
                link_row = connection.execute(
                    """
                    SELECT link_status, historical_transaction_id, duplicate_reason
                    FROM batch_transaction_links
                    WHERE import_batch_id = ?
                    """,
                    (second_import.batch_id,),
                ).fetchone()
                repair_rows = connection.execute(
                    "SELECT COUNT(*) AS count FROM historical_transaction_repairs"
                ).fetchone()
            finally:
                connection.close()

            self.assertEqual(1, len(maintenance["accounts"]))
            self.assertEqual(1, int(repair_rows["count"]))
            self.assertEqual("active", history_rows[0]["record_status"])
            self.assertEqual("duplicate_invalidated", history_rows[1]["record_status"])
            self.assertEqual(1, int(history_rows[1]["replacement_historical_transaction_id"]))
            self.assertEqual("Groceries", history_rows[0]["category"])
            self.assertEqual("Cash Withdrawal", history_rows[0]["canonical_merchant"])
            self.assertEqual("cash", history_rows[0]["payment_type"])
            self.assertEqual(0, int(batch_row["inserted_transaction_count"]))
            self.assertEqual(1, int(batch_row["duplicate_transaction_count"]))
            self.assertEqual("full_duplicate_batch", batch_row["overlap_status"])
            self.assertEqual("duplicate", link_row["link_status"])
            self.assertEqual(1, int(link_row["historical_transaction_id"]))

    def test_reprocessing_same_batch_is_idempotent(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_result(
                batch_date="20260531",
                transactions=(make_transaction(1, "Card payment Bakery", "-12.00", "988.00", booking_date=date(2026, 5, 31)),),
                period_from=date(2026, 5, 1),
                period_until=date(2026, 5, 31),
            )

            first = persist_historical_ledger(result, tmpdir)
            second = persist_historical_ledger(result, tmpdir)

            self.assertEqual(1, first.inserted_transactions)
            self.assertEqual(1, second.inserted_transactions)
            self.assertEqual(0, second.duplicate_transactions)

    def test_gap_detection_reports_possible_gap_between_batches(self) -> None:
        with repo_scratch_dir() as tmpdir:
            first = make_result(
                batch_date="20260131",
                transactions=(make_transaction(1, "Salary January", "3000.00", "4000.00", booking_date=date(2026, 1, 31)),),
                period_from=date(2026, 1, 1),
                period_until=date(2026, 1, 31),
            )
            third = make_result(
                batch_date="20260331",
                transactions=(make_transaction(1, "Salary March", "3000.00", "7000.00", booking_date=date(2026, 3, 31)),),
                period_from=date(2026, 3, 1),
                period_until=date(2026, 3, 31),
            )

            persist_historical_ledger(first, tmpdir)
            historical = persist_historical_ledger(third, tmpdir)

            self.assertTrue(historical.overlap_summary.possible_gap)
            self.assertEqual("possible_gap", historical.overlap_summary.overlap_type)

    def test_historical_persistence_does_not_change_categorization_behavior(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_result(
                batch_date="20260630",
                transactions=(make_transaction(1, "Debit card payment Migros Basel", "-42.00", "958.00", booking_date=date(2026, 6, 30)),),
                period_from=date(2026, 6, 1),
                period_until=date(2026, 6, 30),
            )
            categorized = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": categorized})

            historical = persist_historical_ledger(result, tmpdir)
            history_rows = list_import_history(tmpdir)

            self.assertEqual("Groceries", categorized.assignments[0].category)
            self.assertEqual("local_rule", categorized.assignments[0].category_source)
            self.assertEqual(1, historical.inserted_transactions)
            self.assertEqual(1, len(history_rows))

    def test_duplicate_detection_preserves_existing_historical_categorization_fields(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_transaction(
                1,
                "Debit card payment Migros Basel",
                "-42.00",
                "958.00",
                booking_date=date(2026, 6, 30),
            )
            first = with_categorization(
                make_result(
                    batch_date="20260630",
                    transactions=(transaction,),
                    period_from=date(2026, 6, 1),
                    period_until=date(2026, 6, 30),
                ),
                (
                    make_assignment(
                        transaction,
                        canonical_merchant="Migros",
                        payment_type="card",
                        transaction_key="first-key",
                        category="Groceries",
                    ),
                ),
            )
            second = with_categorization(
                make_result(
                    batch_date="20260701",
                    transactions=(transaction,),
                    period_from=date(2026, 6, 30),
                    period_until=date(2026, 7, 1),
                ),
                (
                    make_assignment(
                        transaction,
                        canonical_merchant="Migros",
                        payment_type="card",
                        transaction_key="second-key",
                        category="Groceries",
                    ),
                ),
            )

            persist_historical_ledger(first, tmpdir)
            historical = persist_historical_ledger(second, tmpdir)

            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                row = connection.execute(
                    """
                    SELECT category, canonical_merchant, payment_type, signed_amount, running_balance,
                           row_type, reconciliation_status, reconciliation_difference
                    FROM historical_transactions
                    """
                ).fetchone()
            finally:
                connection.close()

            self.assertEqual(0, historical.inserted_transactions)
            self.assertEqual(1, historical.duplicate_transactions)
            self.assertEqual("Groceries", row["category"])
            self.assertEqual("Migros", row["canonical_merchant"])
            self.assertEqual("card", row["payment_type"])
            self.assertEqual("-42.00", row["signed_amount"])
            self.assertEqual("958.00", row["running_balance"])
            self.assertEqual("other", row["row_type"])
            self.assertEqual("matched", row["reconciliation_status"])
            self.assertEqual("0.00", row["reconciliation_difference"])


if __name__ == "__main__":
    unittest.main()
