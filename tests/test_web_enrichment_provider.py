from __future__ import annotations

import os
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from finance_mvp.categorization.diagnostics import collect_categorization_diagnostics, generate_enrichment_debug_report
from finance_mvp.categorization.services import CategorizationOptions, categorize_reconciled_transactions
from finance_mvp.categorization.web_enrichment import (
    OptionalWebMerchantEnricher,
    SafeDuckDuckGoMerchantLookupProvider,
    _classify_business_text,
    _classification_override_for_heading,
    describe_search_query_normalization,
)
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
    booking_date: date | None = None,
    row_type: str = "other",
) -> NormalizedTransaction:
    actual_date = booking_date or date(2026, 1, row_number)
    signed_amount = Decimal(amount)
    return NormalizedTransaction(
        source_row_number=row_number,
        booking_date=actual_date,
        value_date=actual_date,
        trade_date=actual_date,
        raw_description=description,
        counterparty_guess=description.split("|")[0].strip(),
        debit=signed_amount if signed_amount < 0 else Decimal("0.00"),
        credit=signed_amount if signed_amount > 0 else Decimal("0.00"),
        signed_amount=signed_amount,
        running_balance=Decimal(balance),
        row_type=row_type,
        transaction_number=f"TX{row_number}",
        excluded_from_analytics=False,
        original_order_index=row_number - 1,
    )


def make_processing_result(transactions: tuple[NormalizedTransaction, ...]) -> ProcessingResult:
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
        batch_date="20260403",
        selected_csv=Path("bank/20260403transactions.csv"),
        selected_pdf=Path("bank/20260403transactions.pdf"),
        metadata=metadata,
        pdf_audit=PdfAuditData(page_count=1, created_on=date(2026, 2, 1), current_balance=metadata.closing_balance, iban="CH000"),
        document_comparison=comparison,
        anomaly_count=0,
        reconciliation_failures=0,
        valid_running_balances=len(transactions),
        total_transactions=len(transactions),
    )
    return ProcessingResult(
        batch=BatchFileSet(batch_date="20260403", csv_path=Path("bank/20260403transactions.csv"), pdf_path=Path("bank/20260403transactions.pdf")),
        metadata=metadata,
        transactions=transactions,
        reconciliation_rows=reconciliation_rows,
        anomalies=(),
        pdf_audit=PdfAuditData(page_count=1, created_on=date(2026, 2, 1), current_balance=metadata.closing_balance, iban="CH000"),
        document_comparison=comparison,
        audit_summary=audit_summary,
        output_directory=Path("bank/output/20260403"),
    )


