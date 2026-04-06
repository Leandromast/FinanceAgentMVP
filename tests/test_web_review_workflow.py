from __future__ import annotations

import csv
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from finance_mvp.cards.categorization import categorize_card_processing_result
from finance_mvp.cards.models import (
    CardCsvRow,
    CardDocumentComparison,
    CardImportOverlapSummary,
    CardImportResult,
    CardPdfAudit,
    CardProcessingResult,
    CardStatementFileSet,
    CardStatementMetadata,
)
from finance_mvp.categorization.services import categorize_reconciled_transactions
from finance_mvp.categorization.web_enrichment import OptionalWebMerchantEnricher, normalize_enrichment_result
from finance_mvp.categorization.web_review import (
    _apply_web_review_csv,
    generate_bank_web_review_candidates_from_result,
    generate_card_web_review_candidates_from_result,
)
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.domain.models import (
    AuditSummary,
    BatchFileSet,
    DocumentComparison,
    NormalizedTransaction,
    PdfAuditData,
    ProcessingResult,
    ReconciliationRow,
    StatementMetadata,
)
from tests.support import repo_scratch_dir


def make_normalized_transaction(
    row_number: int,
    description: str,
    amount: str,
    balance: str,
    *,
    row_type: str = "other",
    excluded_from_analytics: bool = False,
) -> NormalizedTransaction:
    actual_date = date(2026, 1, min(row_number, 28))
    signed_amount = Decimal(amount)
    return NormalizedTransaction(
        source_row_number=row_number,
        booking_date=actual_date,
        value_date=actual_date,
        trade_date=actual_date,
        raw_description=description,
        counterparty_guess=description,
        debit=abs(signed_amount) if signed_amount < 0 else Decimal("0.00"),
        credit=signed_amount if signed_amount > 0 else Decimal("0.00"),
        signed_amount=signed_amount,
        running_balance=Decimal(balance),
        row_type=row_type,
        transaction_number=f"TX{row_number}",
        excluded_from_analytics=excluded_from_analytics,
        original_order_index=row_number - 1,
    )


def make_processing_result(
    transactions: tuple[NormalizedTransaction, ...],
    *,
    batch_date: str = "20260403",
) -> ProcessingResult:
    metadata = StatementMetadata(
        account_number="1",
        iban="CH000",
        period_from=date(2026, 1, 1),
        period_until=date(2026, 1, 31),
        opening_balance=Decimal("1000.00"),
        closing_balance=transactions[-1].running_balance if transactions else Decimal("1000.00"),
        currency="CHF",
        transaction_count=len(transactions),
    )
    reconciliation_rows = tuple(
        ReconciliationRow(
            transaction=transaction,
            expected_balance=transaction.running_balance,
            reconciliation_difference=Decimal("0.00"),
            reconciliation_status="matched",
        )
        for transaction in transactions
    )
    comparison = DocumentComparison(
        csv_period_from=metadata.period_from,
        csv_period_until=metadata.period_until,
        pdf_created_on=date(2026, 2, 1),
        csv_closing_balance=metadata.closing_balance,
        pdf_current_balance=metadata.closing_balance,
        csv_opening_balance=metadata.opening_balance,
        pdf_opening_balance_row_amount=metadata.opening_balance,
        csv_transaction_count=len(transactions),
        normalized_transaction_count=len(transactions),
        opening_balance_row_count=0,
        iban_match=True,
        closing_balance_match=True,
        opening_balance_match=True,
    )
    audit_summary = AuditSummary(
        batch_date=batch_date,
        selected_csv=Path(f"bank/{batch_date}transactions.csv"),
        selected_pdf=Path(f"bank/{batch_date}transactions.pdf"),
        metadata=metadata,
        pdf_audit=PdfAuditData(page_count=1, created_on=date(2026, 2, 1), current_balance=metadata.closing_balance, iban="CH000"),
        document_comparison=comparison,
        anomaly_count=0,
        reconciliation_failures=0,
        valid_running_balances=len(transactions),
        total_transactions=len(transactions),
    )
    return ProcessingResult(
        batch=BatchFileSet(
            batch_date=batch_date,
            csv_path=Path(f"bank/{batch_date}transactions.csv"),
            pdf_path=Path(f"bank/{batch_date}transactions.pdf"),
        ),
        metadata=metadata,
        transactions=transactions,
        reconciliation_rows=reconciliation_rows,
        anomalies=(),
        pdf_audit=PdfAuditData(page_count=1, created_on=date(2026, 2, 1), current_balance=metadata.closing_balance, iban="CH000"),
        document_comparison=comparison,
        audit_summary=audit_summary,
        output_directory=Path("bank/output") / batch_date,
    )


