from __future__ import annotations

import shutil
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from finance_mvp.categorization.merchant_normalizer import normalize_merchant
from finance_mvp.categorization.diagnostics import (
    collect_categorization_diagnostics,
    generate_enrichment_debug_report,
    write_enrichment_failure_summary,
)
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.categorization.services import (
    build_enrichment_lookup_key,
    apply_category_to_similar_transactions,
    CategorizationOptions,
    categorize_reconciled_transactions,
    create_rule_from_manual_correction,
    delete_merchant_mapping,
    list_category_rules,
    list_merchant_mappings,
    save_category_rule,
    save_merchant_mapping,
    set_merchant_mapping_enabled,
    set_transaction_category_override,
    set_transaction_category_overrides,
    update_merchant_alias,
)
from finance_mvp.categorization.web_enrichment import OptionalWebMerchantEnricher, normalize_enrichment_result
from finance_mvp.domain.models import (
    AuditSummary,
    BatchFileSet,
    CategoryRule,
    DocumentComparison,
    MerchantCategoryMapping,
    NormalizedTransaction,
    PdfAuditData,
    ProcessingResult,
    ReconciliationRow,
    RuleCondition,
    StatementMetadata,
)
from finance_mvp.services.reconciliation_service import process_batch
from finance_mvp.ui.app import FinanceApp
from tests.support import repo_scratch_dir