class WebEnrichmentProviderTests(unittest.TestCase):
    def test_provider_configuration_bypasses_dead_loopback_proxy_by_default(self) -> None:
        with patch.dict(
            os.environ,
            {
                "HTTP_PROXY": "http://127.0.0.1:9",
                "HTTPS_PROXY": "http://127.0.0.1:9",
                "ALL_PROXY": "http://127.0.0.1:9",
            },
            clear=False,
        ):
            provider = SafeDuckDuckGoMerchantLookupProvider()
            configuration = provider.describe_configuration()

        self.assertEqual("https://api.duckduckgo.com/", configuration["api_url"])
        self.assertEqual("remote", configuration["endpoint_kind"])
        self.assertFalse(configuration["depends_on_local_helper_service"])
        self.assertEqual(443, configuration["port"])
        self.assertTrue(configuration["loopback_proxy_detected"])
        self.assertEqual("direct", configuration["proxy_mode"])
        self.assertFalse(configuration["use_environment_proxy"])

    def test_query_normalization_replaces_legacy_punctuation_heavy_query(self) -> None:
        normalization = describe_search_query_normalization(
            "PAUL SAINT LOUIS;68300 ST LOUIS | 20692024-0 09/28; Debit card payment | Card transaction amount: -28.40 EUR"
        )

        self.assertEqual("PAUL SAINT LOUIS; ST LOUIS", normalization["legacy_query"])
        self.assertEqual("PAUL SAINT LOUIS Saint Louis France", normalization["query"])
        self.assertNotEqual(normalization["legacy_query"], normalization["query"])

    def test_query_normalization_extracts_known_brand_queries_from_card_noise(self) -> None:
        puregym = describe_search_query_normalization("PUREGYM AG, VOLKETSWIL")
        uber_trip = describe_search_query_normalization("UBER TRIP, HTTPS://HELP.")
        denner = describe_search_query_normalization("Denner BS-Viadukt Basel CHE")

        self.assertEqual("PureGym", puregym["query"])
        self.assertEqual("Uber", uber_trip["query"])
        self.assertEqual("Denner", denner["query"])

    def test_food_delivery_classification_wins_before_transport_keywords(self) -> None:
        category = _classify_business_text(
            "Uber Eats is an online food ordering and delivery platform competing with DoorDash and Deliveroo."
        )

        self.assertEqual(("Dining", "", "food_delivery", Decimal("0.84")), category)

    def test_heading_overrides_disambiguate_uber_brand_family(self) -> None:
        self.assertEqual(
            ("Transport", "Public Transport", "transport", Decimal("0.84")),
            _classification_override_for_heading("Uber"),
        )
        self.assertEqual(
            ("Dining", "", "food_delivery", Decimal("0.84")),
            _classification_override_for_heading("Uber Eats"),
        )

    def test_seeded_local_mapping_prevents_live_lookup_for_recurring_known_merchant(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(
                1,
                "PAUL SAINT LOUIS;68300 ST LOUIS | 20692024-0 09/28; Debit card payment | Transaction no. ABC123",
                "-18.00",
                "982.00",
                row_type="card_or_direct_debit",
            )
            result = make_processing_result((transaction,))
            lookup_calls: list[str] = []

            def fake_lookup(lookup_key: str, raw_description: str):
                lookup_calls.append(f"{lookup_key}:{raw_description}")
                return None

            categorization = categorize_reconciled_transactions(
                result,
                tmpdir,
                OptionalWebMerchantEnricher(fake_lookup),
                options=CategorizationOptions(allow_live_web_enrichment=True),
            )

            self.assertEqual([], lookup_calls)
            self.assertEqual("PAUL Saint Louis", categorization.assignments[0].canonical_merchant)
            self.assertEqual("merchant_mapping", categorization.assignments[0].category_source)
            self.assertEqual("Dining", categorization.assignments[0].category)
            self.assertEqual("not_applicable", categorization.assignments[0].enrichment_status)

    def test_failed_provider_path_is_safe_and_classified_without_mutating_integrity_fields(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(
                1,
                "Debit card payment Mystery Vendor",
                "-18.00",
                "982.00",
                row_type="card_or_direct_debit",
            )
            result = make_processing_result((transaction,))

            class FailingProvider:
                def debug_lookup(self, lookup_key, raw_description):
                    return {
                        "query": "Mystery Vendor",
                        "network_attempted": True,
                        "response_status": "",
                        "exception_type": "URLError",
                        "exception_message": "refused",
                        "failure_category": "connectivity",
                        "raw_provider_result": {},
                        "result": None,
                        "provider_reason": "Provider request failed before any payload was returned.",
                        "provider_configuration": {"provider_name": "FailingProvider"},
                    }

            categorization = categorize_reconciled_transactions(
                result,
                tmpdir,
                OptionalWebMerchantEnricher(FailingProvider()),
                options=CategorizationOptions(allow_live_web_enrichment=True),
            )

            assignment = categorization.assignments[0]
            self.assertEqual("failed", assignment.enrichment_status)
            self.assertEqual("connectivity", assignment.enrichment_source)
            self.assertEqual(Decimal("-18.00"), transaction.signed_amount)
            self.assertEqual(Decimal("982.00"), transaction.running_balance)
            self.assertEqual("card_or_direct_debit", transaction.row_type)
            self.assertEqual("matched", result.reconciliation_rows[0].reconciliation_status)
            self.assertEqual(Decimal("0.00"), result.reconciliation_rows[0].reconciliation_difference)

    def test_debug_report_exposes_old_and_new_query_and_provider_configuration(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(
                1,
                "PAUL SAINT LOUIS;68300 ST LOUIS | 20692024-0 09/28; Debit card payment | Transaction no. ABC123",
                "-18.00",
                "982.00",
                row_type="card_or_direct_debit",
            )
            result = make_processing_result((transaction,))
            categorized = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": categorized})

            report = generate_enrichment_debug_report(tmpdir, result, categorized.assignments[0].transaction_key)
            diagnostics = collect_categorization_diagnostics(tmpdir)

            self.assertIn("legacy_query", report["lookup_input"]["normalization"])
            self.assertEqual("PAUL SAINT LOUIS Saint Louis France", report["lookup_input"]["query_text"])
            self.assertIn("provider_configuration", report["provider_execution"])
            self.assertIn("provider_configuration", diagnostics)
            self.assertIn("proxy_mode", diagnostics["provider_configuration"]["provider_configuration"])


if __name__ == "__main__":
    unittest.main()
