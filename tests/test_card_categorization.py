from __future__ import annotations

import csv
import shutil
import sqlite3
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from finance_mvp.cards.categorization import categorize_card_processing_result, categorize_cards
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.categorization.web_enrichment import OptionalWebMerchantEnricher, normalize_enrichment_result
from finance_mvp.cards.discovery import inspect_card_discovery
from finance_mvp.cards.models import (
    CardCategorizationResult,
    CardCsvRow,
    CardDocumentComparison,
    CardImportOverlapSummary,
    CardImportResult,
    CardPdfAudit,
    CardProcessingResult,
    CardStatementFileSet,
    CardStatementMetadata,
)
from finance_mvp.cards.service import process_card_statement
from tests.support import repo_scratch_dir


def make_card_row(
    row_number: int,
    description: str,
    signed_amount: str,
    *,
    row_type: str,
    merchant: str | None = None,
    merchant_category: str | None = None,
    cardholder_name: str | None = None,
) -> CardCsvRow:
    amount = abs(Decimal(signed_amount))
    return CardCsvRow(
        source_row_number=row_number,
        issuer_name="Swisscard",
        source_format="swisscard_csv_v1",
        account_number=None,
        card_account_identifier=None,
        card_product=None,
        cardholder_name=cardholder_name,
        card_number_mask="3776 62**** *4241",
        purchase_date=date(2026, 3, 1),
        booking_date=date(2026, 3, 1),
        description=description,
        raw_description=description,
        merchant=merchant,
        amount=amount,
        signed_amount=Decimal(signed_amount),
        currency="CHF",
        original_currency=None,
        original_amount=None,
        exchange_rate=None,
        debit_credit_indicator="Credit" if Decimal(signed_amount) > 0 else "Debit",
        status="Posted",
        sector=merchant_category,
        merchant_category=merchant_category,
        registered_category=None,
        row_type=row_type,
        original_order_index=row_number - 1,
    )


def make_card_processing_result(rows: tuple[CardCsvRow, ...]) -> CardProcessingResult:
    statement = CardStatementFileSet(
        statement_key="202603_SCinvoice_test_20260304",
        period_key="202603",
        issuer_code="SCinvoice",
        issuer_name="Swisscard",
        csv_path=Path("cards/202603_SCinvoice.csv"),
        pdf_path=Path("cards/202603_SCinvoice.pdf"),
    )
    metadata = CardStatementMetadata(
        statement_key=statement.statement_key,
        period_key="202603",
        issuer_code="SCinvoice",
        issuer_name="Swisscard",
        source_format="swisscard_csv_v1",
        statement_period_start=date(2026, 2, 1),
        statement_period_end=date(2026, 3, 4),
        statement_date=date(2026, 3, 4),
        due_date=date(2026, 3, 20),
        debit_date=None,
        account_holder="Test Holder",
        account_number=None,
        card_account_identifier="40007633163",
        card_product="Swiss Miles & More Gold",
        currency="CHF",
        previous_balance=Decimal("0.00"),
        payment_amount=Decimal("0.00"),
        new_transactions_total=sum(-row.signed_amount for row in rows if row.row_type not in {"opening_balance", "payment"}),
        statement_total_amount=sum(-row.signed_amount for row in rows if row.row_type not in {"opening_balance", "payment"}),
    )
    comparison = CardDocumentComparison(
        issuer_name="Swisscard",
        statement_key=statement.statement_key,
        pdf_statement_total_amount=None,
        csv_statement_total_amount=metadata.statement_total_amount,
        pdf_previous_balance=None,
        csv_previous_balance=metadata.previous_balance,
        pdf_payment_amount=None,
        csv_payment_amount=metadata.payment_amount,
        pdf_new_transactions_total=None,
        csv_new_transactions_total=metadata.new_transactions_total,
        pdf_row_count_hint=None,
        csv_row_count=len(rows),
        row_type_counts={},
        cardholder_counts={},
    )
    return CardProcessingResult(
        statement=statement,
        metadata=metadata,
        pdf_audit=CardPdfAudit(
            issuer_name="Swisscard",
            page_count=1,
            extracted_text_characters=0,
            statement_period_start=metadata.statement_period_start,
            statement_period_end=metadata.statement_period_end,
            statement_date=metadata.statement_date,
            due_date=metadata.due_date,
            debit_date=metadata.debit_date,
            account_holder=metadata.account_holder,
            account_number=metadata.account_number,
            card_account_identifier=metadata.card_account_identifier,
            card_product=metadata.card_product,
            currency=metadata.currency,
            previous_balance=metadata.previous_balance,
            payment_amount=metadata.payment_amount,
            new_transactions_total=metadata.new_transactions_total,
            statement_total_amount=metadata.statement_total_amount,
            minimum_payment=None,
        ),
        transactions=rows,
        document_comparison=comparison,
        output_directory=Path("cards/output") / statement.statement_key,
        import_result=CardImportResult(
            statement_id=1,
            import_run_id=1,
            processing_status="completed",
            duplicate_status="ingested",
            total_rows=len(rows),
            inserted_transactions=len(rows),
            duplicate_transactions=0,
            overlap_summary=CardImportOverlapSummary(
                duplicate_statement_detected=False,
                overlap_type="ingested",
                duplicate_rows_detected=0,
                inserted_rows=len(rows),
                has_prior_history=False,
                statement_key=statement.statement_key,
            ),
        ),
    )