def make_normalized_transaction(
    row_number: int,
    description: str,
    amount: str,
    balance: str,
    *,
    booking_date: date | None = None,
    row_type: str = "other",
    transaction_number: str | None = None,
    excluded_from_analytics: bool = False,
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
        transaction_number=transaction_number or f"TX{row_number}",
        excluded_from_analytics=excluded_from_analytics,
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
    rows = tuple(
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
        opening_balance_row_count=sum(1 for item in transactions if item.row_type == "opening_balance"),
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
        reconciliation_rows=rows,
        anomalies=(),
        pdf_audit=PdfAuditData(page_count=1, created_on=date(2026, 2, 1), current_balance=metadata.closing_balance, iban="CH000"),
        document_comparison=comparison,
        audit_summary=audit_summary,
        output_directory=Path("bank/output/20260403"),
    )


class CategorizationTests(unittest.TestCase):
    class _StubVar:
        def __init__(self, value="") -> None:
            self.value = value

        def get(self):
            return self.value

        def set(self, value) -> None:
            self.value = value

    @staticmethod
    def _make_rule_row(
        field_name: str,
        operator: str,
        value: str = "",
        value_min: str = "",
        value_max: str = "",
    ) -> dict[str, object]:
        return {
            "field_var": CategorizationTests._StubVar(field_name),
            "operator_var": CategorizationTests._StubVar(operator),
            "value_var": CategorizationTests._StubVar(value),
            "min_var": CategorizationTests._StubVar(value_min),
            "max_var": CategorizationTests._StubVar(value_max),
        }

    def _make_rules_app(self, bank_root: Path) -> FinanceApp:
        app = object.__new__(FinanceApp)
        app.bank_root = bank_root
        app.selected_rule_id = None
        app.rule_name_var = self._StubVar("")
        app.rule_priority_var = self._StubVar("100")
        app.rule_enabled_var = self._StubVar(True)
        app.rule_source_var = self._StubVar("rules_tab")
        app.rule_category_var = self._StubVar("Dining")
        app.rule_subcategory_var = self._StubVar("")
        app.rule_confidence_var = self._StubVar("0.80")
        app.rule_condition_rows = []
        app.current_result = None
        app.summary_var = self._StubVar("")
        app._refresh_rules_tab = lambda: None
        app._reprocess_after_categorization_change = lambda message: None
        return app

    class _FakeTree:
        def __init__(self, items: dict[str, tuple], selection: tuple[str, ...] = ()) -> None:
            self._items = items
            self._selection = selection

        def selection(self):
            return self._selection

        def item(self, item_id: str, option: str | None = None, **kwargs):
            if kwargs:
                self._items[item_id] = tuple(kwargs["values"])
                return None
            if option == "values":
                return self._items[item_id]
            return {"values": self._items[item_id]}

    def test_display_date_uses_trade_date_when_booking_date_is_missing(self) -> None:
        display_date = FinanceApp._resolve_display_date(
            booking_date=None,
            trade_date=date(2026, 4, 2),
            value_date=date(2026, 4, 3),
        )

        self.assertEqual(date(2026, 4, 2), display_date)

    def test_merchant_normalization_recognizes_swiss_patterns(self) -> None:
        transaction = make_normalized_transaction(1, "E-Bill CONCORDIA premium April", "-120.00", "880.00")

        normalized = normalize_merchant(transaction)

        self.assertEqual("Concordia", normalized.canonical_merchant)
        self.assertEqual("e_bill", normalized.payment_type)

    def test_manual_override_precedence_persists_across_runs(self) -> None:
        with repo_scratch_dir() as tmpdir:
            result = make_processing_result((make_normalized_transaction(1, "Debit card payment Migros Zurich", "-45.20", "954.80"),))
            initial = categorize_reconciled_transactions(result, tmpdir)
            result = make_processing_result(result.transactions)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": initial})

            set_transaction_category_override(
                tmpdir,
                result,
                initial.assignments[0].transaction_key,
                "Shopping",
                "Manual",
            )
            refreshed = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual("Shopping", refreshed.assignments[0].category)
            self.assertTrue(refreshed.assignments[0].user_override)
            self.assertEqual("manual_override", refreshed.assignments[0].category_source)

    def test_single_row_manual_category_edit_persists_correctly(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Migros Zurich", "-45.20", "954.80")
            result = make_processing_result((transaction,))
            initial = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": initial})

            set_transaction_category_override(
                tmpdir,
                result,
                initial.assignments[0].transaction_key,
                "Health",
                initial.assignments[0].subcategory,
            )

            refreshed = categorize_reconciled_transactions(result, tmpdir)
            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            stored = repository.fetch_assignment(initial.assignments[0].transaction_key)

            self.assertEqual("Health", refreshed.assignments[0].category)
            self.assertEqual(initial.assignments[0].subcategory, refreshed.assignments[0].subcategory)
            self.assertEqual("manual_override", refreshed.assignments[0].category_source)
            self.assertIsNotNone(stored)
            self.assertEqual("Health", stored["category"])
            self.assertEqual("manual_override", stored["category_source"])
            self.assertEqual(1, stored["user_override"])
            self.assertTrue(stored["assigned_at"])

    def test_single_row_manual_subcategory_edit_persists_correctly(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Migros Zurich", "-45.20", "954.80")
            result = make_processing_result((transaction,))
            initial = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": initial})

            set_transaction_category_override(
                tmpdir,
                result,
                initial.assignments[0].transaction_key,
                initial.assignments[0].category,
                "Fresh Food",
            )

            refreshed = categorize_reconciled_transactions(result, tmpdir)
            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            stored = repository.fetch_assignment(initial.assignments[0].transaction_key)

            self.assertEqual(initial.assignments[0].category, refreshed.assignments[0].category)
            self.assertEqual("Fresh Food", refreshed.assignments[0].subcategory)
            self.assertEqual("manual_override", refreshed.assignments[0].category_source)
            self.assertIsNotNone(stored)
            self.assertEqual("Fresh Food", stored["subcategory"])
            self.assertEqual("manual_override", stored["category_source"])
            self.assertTrue(stored["assigned_at"])

    def test_recurring_pattern_categorization_marks_candidates(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transactions = (
                make_normalized_transaction(1, "Standing order Rent Zurich", "-1500.00", "-500.00", row_type="standing_order", booking_date=date(2026, 1, 3)),
                make_normalized_transaction(2, "Standing order Rent Zurich", "-1500.00", "-2000.00", row_type="standing_order", booking_date=date(2026, 2, 3)),
            )
            result = make_processing_result(transactions)

            categorization = categorize_reconciled_transactions(result, tmpdir)

            self.assertTrue(all(item.is_recurring_candidate for item in categorization.assignments))
            self.assertEqual("Housing", categorization.assignments[0].category)

    def test_sqlite_persistence_and_alias_reuse(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Card 1234 SOME NOISY SHOP", "-22.00", "978.00")
            result = make_processing_result((transaction,))
            first = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": first})

            update_merchant_alias(tmpdir, transaction.raw_description, "Noise Free Shop", "card")
            second = categorize_reconciled_transactions(result, tmpdir)
            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")

            self.assertTrue((tmpdir / "categorization.sqlite3").exists())
            self.assertEqual("Noise Free Shop", second.assignments[0].canonical_merchant)
            self.assertEqual(("Noise Free Shop", "card"), repository.fetch_alias(transaction.raw_description))

    def test_uncategorized_fallback_sets_needs_review(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00", row_type="card_or_direct_debit")
            result = make_processing_result((transaction,))

            categorization = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual("Other", categorization.assignments[0].category)
            self.assertTrue(categorization.assignments[0].needs_review)
            self.assertEqual("uncategorized", categorization.assignments[0].category_source)

    def test_local_rule_overrides_web_enrichment(self) -> None:
        with repo_scratch_dir() as tmpdir:
            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            repository.create_rule(
                CategoryRule(
                    rule_id=None,
                    priority=5,
                    category="Health",
                    subcategory="Pharmacy",
                    match_type="contains",
                    pattern="mystery",
                    confidence=Decimal("0.91"),
                    source="test",
                    conditions=(
                        RuleCondition(field_name="raw_description", operator="contains", value="mystery vendor"),
                    ),
                )
            )
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00")
            result = make_processing_result((transaction,))

            categorization = categorize_reconciled_transactions(
                result,
                tmpdir,
                OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: normalize_enrichment_result(
                        lookup_key=lookup_key,
                        canonical_merchant="Mystery Vendor AG",
                        payment_type="card",
                        category="Dining",
                        subcategory="",
                        confidence="0.89",
                        provider_name="fake-web",
                    )
                ),
                options=CategorizationOptions(allow_live_web_enrichment=True),
            )

            self.assertEqual("Health", categorization.assignments[0].category)
            self.assertEqual("local_rule", categorization.assignments[0].category_source)

    def test_web_enrichment_is_cached_and_reused(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00")
            result = make_processing_result((transaction,))
            calls: list[str] = []

            def fake_lookup(lookup_key: str, raw_description: str):
                calls.append(lookup_key)
                return normalize_enrichment_result(
                    lookup_key=lookup_key,
                    canonical_merchant="Mystery Vendor AG",
                    payment_type="card",
                    category="Shopping",
                    subcategory="",
                    confidence="0.82",
                    provider_name="fake-web",
                )

            first = categorize_reconciled_transactions(
                result,
                tmpdir,
                OptionalWebMerchantEnricher(fake_lookup),
                options=CategorizationOptions(allow_live_web_enrichment=True),
            )
            second = categorize_reconciled_transactions(result, tmpdir, OptionalWebMerchantEnricher(fake_lookup))
            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            cache_key = build_enrichment_lookup_key(transaction.raw_description, "Mystery Vendor")

            self.assertEqual(1, len(calls))
            self.assertEqual("web_enrichment", first.assignments[0].category_source)
            self.assertEqual("success", first.assignments[0].enrichment_status)
            self.assertEqual("web_enrichment", second.assignments[0].category_source)
            self.assertEqual("cached", second.assignments[0].enrichment_status)
            self.assertEqual("Shopping", second.assignments[0].category)
            self.assertIsNotNone(repository.fetch_web_enrichment(cache_key))

    def test_configured_lookup_provider_is_not_used_without_explicit_live_enrichment(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00")
            result = make_processing_result((transaction,))
            calls: list[str] = []

            def fake_lookup(lookup_key: str, raw_description: str):
                calls.append(lookup_key)
                return normalize_enrichment_result(
                    lookup_key=lookup_key,
                    canonical_merchant="Mystery Vendor AG",
                    payment_type="card",
                    category="Shopping",
                    subcategory="",
                    confidence="0.82",
                    provider_name="fake-web",
                )

            categorization = categorize_reconciled_transactions(result, tmpdir, OptionalWebMerchantEnricher(fake_lookup))

            self.assertEqual([], calls)
            self.assertEqual("uncategorized", categorization.assignments[0].category_source)
            self.assertEqual("not_attempted", categorization.assignments[0].enrichment_status)

    def test_manual_override_still_overrides_cached_web_enrichment(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00")
            result = make_processing_result((transaction,))
            first = categorize_reconciled_transactions(
                result,
                tmpdir,
                OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: normalize_enrichment_result(
                        lookup_key=lookup_key,
                        canonical_merchant="Mystery Vendor AG",
                        payment_type="card",
                        category="Shopping",
                        subcategory="",
                        confidence="0.82",
                        provider_name="fake-web",
                    )
                ),
                options=CategorizationOptions(allow_live_web_enrichment=True),
            )
            result = ProcessingResult(**{**result.__dict__, "categorization_result": first})
            set_transaction_category_override(tmpdir, result, first.assignments[0].transaction_key, "Dining", "Manual")

            refreshed = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual("Dining", refreshed.assignments[0].category)
            self.assertEqual("manual_override", refreshed.assignments[0].category_source)
            self.assertTrue(refreshed.assignments[0].user_override)

    def test_live_enrichment_summary_counts_only_eligible_rows(self) -> None:
        with repo_scratch_dir() as tmpdir:
            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            repository.create_rule(
                CategoryRule(
                    rule_id=None,
                    priority=5,
                    category="Transport",
                    subcategory="Public Transport",
                    match_type="contains",
                    pattern="sbb",
                    confidence=Decimal("0.91"),
                    source="test",
                    conditions=(RuleCondition(field_name="raw_description", operator="contains", value="sbb"),),
                )
            )
            transactions = (
                make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00"),
                make_normalized_transaction(2, "Card payment SBB Mobile", "-12.00", "970.00"),
            )
            result = make_processing_result(transactions)
            calls: list[str] = []

            def fake_lookup(lookup_key: str, raw_description: str):
                calls.append(raw_description)
                return normalize_enrichment_result(
                    lookup_key=lookup_key,
                    canonical_merchant="Mystery Vendor AG",
                    payment_type="card",
                    category="Shopping",
                    subcategory="",
                    confidence="0.82",
                    provider_name="fake-web",
                )

            categorization = categorize_reconciled_transactions(
                result,
                tmpdir,
                OptionalWebMerchantEnricher(fake_lookup),
                options=CategorizationOptions(allow_live_web_enrichment=True),
            )

            self.assertEqual(1, len(calls))
            self.assertEqual(1, categorization.enrichment_run_summary.rows_checked)
            self.assertEqual(1, categorization.enrichment_run_summary.fresh_lookups_attempted)
            self.assertEqual(1, categorization.enrichment_run_summary.successful_enrichments)
            self.assertEqual(0, categorization.enrichment_run_summary.failed_lookups)
            self.assertEqual("local_rule", categorization.assignments[1].category_source)
            self.assertEqual("web_enrichment", categorization.assignments[0].category_source)

    def test_failed_live_enrichment_does_not_change_immutable_reconciliation_fields(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00")
            result = make_processing_result((transaction,))

            categorization = categorize_reconciled_transactions(
                result,
                tmpdir,
                OptionalWebMerchantEnricher(lambda lookup_key, raw_description: None),
                options=CategorizationOptions(allow_live_web_enrichment=True),
            )

            self.assertEqual(Decimal("-18.00"), result.transactions[0].signed_amount)
            self.assertEqual(Decimal("982.00"), result.transactions[0].running_balance)
            self.assertEqual("other", result.transactions[0].row_type)
            self.assertEqual("matched", result.reconciliation_rows[0].reconciliation_status)
            self.assertEqual(Decimal("0.00"), result.reconciliation_rows[0].reconciliation_difference)
            self.assertEqual("uncategorized", categorization.assignments[0].category_source)
            self.assertEqual("failed", categorization.assignments[0].enrichment_status)

    def test_flexible_rule_conditions_support_all_logic_and_numeric_operators(self) -> None:
        with repo_scratch_dir() as tmpdir:
            save_category_rule(
                tmpdir,
                CategoryRule(
                    rule_id=None,
                    priority=15,
                    category="Dining",
                    subcategory="Cafe",
                    match_type="contains",
                    pattern="coffee",
                    confidence=Decimal("0.93"),
                    source="rules_tab",
                    conditions=(
                        RuleCondition(field_name="raw_description", operator="contains", value="coffee"),
                        RuleCondition(field_name="payment_type", operator="equals", value="card"),
                        RuleCondition(field_name="signed_amount", operator="greater_or_equal", value_min=Decimal("5.00")),
                        RuleCondition(field_name="signed_amount", operator="less_or_equal", value_max=Decimal("25.00")),
                    ),
                ),
            )
            transactions = (
                make_normalized_transaction(1, "Debit card payment Local Coffee Roasters", "-12.00", "988.00", row_type="card_or_direct_debit"),
                make_normalized_transaction(2, "Debit card payment Local Coffee Roasters", "-30.00", "958.00", row_type="card_or_direct_debit"),
            )
            result = make_processing_result(transactions)

            categorization = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual("Dining", categorization.assignments[0].category)
            self.assertEqual("local_rule", categorization.assignments[0].category_source)
            self.assertNotEqual("local_rule", categorization.assignments[1].category_source)

    def test_between_operator_persists_and_matches(self) -> None:
        with repo_scratch_dir() as tmpdir:
            rule_id = save_category_rule(
                tmpdir,
                CategoryRule(
                    rule_id=None,
                    priority=20,
                    category="Cash",
                    subcategory="",
                    match_type="between",
                    pattern="",
                    confidence=Decimal("0.90"),
                    source="rules_tab",
                    conditions=(
                        RuleCondition(
                            field_name="signed_amount",
                            operator="between",
                            value_min=Decimal("20.00"),
                            value_max=Decimal("80.00"),
                        ),
                    ),
                ),
            )
            persisted = next(rule for rule in list_category_rules(tmpdir) if rule.rule_id == rule_id)
            result = make_processing_result((make_normalized_transaction(1, "ATM Withdrawal Zurich", "-50.00", "950.00"),))

            categorization = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual("between", persisted.conditions[0].operator)
            self.assertEqual(Decimal("20.00"), persisted.conditions[0].value_min)
            self.assertEqual(Decimal("80.00"), persisted.conditions[0].value_max)
            self.assertEqual("Cash", categorization.assignments[0].category)

    def test_existing_rules_remain_loadable_in_visual_editor(self) -> None:
        with repo_scratch_dir() as tmpdir:
            save_category_rule(
                tmpdir,
                CategoryRule(
                    rule_id=None,
                    name="Coffee Rule",
                    priority=10,
                    category="Dining",
                    subcategory="Coffee",
                    match_type="contains",
                    pattern="coffee",
                    confidence=Decimal("0.91"),
                    source="rules_tab",
                    conditions=(RuleCondition(field_name="raw_description", operator="contains", value="coffee"),),
                ),
            )

            persisted = next(rule for rule in list_category_rules(tmpdir) if rule.name == "Coffee Rule")
            editor_state = FinanceApp._condition_to_editor_state(persisted.conditions[0])

            self.assertEqual("Coffee Rule", persisted.name)
            self.assertEqual(("raw_description", "contains", "coffee", "", ""), editor_state)

    def test_visual_editor_saves_simple_text_rule_correctly(self) -> None:
        with repo_scratch_dir() as tmpdir:
            app = self._make_rules_app(tmpdir)
            app.rule_name_var.set("Swiss Card Rule")
            app.rule_category_var.set("Credit Card")
            app.rule_subcategory_var.set("Swiss Card")
            app.rule_confidence_var.set("0.94")
            app.rule_condition_rows = [
                self._make_rule_row("canonical_merchant", "equals", "SWISSCARD AECS GMBH CH"),
            ]

            FinanceApp._save_rule(app)
            persisted = next(rule for rule in list_category_rules(tmpdir) if rule.rule_id == app.selected_rule_id)

            self.assertEqual("Swiss Card Rule", persisted.name)
            self.assertEqual("Credit Card", persisted.category)
            self.assertEqual("Swiss Card", persisted.subcategory)
            self.assertEqual("exact", persisted.match_type)
            self.assertEqual("SWISSCARD AECS GMBH CH", persisted.pattern)
            self.assertEqual("equals", persisted.conditions[0].operator)
            self.assertEqual("SWISSCARD AECS GMBH CH", persisted.conditions[0].value)

    def test_visual_editor_saves_numeric_rule_correctly(self) -> None:
        with repo_scratch_dir() as tmpdir:
            app = self._make_rules_app(tmpdir)
            app.rule_name_var.set("Large Cash")
            app.rule_category_var.set("Cash")
            app.rule_condition_rows = [
                self._make_rule_row("signed_amount", "greater_or_equal", "50.00"),
            ]

            FinanceApp._save_rule(app)
            persisted = next(rule for rule in list_category_rules(tmpdir) if rule.rule_id == app.selected_rule_id)

            self.assertEqual("Large Cash", persisted.name)
            self.assertEqual(Decimal("50.00"), persisted.amount_min)
            self.assertIsNone(persisted.amount_max)
            self.assertEqual("greater_or_equal", persisted.conditions[0].operator)
            self.assertEqual(Decimal("50.00"), persisted.conditions[0].value_min)

    def test_visual_editor_between_operator_saves_correctly(self) -> None:
        with repo_scratch_dir() as tmpdir:
            app = self._make_rules_app(tmpdir)
            app.rule_name_var.set("ATM Mid Range")
            app.rule_category_var.set("Cash")
            app.rule_condition_rows = [
                self._make_rule_row("signed_amount", "between", value_min="20.00", value_max="80.00"),
            ]

            FinanceApp._save_rule(app)
            persisted = next(rule for rule in list_category_rules(tmpdir) if rule.rule_id == app.selected_rule_id)

            self.assertEqual("ATM Mid Range", persisted.name)
            self.assertEqual("between", persisted.conditions[0].operator)
            self.assertEqual(Decimal("20.00"), persisted.conditions[0].value_min)
            self.assertEqual(Decimal("80.00"), persisted.conditions[0].value_max)

    def test_rule_name_persists_correctly(self) -> None:
        with repo_scratch_dir() as tmpdir:
            rule_id = save_category_rule(
                tmpdir,
                CategoryRule(
                    rule_id=None,
                    name="Named Rule",
                    priority=15,
                    category="Dining",
                    subcategory="Cafe",
                    match_type="contains",
                    pattern="coffee",
                    confidence=Decimal("0.87"),
                    source="rules_tab",
                    conditions=(RuleCondition(field_name="raw_description", operator="contains", value="coffee"),),
                ),
            )

            persisted = next(rule for rule in list_category_rules(tmpdir) if rule.rule_id == rule_id)

            self.assertEqual("Named Rule", persisted.name)

    def test_rule_preview_generation_works_for_one_rule(self) -> None:
        preview = FinanceApp._build_rule_preview_text(
            rule_name="Swiss Card Rule",
            category="Credit Card",
            subcategory="Swiss Card",
            conditions=(RuleCondition(field_name="canonical_merchant", operator="equals", value="SWISSCARD AECS GMBH CH"),),
        )

        self.assertEqual(
            "Swiss Card Rule: If canonical merchant equals 'SWISSCARD AECS GMBH CH', assign Credit Card / Swiss Card.",
            preview,
        )

    def test_rule_update_persists_edits(self) -> None:
        with repo_scratch_dir() as tmpdir:
            rule_id = save_category_rule(
                tmpdir,
                CategoryRule(
                    rule_id=None,
                    priority=50,
                    category="Other",
                    subcategory="",
                    match_type="contains",
                    pattern="vendor",
                    confidence=Decimal("0.80"),
                    source="rules_tab",
                    conditions=(RuleCondition(field_name="raw_description", operator="contains", value="vendor"),),
                ),
            )

            save_category_rule(
                tmpdir,
                CategoryRule(
                    rule_id=rule_id,
                    priority=5,
                    category="Shopping",
                    subcategory="Online",
                    match_type="regex",
                    pattern="mystery.*vendor",
                    confidence=Decimal("0.88"),
                    is_active=False,
                    source="rules_tab_edit",
                    conditions=(RuleCondition(field_name="raw_description", operator="regex", value="mystery.*vendor"),),
                ),
            )
            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            persisted = next(rule for rule in repository.fetch_rules() if rule.rule_id == rule_id)

            self.assertEqual(5, persisted.priority)
            self.assertEqual("Shopping", persisted.category)
            self.assertEqual("Online", persisted.subcategory)
            self.assertFalse(persisted.is_active)
            self.assertEqual("rules_tab_edit", persisted.source)
            self.assertEqual("regex", persisted.conditions[0].operator)

    def test_immutable_reconciliation_fields_are_preserved(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Migros Zurich", "-45.20", "954.80")
            result = make_processing_result((transaction,))
            categorization = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": categorization})
            transaction_key = categorization.assignments[0].transaction_key

            set_transaction_category_override(tmpdir, result, transaction_key, "Health", "Manual")
            refreshed = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual(Decimal("-45.20"), result.transactions[0].signed_amount)
            self.assertEqual(Decimal("954.80"), result.transactions[0].running_balance)
            self.assertEqual("other", result.transactions[0].row_type)
            self.assertEqual("matched", result.reconciliation_rows[0].reconciliation_status)
            self.assertEqual(Decimal("0.00"), result.reconciliation_rows[0].reconciliation_difference)
            self.assertEqual(Decimal("-45.20"), refreshed.assignments[0].signed_amount)

    def test_apply_category_to_similar_transactions(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transactions = (
                make_normalized_transaction(1, "Debit card payment Migros Zurich", "-12.20", "987.80"),
                make_normalized_transaction(2, "Debit card payment Migros Zurich", "-30.00", "957.80"),
            )
            result = make_processing_result(transactions)
            first = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": first})

            count = apply_category_to_similar_transactions(
                tmpdir,
                result,
                first.assignments[0].transaction_key,
                "Health",
                "Pharmacy",
            )
            refreshed = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual(2, count)
            self.assertTrue(all(item.category == "Health" for item in refreshed.assignments))
            self.assertTrue(all(item.user_override for item in refreshed.assignments))

    def test_bulk_apply_updates_only_selected_rows(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transactions = (
                make_normalized_transaction(1, "Debit card payment Migros Zurich", "-12.20", "987.80"),
                make_normalized_transaction(2, "Debit card payment Coop Bern", "-30.00", "957.80"),
                make_normalized_transaction(3, "Debit card payment SBB Mobile", "-8.40", "949.40"),
            )
            result = make_processing_result(transactions)
            initial = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": initial})

            updated = set_transaction_category_overrides(
                tmpdir,
                result,
                (initial.assignments[0].transaction_key, initial.assignments[2].transaction_key),
                "Dining",
                "Bulk Edit",
            )

            refreshed = categorize_reconciled_transactions(result, tmpdir)
            refreshed_by_key = {item.transaction_key: item for item in refreshed.assignments}

            self.assertEqual(2, updated)
            self.assertEqual("Dining", refreshed_by_key[initial.assignments[0].transaction_key].category)
            self.assertEqual("Dining", refreshed_by_key[initial.assignments[2].transaction_key].category)
            self.assertEqual("Bulk Edit", refreshed_by_key[initial.assignments[0].transaction_key].subcategory)
            self.assertEqual("manual_override", refreshed_by_key[initial.assignments[0].transaction_key].category_source)
            self.assertEqual(initial.assignments[1].category, refreshed_by_key[initial.assignments[1].transaction_key].category)
            self.assertEqual(initial.assignments[1].subcategory, refreshed_by_key[initial.assignments[1].transaction_key].subcategory)
            self.assertFalse(refreshed_by_key[initial.assignments[1].transaction_key].user_override)

    def test_bulk_apply_uses_native_row_selection_without_checkbox_column(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transactions = (
                make_normalized_transaction(1, "Debit card payment Migros Zurich", "-12.20", "987.80"),
                make_normalized_transaction(2, "Debit card payment Coop Bern", "-30.00", "957.80"),
            )
            result = make_processing_result(transactions)
            initial = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": initial})

            app = object.__new__(FinanceApp)
            app.bank_root = tmpdir
            app.current_result = result
            app.bulk_category_var = self._StubVar("Dining")
            app.bulk_subcategory_var = self._StubVar("Lunch")
            app.categorization_tree = self._FakeTree(
                {
                    "row1": (
                        "2026-01-01",
                        initial.assignments[0].raw_description,
                        initial.assignments[0].canonical_merchant,
                        initial.assignments[0].payment_type,
                        f"{initial.assignments[0].signed_amount:.2f}",
                        initial.assignments[0].category,
                        initial.assignments[0].subcategory,
                        f"{initial.assignments[0].category_confidence:.2f}",
                        initial.assignments[0].category_source,
                        initial.assignments[0].source_detail,
                        initial.assignments[0].rule_name,
                        initial.assignments[0].enrichment_status,
                        "" if initial.assignments[0].enrichment_confidence is None else f"{initial.assignments[0].enrichment_confidence:.2f}",
                        "yes" if initial.assignments[0].needs_review else "",
                        initial.assignments[0].transaction_key,
                    ),
                    "row2": (
                        "2026-01-02",
                        initial.assignments[1].raw_description,
                        initial.assignments[1].canonical_merchant,
                        initial.assignments[1].payment_type,
                        f"{initial.assignments[1].signed_amount:.2f}",
                        initial.assignments[1].category,
                        initial.assignments[1].subcategory,
                        f"{initial.assignments[1].category_confidence:.2f}",
                        initial.assignments[1].category_source,
                        initial.assignments[1].source_detail,
                        initial.assignments[1].rule_name,
                        initial.assignments[1].enrichment_status,
                        "" if initial.assignments[1].enrichment_confidence is None else f"{initial.assignments[1].enrichment_confidence:.2f}",
                        "yes" if initial.assignments[1].needs_review else "",
                        initial.assignments[1].transaction_key,
                    ),
                },
                selection=("row2",),
            )
            status_messages: list[str] = []
            app._reprocess_after_categorization_change = status_messages.append

            FinanceApp._apply_bulk_category(app)

            refreshed = categorize_reconciled_transactions(result, tmpdir)
            refreshed_by_key = {item.transaction_key: item for item in refreshed.assignments}

            self.assertEqual("Dining", refreshed_by_key[initial.assignments[1].transaction_key].category)
            self.assertEqual("Lunch", refreshed_by_key[initial.assignments[1].transaction_key].subcategory)
            self.assertEqual(initial.assignments[0].category, refreshed_by_key[initial.assignments[0].transaction_key].category)
            self.assertEqual(["Applied bulk category update to 1 selected row(s)."], status_messages)

    def test_bulk_apply_shows_friendly_message_only_when_no_row_is_selected(self) -> None:
        app = object.__new__(FinanceApp)
        app.current_result = type("ResultStub", (), {"categorization_result": object()})()
        app.bulk_category_var = self._StubVar("Dining")
        app.bulk_subcategory_var = self._StubVar("Lunch")
        app.categorization_tree = self._FakeTree({}, selection=())

        with patch("finance_mvp.ui.app.messagebox.showerror") as showerror:
            FinanceApp._apply_bulk_category(app)

        showerror.assert_called_once_with("Missing selection", "Select one or more rows first.")

    def test_categorization_sorting_supports_amount_and_date(self) -> None:
        transactions = (
            make_normalized_transaction(1, "Debit card payment Coop Bern", "-30.00", "970.00", booking_date=date(2026, 1, 5)),
            make_normalized_transaction(2, "Debit card payment Migros Zurich", "-12.20", "957.80", booking_date=date(2026, 1, 2)),
            make_normalized_transaction(3, "Debit card payment Local Bakery", "-8.40", "949.40", booking_date=None),
        )
        result = make_processing_result(transactions)
        app = object.__new__(FinanceApp)

        with repo_scratch_dir() as tmpdir:
            categorized = categorize_reconciled_transactions(result, tmpdir)

        app._categorization_sort_column = "signed_amount"
        app._categorization_sort_descending = False
        by_amount = FinanceApp._sorted_categorization_assignments(
            app,
            categorized.assignments,
            {transaction.source_row_number: transaction for transaction in transactions},
        )
        app._categorization_sort_column = "date"
        app._categorization_sort_descending = False
        by_date = FinanceApp._sorted_categorization_assignments(
            app,
            categorized.assignments,
            {transaction.source_row_number: transaction for transaction in transactions},
        )

        self.assertEqual(
            [Decimal("-30.00"), Decimal("-12.20"), Decimal("-8.40")],
            [item.signed_amount for item in by_amount],
        )
        self.assertEqual(
            [2, 3, 1],
            [item.source_row_number for item in by_date],
        )

    def test_manual_override_source_is_stored_correctly(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Migros Zurich", "-45.20", "954.80")
            result = make_processing_result((transaction,))
            initial = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": initial})

            set_transaction_category_override(
                tmpdir,
                result,
                initial.assignments[0].transaction_key,
                "Shopping",
                "Manual",
            )

            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            stored = repository.fetch_assignment(initial.assignments[0].transaction_key)

            self.assertIsNotNone(stored)
            self.assertEqual("manual_override", stored["category_source"])
            self.assertEqual("Manual edit by user", stored["source_detail"])
            self.assertEqual(1, stored["user_override"])

    def test_source_detail_is_generated_for_local_rule(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Card payment SBB Mobile", "-14.00", "986.00")
            result = make_processing_result((transaction,))

            categorization = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual("local_rule", categorization.assignments[0].category_source)
            self.assertIn("Rule:", categorization.assignments[0].source_detail)

    def test_merchant_mapping_persistence_and_listing_work(self) -> None:
        with repo_scratch_dir() as tmpdir:
            save_merchant_mapping(
                tmpdir,
                MerchantCategoryMapping(
                    canonical_merchant="SBB",
                    default_category="Transport",
                    default_subcategory="Public Transport",
                    mapping_source="local_ui",
                    enabled=True,
                ),
            )

            mappings = list_merchant_mappings(tmpdir)

            self.assertEqual(1, len(mappings))
            self.assertEqual("SBB", mappings[0].canonical_merchant)
            self.assertEqual("Transport", mappings[0].default_category)
            self.assertEqual("Public Transport", mappings[0].default_subcategory)
            self.assertEqual("local_ui", mappings[0].mapping_source)

    def test_merchant_mapping_does_not_override_manual_override(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00")
            result = make_processing_result((transaction,))
            initial = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": initial})
            set_transaction_category_override(tmpdir, result, initial.assignments[0].transaction_key, "Dining", "Manual")
            save_merchant_mapping(
                tmpdir,
                MerchantCategoryMapping(
                    canonical_merchant=initial.assignments[0].canonical_merchant,
                    default_category="Shopping",
                    default_subcategory="Mapped",
                ),
            )

            refreshed = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual("manual_override", refreshed.assignments[0].category_source)
            self.assertEqual("Dining", refreshed.assignments[0].category)

    def test_merchant_mapping_respects_precedence_after_local_rules(self) -> None:
        with repo_scratch_dir() as tmpdir:
            save_merchant_mapping(
                tmpdir,
                MerchantCategoryMapping(
                    canonical_merchant="SBB",
                    default_category="Other",
                    default_subcategory="Mapped",
                ),
            )
            transaction = make_normalized_transaction(1, "Card payment SBB Mobile", "-14.00", "986.00")
            result = make_processing_result((transaction,))

            categorization = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual("local_rule", categorization.assignments[0].category_source)
            self.assertEqual("Transport", categorization.assignments[0].category)

    def test_merchant_mapping_applies_when_no_local_rule_matches(self) -> None:
        with repo_scratch_dir() as tmpdir:
            save_merchant_mapping(
                tmpdir,
                MerchantCategoryMapping(
                    canonical_merchant="Mystery Vendor",
                    default_category="Shopping",
                    default_subcategory="Mapped",
                ),
            )
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00")
            result = make_processing_result((transaction,))

            categorization = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual("merchant_mapping", categorization.assignments[0].category_source)
            self.assertEqual("Shopping", categorization.assignments[0].category)
            self.assertEqual("Mapped", categorization.assignments[0].subcategory)

    def test_categorization_source_summary_counts_are_correct(self) -> None:
        assignments = (
            type("Assignment", (), {"category_source": "manual_override"})(),
            type("Assignment", (), {"category_source": "local_rule"})(),
            type("Assignment", (), {"category_source": "merchant_mapping"})(),
            type("Assignment", (), {"category_source": "web_enrichment"})(),
            type("Assignment", (), {"category_source": "heuristic"})(),
            type("Assignment", (), {"category_source": "uncategorized"})(),
        )

        summary = FinanceApp._build_categorization_source_summary(assignments)

        self.assertIn("Manual override: 1", summary)
        self.assertIn("Merchant mapping: 1", summary)
        self.assertIn("Uncategorized: 1", summary)

    def test_web_enrichment_run_summary_reports_newly_categorized_rows(self) -> None:
        previous_assignments = {
            "tx1": type("Assignment", (), {"category_source": "uncategorized"})(),
            "tx2": type("Assignment", (), {"category_source": "local_rule"})(),
        }
        refreshed_result = type(
            "RefreshedResult",
            (),
            {
                "categorization_result": type(
                    "CategorizationResultStub",
                    (),
                    {
                        "assignments": (
                            type("Assignment", (), {"transaction_key": "tx1", "category_source": "web_enrichment"})(),
                            type("Assignment", (), {"transaction_key": "tx2", "category_source": "local_rule"})(),
                        ),
                        "enrichment_run_summary": type(
                            "SummaryStub",
                            (),
                            {
                                "rows_checked": 2,
                                "cached_hits": 1,
                                "fresh_lookups_attempted": 1,
                                "successful_enrichments": 1,
                                "failed_lookups": 0,
                            },
                        )(),
                    },
                )(),
            },
        )()

        summary = FinanceApp._build_web_enrichment_run_summary(previous_assignments, refreshed_result)

        self.assertIn("rows checked 2", summary)
        self.assertIn("cached hits 1", summary)
        self.assertIn("rows newly categorized by web_enrichment 1", summary)

    def test_ui_web_enrichment_action_invokes_live_processing_path(self) -> None:
        app = object.__new__(FinanceApp)
        app.bank_root = Path("bank")
        app.selected_batch = self._StubVar("20260403")
        app.batch_lookup = {"20260403": BatchFileSet(batch_date="20260403", csv_path=Path("a"), pdf_path=Path("b"))}
        existing_assignment = type("Assignment", (), {"transaction_key": "tx1", "category_source": "uncategorized"})()
        app.current_result = type(
            "CurrentResult",
            (),
            {"categorization_result": type("CategorizationResultStub", (), {"skipped": False, "assignments": (existing_assignment,)})()},
        )()
        app.web_enrichment_summary_var = self._StubVar("")
        app._refresh_processed_result = lambda result, status_message: setattr(app, "_refresh_status", status_message)
        refreshed_result = type(
            "RefreshedResult",
            (),
            {"categorization_result": type("CategorizationResultStub", (), {"assignments": (existing_assignment,), "enrichment_run_summary": type("SummaryStub", (), {"rows_checked": 0, "cached_hits": 0, "fresh_lookups_attempted": 0, "successful_enrichments": 0, "failed_lookups": 0})()})()},
        )()

        with patch("finance_mvp.ui.app.process_batch", return_value=refreshed_result) as process_batch_mock:
            FinanceApp._run_web_enrichment(app)

        process_batch_mock.assert_called_once_with(app.batch_lookup["20260403"], app.bank_root, allow_live_web_enrichment=True)
        self.assertEqual("Completed manual web enrichment run.", app._refresh_status)

    def test_debug_enrichment_requires_selected_row(self) -> None:
        app = object.__new__(FinanceApp)
        app.current_result = type("CurrentResult", (), {"categorization_result": object()})()
        app.categorization_tree = self._FakeTree({}, ())

        with patch("finance_mvp.ui.app.messagebox.showerror") as showerror:
            FinanceApp._debug_enrichment(app)

        showerror.assert_called_once_with("Missing selection", "Select one row first.")

    def test_web_enrichment_visibility_fields_do_not_break_offline_behavior(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00")
            result = make_processing_result((transaction,))

            categorization = categorize_reconciled_transactions(result, tmpdir)

            self.assertEqual("not_attempted", categorization.assignments[0].enrichment_status)
            self.assertEqual("", categorization.assignments[0].enrichment_source)
            self.assertIsNone(categorization.assignments[0].enrichment_confidence)

    def test_merchant_mapping_can_be_disabled_and_deleted(self) -> None:
        with repo_scratch_dir() as tmpdir:
            save_merchant_mapping(
                tmpdir,
                MerchantCategoryMapping(
                    canonical_merchant="SBB",
                    default_category="Transport",
                    default_subcategory="Public Transport",
                ),
            )

            set_merchant_mapping_enabled(tmpdir, "SBB", False)
            disabled = list_merchant_mappings(tmpdir)[0]
            delete_merchant_mapping(tmpdir, "SBB")

            self.assertFalse(disabled.enabled)
            self.assertEqual((), list_merchant_mappings(tmpdir))

    def test_diagnostics_report_current_source_and_cache_counts_without_mutating_data(self) -> None:
        with repo_scratch_dir() as tmpdir:
            save_merchant_mapping(
                tmpdir,
                MerchantCategoryMapping(
                    canonical_merchant="Mystery Vendor",
                    default_category="Shopping",
                    default_subcategory="Mapped",
                ),
            )
            transactions = (
                make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00"),
                make_normalized_transaction(2, "Debit card payment Unknown Vendor", "-11.00", "971.00"),
            )
            result = make_processing_result(transactions)
            categorized = categorize_reconciled_transactions(result, tmpdir)
            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            assignment_before = dict(repository.fetch_assignment(categorized.assignments[0].transaction_key))

            diagnostics = collect_categorization_diagnostics(tmpdir)

            assignment_after = dict(repository.fetch_assignment(categorized.assignments[0].transaction_key))
            self.assertEqual(assignment_before, assignment_after)
            self.assertEqual(str(tmpdir / "categorization.sqlite3"), diagnostics["database_path"])
            self.assertTrue(diagnostics["database_exists"])
            self.assertEqual(1, diagnostics["merchant_mapping_row_count"])
            self.assertEqual(0, diagnostics["web_enrichment_cache_row_count"])
            self.assertEqual(2, diagnostics["category_assignment_row_count"])
            self.assertEqual(1, diagnostics["merchant_mapping_row_count"])
            self.assertEqual(1, diagnostics["uncategorized_row_count"])
            self.assertEqual(1, diagnostics["category_source_counts"]["merchant_mapping"])
            self.assertEqual(1, diagnostics["category_source_counts"]["uncategorized"])
            self.assertIn("not_attempted", diagnostics["enrichment_status_counts"])

    def test_enrichment_debug_report_generation_for_selected_row(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00")
            result = make_processing_result((transaction,))
            initial = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": initial})
            repository = CategorizationRepository(tmpdir / "categorization.sqlite3")
            before_assignment = dict(repository.fetch_assignment(initial.assignments[0].transaction_key))

            class TraceProvider:
                def debug_lookup(self, lookup_key, raw_description):
                    return {
                        "network_attempted": True,
                        "response_status": "200",
                        "exception_type": "",
                        "exception_message": "",
                        "raw_provider_result": {"heading": "Paul Saint Louis", "website": "https://example.com"},
                        "result": normalize_enrichment_result(
                            lookup_key=lookup_key,
                            canonical_merchant="Mystery Vendor AG",
                            payment_type="card",
                            category="Dining",
                            subcategory="",
                            confidence=Decimal("0.82"),
                            provider_name="trace_provider",
                            inferred_website="https://example.com",
                            inferred_business_type="food_service",
                        ),
                        "provider_reason": "Provider returned a classified enrichment result.",
                    }

            report = generate_enrichment_debug_report(
                tmpdir,
                result,
                initial.assignments[0].transaction_key,
                web_enricher=OptionalWebMerchantEnricher(lookup_client=TraceProvider()),
            )

            after_assignment = dict(repository.fetch_assignment(initial.assignments[0].transaction_key))
            self.assertEqual(before_assignment, after_assignment)
            self.assertEqual("web_enrichment", report["final_decision"]["decision"])
            self.assertEqual("uncategorized", report["transaction"]["current_category_source"])
            self.assertEqual("Dining", report["provider_output"]["suggested_category"])
            self.assertTrue(Path(report["report_paths"]["markdown"]).exists())
            self.assertTrue(Path(report["report_paths"]["json"]).exists())

    def test_enrichment_debug_does_not_change_categorization_precedence(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Migros Zurich", "-45.20", "954.80")
            result = make_processing_result((transaction,))
            initial = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": initial})
            set_transaction_category_override(tmpdir, result, initial.assignments[0].transaction_key, "Dining", "Lunch")
            refreshed = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": refreshed})

            report = generate_enrichment_debug_report(tmpdir, result, refreshed.assignments[0].transaction_key)

            self.assertEqual("manual_override", refreshed.assignments[0].category_source)
            self.assertEqual("not_applicable", report["final_decision"]["decision"])
            self.assertIn("manual_override", report["final_decision"]["reason"])

    def test_diagnostics_do_not_change_immutable_reconciliation_fields(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Migros Zurich", "-45.20", "954.80")
            result = make_processing_result((transaction,))
            categorized = categorize_reconciled_transactions(result, tmpdir)
            original_row = categorized.assignments[0]
            original_immutable_fields = (
                transaction.signed_amount,
                transaction.running_balance,
                transaction.row_type,
                result.reconciliation_rows[0].reconciliation_status,
                result.reconciliation_rows[0].reconciliation_difference,
            )

            diagnostics = collect_categorization_diagnostics(tmpdir)

            self.assertEqual(1, diagnostics["category_assignment_row_count"])
            self.assertEqual(
                original_immutable_fields,
                (
                    transaction.signed_amount,
                    transaction.running_balance,
                    transaction.row_type,
                    result.reconciliation_rows[0].reconciliation_status,
                    result.reconciliation_rows[0].reconciliation_difference,
                ),
            )
            self.assertEqual("local_rule", original_row.category_source)
            self.assertEqual("Groceries", original_row.category)

    def test_enrichment_failure_summary_writer_creates_report(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Mystery Vendor", "-18.00", "982.00")
            result = make_processing_result((transaction,))
            categorize_reconciled_transactions(
                result,
                tmpdir,
                options=CategorizationOptions(allow_cached_web_enrichment=True, allow_live_web_enrichment=True),
                web_enricher=OptionalWebMerchantEnricher(lookup_client=lambda _lookup_key, _description: None),
            )

            summary = write_enrichment_failure_summary(tmpdir)

            self.assertEqual(1, summary["failed_row_count"])
            self.assertTrue(Path(summary["report_path"]).exists())

    def test_rule_creation_from_manual_correction(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transactions = (
                make_normalized_transaction(1, "Debit card payment Local Bakery", "-8.00", "992.00"),
                make_normalized_transaction(2, "Debit card payment Local Bakery", "-12.00", "980.00"),
            )
            result = make_processing_result(transactions)
            first = categorize_reconciled_transactions(result, tmpdir)
            result = ProcessingResult(**{**result.__dict__, "categorization_result": first})

            rule_id = create_rule_from_manual_correction(
                tmpdir,
                result,
                first.assignments[0].transaction_key,
                "Dining",
                "Bakery",
            )
            refreshed = categorize_reconciled_transactions(result, tmpdir)

            self.assertGreater(rule_id, 0)
            self.assertTrue(all(item.category == "Dining" for item in refreshed.assignments))

    def test_categorization_is_skipped_when_reconciliation_fails(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_normalized_transaction(1, "Debit card payment Migros Zurich", "-10.00", "990.00")
            result = make_processing_result((transaction,))
            mismatch_result = ProcessingResult(
                batch=result.batch,
                metadata=result.metadata,
                transactions=result.transactions,
                reconciliation_rows=(
                    ReconciliationRow(
                        transaction=transaction,
                        expected_balance=Decimal("995.00"),
                        reconciliation_difference=Decimal("-5.00"),
                        reconciliation_status="mismatch",
                    ),
                ),
                anomalies=result.anomalies,
                pdf_audit=result.pdf_audit,
                document_comparison=result.document_comparison,
                audit_summary=result.audit_summary,
                output_directory=result.output_directory,
            )

            categorization = categorize_reconciled_transactions(mismatch_result, tmpdir)

            self.assertTrue(categorization.skipped)
            self.assertEqual((), categorization.assignments)

    def test_process_batch_writes_categorization_outputs(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        with repo_scratch_dir() as tmpdir:
            bank_root = tmpdir / "bank"
            bank_root.mkdir()
            shutil.copy(repo_root / "bank" / "20260403transactions.csv", bank_root / "20260403transactions.csv")
            shutil.copy(repo_root / "bank" / "20260403transactions.pdf", bank_root / "20260403transactions.pdf")

            result = process_batch(
                BatchFileSet(
                    batch_date="20260403",
                    csv_path=bank_root / "20260403transactions.csv",
                    pdf_path=bank_root / "20260403transactions.pdf",
                ),
                bank_root,
            )

            self.assertIsNotNone(result.categorization_result)
            self.assertTrue((bank_root / "output" / "20260403" / "categorized_transactions.csv").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "categorization_rules_export.json").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "merchant_aliases_export.json").exists())


if __name__ == "__main__":
    unittest.main()