def make_card_row(
    row_number: int,
    description: str,
    signed_amount: str,
    *,
    row_type: str,
) -> CardCsvRow:
    amount = abs(Decimal(signed_amount))
    return CardCsvRow(
        source_row_number=row_number,
        issuer_name="Swisscard",
        source_format="swisscard_csv_v1",
        account_number=None,
        card_account_identifier=None,
        card_product=None,
        cardholder_name=None,
        card_number_mask="3776 62**** *4241",
        purchase_date=date(2026, 3, 1),
        booking_date=date(2026, 3, 1),
        description=description,
        raw_description=description,
        merchant=None,
        amount=amount,
        signed_amount=Decimal(signed_amount),
        currency="CHF",
        original_currency=None,
        original_amount=None,
        exchange_rate=None,
        debit_credit_indicator="Credit" if Decimal(signed_amount) > 0 else "Debit",
        status="Posted",
        sector=None,
        merchant_category=None,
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
        period_key=statement.period_key,
        issuer_code=statement.issuer_code,
        issuer_name=statement.issuer_name,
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


class WebReviewWorkflowTests(unittest.TestCase):
    def test_bank_uncategorized_row_generates_pending_web_suggestion(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_processing_result((make_normalized_transaction(1, "Debit card payment Mystery Vendor AG", "-18.00", "982.00"),))
            categorized = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": categorized})

            summary = generate_bank_web_review_candidates_from_result(
                tmpdir,
                result,
                web_enricher=OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: normalize_enrichment_result(
                        lookup_key=lookup_key,
                        canonical_merchant="Mystery Vendor AG",
                        payment_type="card",
                        category="Shopping",
                        subcategory="",
                        confidence="0.83",
                        provider_name="fake-web",
                        inferred_business_type="retail",
                        inferred_website="https://example.com/mystery",
                    )
                ),
                allow_live_lookup=True,
            )

            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            suggestions = repository.list_web_suggestions(source_domain="bank", batch_reference="20260403")
            self.assertEqual(1, summary["pending_count"])
            self.assertEqual(1, len(suggestions))
            self.assertEqual("Shopping", suggestions[0].suggested_category)
            self.assertEqual("pending", suggestions[0].review_status)
            self.assertTrue((Path(summary["output_path"])).exists())

    def test_card_uncategorized_row_generates_pending_web_suggestion(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_card_processing_result((make_card_row(1, "PureGym AG Volketswil CHE", "-95.00", row_type="purchase"),))
            categorized = categorize_card_processing_result(result, tmpdir)

            summary = generate_card_web_review_candidates_from_result(
                tmpdir,
                categorized,
                web_enricher=OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: normalize_enrichment_result(
                        lookup_key=lookup_key,
                        canonical_merchant="PureGym AG",
                        payment_type="card",
                        category="Health",
                        subcategory="",
                        confidence="0.81",
                        provider_name="fake-web",
                        inferred_business_type="fitness_club",
                    )
                ),
                allow_live_lookup=True,
            )

            repository = CategorizationRepository(tmpdir / "card_categorization.sqlite3")
            suggestions = repository.list_web_suggestions(source_domain="card", batch_reference=result.metadata.statement_key)
            self.assertEqual(1, summary["pending_count"])
            self.assertEqual(1, len(suggestions))
            self.assertEqual("PureGym AG", suggestions[0].suggested_merchant)
            self.assertEqual("Health", suggestions[0].suggested_category)

    def test_ineligible_rows_do_not_trigger_web_lookup(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_processing_result((make_normalized_transaction(1, "Transfer to Savings", "-150.00", "850.00"),))
            categorized = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": categorized})
            calls: list[str] = []

            summary = generate_bank_web_review_candidates_from_result(
                tmpdir,
                result,
                web_enricher=OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: calls.append(raw_description) or None
                ),
                allow_live_lookup=True,
            )

            self.assertEqual([], calls)
            self.assertEqual(0, summary["candidate_input_count"])
            self.assertEqual(0, summary["suggestion_row_count"])

    def test_validated_suggestion_promotes_local_knowledge(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor AG", "-18.00", "982.00")
            result = make_processing_result((transaction,))
            categorized = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": categorized})
            summary = generate_bank_web_review_candidates_from_result(
                tmpdir,
                result,
                web_enricher=OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: normalize_enrichment_result(
                        lookup_key=lookup_key,
                        canonical_merchant="Mystery Vendor AG",
                        payment_type="card",
                        category="Shopping",
                        subcategory="",
                        confidence="0.91",
                        provider_name="fake-web",
                    )
                ),
                allow_live_lookup=True,
            )

            csv_path = Path(summary["output_path"])
            rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8", newline="")))
            rows[0]["review_decision"] = "validated"
            rows[0]["review_note"] = "Looks correct"
            with csv_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)

            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            apply_summary = _apply_web_review_csv(repository, csv_path)
            refreshed = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual(1, apply_summary["validated_rows"])
            self.assertGreaterEqual(apply_summary["mapping_promotions"], 1)
            self.assertGreaterEqual(apply_summary["alias_promotions"], 1)
            self.assertGreaterEqual(apply_summary["rule_promotions"], 1)
            self.assertIn(refreshed.assignments[0].category_source, {"local_rule", "merchant_mapping"})
            self.assertEqual("Shopping", refreshed.assignments[0].category)

    def test_rejected_suggestion_is_remembered_and_not_re_emitted(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor AG", "-18.00", "982.00")
            result = make_processing_result((transaction,))
            categorized = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": categorized})
            enricher = OptionalWebMerchantEnricher(
                lambda lookup_key, raw_description: normalize_enrichment_result(
                    lookup_key=lookup_key,
                    canonical_merchant="Mystery Vendor AG",
                    payment_type="card",
                    category="Shopping",
                    subcategory="",
                    confidence="0.83",
                    provider_name="fake-web",
                )
            )
            first_summary = generate_bank_web_review_candidates_from_result(
                tmpdir,
                result,
                web_enricher=enricher,
                allow_live_lookup=True,
            )
            csv_path = Path(first_summary["output_path"])
            rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8", newline="")))
            rows[0]["review_decision"] = "rejected"
            rows[0]["review_note"] = "Bad match"
            with csv_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            _apply_web_review_csv(repository, csv_path)

            second_summary = generate_bank_web_review_candidates_from_result(
                tmpdir,
                result,
                web_enricher=enricher,
                allow_live_lookup=True,
            )
            suggestions = repository.list_web_suggestions(source_domain="bank", batch_reference="20260403")

            self.assertEqual(1, len(suggestions))
            self.assertEqual("rejected", suggestions[0].review_status)
            self.assertEqual(1, second_summary["rejected_suppressed_count"])
            self.assertEqual(0, second_summary["pending_count"])

    def test_validated_suggestions_do_not_reappear_as_pending_on_rerun(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor AG", "-18.00", "982.00")
            result = make_processing_result((transaction,))
            categorized = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": categorized})
            enricher = OptionalWebMerchantEnricher(
                lambda lookup_key, raw_description: normalize_enrichment_result(
                    lookup_key=lookup_key,
                    canonical_merchant="Mystery Vendor AG",
                    payment_type="card",
                    category="Shopping",
                    subcategory="",
                    confidence="0.91",
                    provider_name="fake-web",
                )
            )
            first_summary = generate_bank_web_review_candidates_from_result(
                tmpdir,
                result,
                web_enricher=enricher,
                allow_live_lookup=True,
            )
            csv_path = Path(first_summary["output_path"])
            rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8", newline="")))
            rows[0]["review_decision"] = "validated"
            with csv_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)

            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            _apply_web_review_csv(repository, csv_path)
            refreshed = categorize_reconciled_transactions(result, tmpdir)
            refreshed_result = ProcessingResult(**{**result.__dict__, "categorization_result": refreshed})
            second_summary = generate_bank_web_review_candidates_from_result(
                tmpdir,
                refreshed_result,
                web_enricher=enricher,
                allow_live_lookup=True,
            )

            self.assertIn(refreshed.assignments[0].category_source, {"local_rule", "merchant_mapping"})
            self.assertEqual(0, second_summary["pending_count"])

    def test_unchanged_rows_do_not_generate_duplicate_pending_suggestions(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor AG", "-18.00", "982.00")
            result = make_processing_result((transaction,))
            categorized = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": categorized})
            enricher = OptionalWebMerchantEnricher(
                lambda lookup_key, raw_description: normalize_enrichment_result(
                    lookup_key=lookup_key,
                    canonical_merchant="Mystery Vendor AG",
                    payment_type="card",
                    category="Shopping",
                    subcategory="",
                    confidence="0.83",
                    provider_name="fake-web",
                )
            )

            generate_bank_web_review_candidates_from_result(
                tmpdir,
                result,
                web_enricher=enricher,
                allow_live_lookup=True,
            )
            second_summary = generate_bank_web_review_candidates_from_result(
                tmpdir,
                result,
                web_enricher=enricher,
                allow_live_lookup=True,
            )
            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            suggestions = repository.list_web_suggestions(source_domain="bank", batch_reference="20260403")

            self.assertEqual(1, len(suggestions))
            self.assertEqual(1, second_summary["pending_count"])

    def test_validated_card_suggestion_promotes_alias_back_into_card_categorization(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_card_processing_result((make_card_row(1, "PureGym AG Volketswil CHE", "-95.00", row_type="purchase"),))
            categorized = categorize_card_processing_result(result, tmpdir)
            summary = generate_card_web_review_candidates_from_result(
                tmpdir,
                categorized,
                web_enricher=OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: normalize_enrichment_result(
                        lookup_key=lookup_key,
                        canonical_merchant="PureGym AG",
                        payment_type="card",
                        category="Health",
                        subcategory="",
                        confidence="0.88",
                        provider_name="fake-web",
                    )
                ),
                allow_live_lookup=True,
            )

            csv_path = Path(summary["output_path"])
            rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8", newline="")))
            rows[0]["review_decision"] = "validated"
            with csv_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)

            repository = CategorizationRepository(tmpdir / "card_categorization.sqlite3")
            apply_summary = _apply_web_review_csv(repository, csv_path)
            refreshed = categorize_card_processing_result(result, tmpdir)
            refreshed_assignment = refreshed.categorization_result.assignments[0]

            self.assertEqual(1, apply_summary["validated_rows"])
            self.assertEqual("Health", refreshed_assignment.category)
            self.assertEqual("merchant_mapping", refreshed_assignment.categorization_source)


if __name__ == "__main__":
    unittest.main()