class CardCategorizationTests(unittest.TestCase):
    def _copy_statement_pair(self, cards_root: Path, stem: str) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        shutil.copy(repo_root / "cards" / f"{stem}.csv", cards_root / f"{stem}.csv")
        shutil.copy(repo_root / "cards" / f"{stem}.pdf", cards_root / f"{stem}.pdf")

    def test_purchase_row_uses_existing_rule_engine_safely(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_card_processing_result(
                (make_card_row(1, "SBB MOBILE APPLE PAY, BERN", "-17.20", row_type="purchase", merchant="SBB"),)
            )

            categorized = categorize_card_processing_result(result, tmpdir)
            assignment = categorized.categorization_result.assignments[0]

            self.assertEqual("Transport", assignment.category)
            self.assertEqual("Public Transport", assignment.subcategory)
            self.assertEqual("local_rule", assignment.categorization_source)
            self.assertTrue(assignment.eligible_for_categorization)

    def test_refund_row_preserves_refund_semantics_while_categorizing(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_card_processing_result(
                (make_card_row(1, "Migros M Gorenmatt Binningen CHE", "10.85", row_type="refund", merchant="Migros"),)
            )

            categorized = categorize_card_processing_result(result, tmpdir)
            assignment = categorized.categorization_result.assignments[0]

            self.assertEqual("Groceries", assignment.category)
            self.assertEqual("refund", assignment.row_type)
            self.assertIn("refund row preserved explicitly", assignment.categorization_reason)
            self.assertTrue(assignment.eligible_for_categorization)

    def test_fee_rows_categorize_as_fees(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_card_processing_result(
                (make_card_row(1, "1.75% CHF SURCHARGE ABROAD", "-0.75", row_type="fee"),)
            )

            categorized = categorize_card_processing_result(result, tmpdir)
            assignment = categorized.categorization_result.assignments[0]

            self.assertEqual("Fees", assignment.category)
            self.assertEqual("fee", assignment.payment_type)
            self.assertTrue(assignment.eligible_for_categorization)

    def test_payment_and_opening_balance_rows_are_excluded_from_normal_spending(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_card_processing_result(
                (
                    make_card_row(1, "Balance brought forward", "-2357.00", row_type="opening_balance"),
                    make_card_row(2, "DIRECT DEBIT", "2357.00", row_type="payment"),
                    make_card_row(3, "ADJUSTMENT BALANCE TRANSFER", "300.00", row_type="adjustment"),
                )
            )

            categorized = categorize_card_processing_result(result, tmpdir)
            assignments = categorized.categorization_result.assignments

            self.assertEqual("Transfers", assignments[0].category)
            self.assertEqual("Opening Balance", assignments[0].subcategory)
            self.assertFalse(assignments[0].eligible_for_categorization)
            self.assertEqual("Transfers", assignments[1].category)
            self.assertFalse(assignments[1].eligible_for_categorization)
            self.assertEqual("Other", assignments[2].category)
            self.assertEqual("Adjustment", assignments[2].subcategory)
            self.assertFalse(assignments[2].eligible_for_categorization)

    def test_ubs_multi_cardholder_outputs_are_written(self) -> None:
        with repo_scratch_dir() as tmpdir:
            cards_root = tmpdir / "cards"
            cards_root.mkdir()
            self._copy_statement_pair(cards_root, "202603_UBSCCinvoice")

            statement = inspect_card_discovery(cards_root).valid_statements[0]
            result = process_card_statement(statement, cards_root)
            categorized = categorize_card_processing_result(result, cards_root)

            self.assertIsInstance(categorized.categorization_result, CardCategorizationResult)
            self.assertTrue((categorized.output_directory / "categorized_card_transactions.csv").exists())
            self.assertTrue((categorized.output_directory / "card_categorization_report.json").exists())
            self.assertTrue((categorized.output_directory / "categorization_review_queue.csv").exists())
            self.assertGreaterEqual(
                len({item.cardholder_name for item in categorized.categorization_result.assignments if item.cardholder_name}),
                2,
            )

            with (categorized.output_directory / "categorized_card_transactions.csv").open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            cardholders = {row["cardholder_name"] for row in rows if row["cardholder_name"]}
            self.assertIn("LEANDRO DE", cardholders)
            self.assertIn("C. NUNES ALMEIDA", cardholders)

    def test_safe_rerun_keeps_card_assignment_count_stable(self) -> None:
        with repo_scratch_dir() as tmpdir:
            cards_root = tmpdir / "cards"
            cards_root.mkdir()
            self._copy_statement_pair(cards_root, "202603_SCinvoice")

            first = categorize_cards(cards_root)
            second = categorize_cards(cards_root)

            connection = sqlite3.connect(cards_root / "card_categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                assignment_count = connection.execute("SELECT COUNT(*) AS count FROM category_assignments").fetchone()["count"]
            finally:
                connection.close()

            self.assertEqual(1, len(first))
            self.assertEqual(1, len(second))
            self.assertEqual(len(first[0].categorization_result.assignments), int(assignment_count))
            self.assertEqual(
                [item.transaction_key for item in first[0].categorization_result.assignments],
                [item.transaction_key for item in second[0].categorization_result.assignments],
            )

    def test_auto_card_review_queue_generates_pending_suggestions_without_duplicates(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_card_processing_result((make_card_row(1, "PureGym AG Volketswil CHE", "-95.00", row_type="purchase"),))

            first = categorize_card_processing_result(
                result,
                tmpdir,
                review_web_enricher=OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: normalize_enrichment_result(
                        lookup_key=lookup_key,
                        canonical_merchant="PureGym AG",
                        payment_type="card",
                        category="Health",
                        subcategory="",
                        confidence="0.84",
                        provider_name="fake-web",
                    )
                ),
            )
            second = categorize_card_processing_result(
                result,
                tmpdir,
                review_web_enricher=OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: normalize_enrichment_result(
                        lookup_key=lookup_key,
                        canonical_merchant="PureGym AG",
                        payment_type="card",
                        category="Health",
                        subcategory="",
                        confidence="0.84",
                        provider_name="fake-web",
                    )
                ),
            )

            repository = CategorizationRepository(tmpdir / "card_categorization.sqlite3")
            suggestions = repository.list_web_suggestions(source_domain="card", batch_reference=result.metadata.statement_key)

            self.assertEqual(1, len(suggestions))
            self.assertEqual("pending", suggestions[0].review_status)
            self.assertTrue((first.output_directory / "categorization_review_queue.csv").exists())
            self.assertTrue((second.output_directory / "categorization_review_queue.csv").exists())


if __name__ == "__main__":
    unittest.main()
