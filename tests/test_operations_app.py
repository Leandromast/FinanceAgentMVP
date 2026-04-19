from __future__ import annotations

import tkinter as tk
import unittest
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from finance_mvp.domain.models import CategoryRule, RuleCondition
from finance_mvp.ui.operations_app import OperationalReviewApp
from finance_mvp.ui.operations_data import (
    BankReconciliationAnomalyRow,
    BankReconciliationSnapshot,
    BankReconciliationTransactionRow,
    GroupingRulePreview,
    GroupingRulePreviewMatch,
)


@dataclass(frozen=True)
class StubBatch:
    batch_date: str
    is_valid: bool = True
    csv_path: Path | None = None
    pdf_path: Path | None = None
    issues: tuple[str, ...] = ()


@dataclass(frozen=True)
class StubCardStatement:
    statement_key: str
    issuer_name: str
    is_valid: bool = True
    csv_path: Path | None = None
    pdf_path: Path | None = None
    issues: tuple[str, ...] = ()


@dataclass(frozen=True)
class StubTransaction:
    record_key: str
    source_system: str
    transaction_id: int
    account_scope: str
    issuer_name: str
    cardholder_name: str
    batch_reference: str
    source_csv_path: str
    source_pdf_path: str
    booking_date: str
    value_date: str
    amount: Decimal
    running_balance: Decimal | None
    row_type: str
    raw_description: str
    canonical_merchant: str
    payment_type: str
    category: str
    subcategory: str
    category_source: str
    knowledge_source: str
    confidence: Decimal
    source_detail: str
    rule_name: str
    needs_review: bool
    user_override: bool
    validation_status: str
    validation_note: str
    group_label: str
    group_override: str
    review_state: str
    semantic_source: str
    suspicious: bool
    duplicate_flag: bool
    seen_in_batches_count: int
    duplicate_import_flag: bool


@dataclass(frozen=True)
class StubSuggestion:
    source_system: str
    suggestion_id: int
    batch_reference: str
    raw_description: str
    payment_type: str
    current_category: str
    current_subcategory: str
    current_category_source: str
    current_confidence: Decimal
    suggested_merchant: str
    suggested_category: str
    suggested_subcategory: str
    confidence_score: Decimal
    source_provider: str
    review_status: str
    review_note: str
    evidence_summary: str


@dataclass(frozen=True)
class StubDuplicate:
    source_system: str
    severity: str
    record_key: str
    issue_type: str
    batch_reference: str
    description: str
    detail: str
    canonical_record_key: str


@dataclass(frozen=True)
class StubMapping:
    canonical_merchant: str
    alias_source: str
    default_category: str
    default_subcategory: str
    mapping_source: str
    enabled: bool
    last_used: str | None
    last_updated: str | None


@dataclass(frozen=True)
class StubDeletePreview:
    source_system: str
    identifier: str
    can_delete: bool = True
    block_reason: str = ""

    def to_text(self) -> str:
        return f"Source: {self.source_system}\nBatch ID: {self.identifier}\nAffected row count: 2"


@dataclass(frozen=True)
class StubDeleteResult:
    source_system: str
    identifier: str
    canonical_rows_removed: int
    canonical_rows_rehomed: int


class StubOperationsService:
    def __init__(self, _project_root: Path) -> None:
        self.transactions = (
            StubTransaction(
                record_key="bank:2",
                source_system="bank",
                transaction_id=2,
                account_scope="bank-account-1",
                issuer_name="bank",
                cardholder_name="",
                batch_reference="20260403",
                source_csv_path="bank/20260403transactions.csv",
                source_pdf_path="bank/20260403transactions.pdf",
                booking_date="2026-04-02",
                value_date="2026-04-02",
                amount=Decimal("-12.00"),
                running_balance=Decimal("1024.50"),
                row_type="transaction",
                raw_description="Coffee Shop Basel",
                canonical_merchant="Coffee Shop",
                payment_type="debit_card",
                category="Dining",
                subcategory="Coffee",
                category_source="manual_override",
                knowledge_source="operations_ui",
                confidence=Decimal("1.00"),
                source_detail="manual",
                rule_name="",
                needs_review=False,
                user_override=True,
                validation_status="validated",
                validation_note="",
                group_label="",
                group_override="",
                review_state="",
                semantic_source="",
                suspicious=False,
                duplicate_flag=False,
                seen_in_batches_count=1,
                duplicate_import_flag=False,
            ),
            StubTransaction(
                record_key="bank:3",
                source_system="bank",
                transaction_id=3,
                account_scope="bank-account-2",
                issuer_name="bank",
                cardholder_name="",
                batch_reference="20260404",
                source_csv_path="bank/20260404transactions.csv",
                source_pdf_path="bank/20260404transactions.pdf",
                booking_date="2026-03-31",
                value_date="2026-03-31",
                amount=Decimal("-1500.00"),
                running_balance=Decimal("5000.00"),
                row_type="transaction",
                raw_description="Landlord AG April",
                canonical_merchant="Landlord AG",
                payment_type="standing_order",
                category="",
                subcategory="",
                category_source="uncategorized",
                knowledge_source="",
                confidence=Decimal("0.42"),
                source_detail="",
                rule_name="",
                needs_review=True,
                user_override=False,
                validation_status="pending",
                validation_note="",
                group_label="recurring-rent",
                group_override="",
                review_state="pending",
                semantic_source="",
                suspicious=True,
                duplicate_flag=False,
                seen_in_batches_count=2,
                duplicate_import_flag=True,
            ),
            StubTransaction(
                record_key="bank:1",
                source_system="bank",
                transaction_id=1,
                account_scope="bank-account-1",
                issuer_name="bank",
                cardholder_name="",
                batch_reference="20260403",
                source_csv_path="bank/20260403transactions.csv",
                source_pdf_path="bank/20260403transactions.pdf",
                booking_date="2026-04-01",
                value_date="2026-04-01",
                amount=Decimal("-50.00"),
                running_balance=Decimal("1036.50"),
                row_type="transaction",
                raw_description="Grocery Store",
                canonical_merchant="Grocery Store",
                payment_type="debit_card",
                category="Groceries",
                subcategory="Supermarket",
                category_source="local_rule",
                knowledge_source="rule",
                confidence=Decimal("0.95"),
                source_detail="rule",
                rule_name="Groceries",
                needs_review=False,
                user_override=False,
                validation_status="pending",
                validation_note="",
                group_label="",
                group_override="",
                review_state="",
                semantic_source="",
                suspicious=False,
                duplicate_flag=False,
                seen_in_batches_count=1,
                duplicate_import_flag=False,
            ),
            StubTransaction(
                record_key="card:2",
                source_system="card",
                transaction_id=2,
                account_scope="card-account-1",
                issuer_name="Swisscard",
                cardholder_name="Alex",
                batch_reference="202603_SCinvoice",
                source_csv_path="cards/202603_SCinvoice.csv",
                source_pdf_path="cards/202603_SCinvoice.pdf",
                booking_date="2026-03-22",
                value_date="2026-03-21",
                amount=Decimal("-80.00"),
                running_balance=None,
                row_type="purchase",
                raw_description="Online Retailer",
                canonical_merchant="Online Retailer",
                payment_type="credit_card",
                category="Shopping",
                subcategory="Online",
                category_source="merchant_mapping",
                knowledge_source="mapping",
                confidence=Decimal("0.80"),
                source_detail="mapping",
                rule_name="",
                needs_review=True,
                user_override=False,
                validation_status="pending",
                validation_note="",
                group_label="",
                group_override="",
                review_state="",
                semantic_source="",
                suspicious=True,
                duplicate_flag=False,
                seen_in_batches_count=1,
                duplicate_import_flag=False,
            ),
            StubTransaction(
                record_key="card:1",
                source_system="card",
                transaction_id=1,
                account_scope="card-account-1",
                issuer_name="Swisscard",
                cardholder_name="Alex",
                batch_reference="202603_SCinvoice",
                source_csv_path="cards/202603_SCinvoice.csv",
                source_pdf_path="cards/202603_SCinvoice.pdf",
                booking_date="2026-03-20",
                value_date="2026-03-19",
                amount=Decimal("-30.00"),
                running_balance=None,
                row_type="purchase",
                raw_description="Train Ticket",
                canonical_merchant="SBB",
                payment_type="credit_card",
                category="Transport",
                subcategory="Public Transport",
                category_source="local_rule",
                knowledge_source="rule",
                confidence=Decimal("0.90"),
                source_detail="rule",
                rule_name="Transport",
                needs_review=False,
                user_override=False,
                validation_status="validated",
                validation_note="",
                group_label="",
                group_override="",
                review_state="",
                semantic_source="",
                suspicious=False,
                duplicate_flag=False,
                seen_in_batches_count=1,
                duplicate_import_flag=False,
            ),
        )
        self.suggestions = (
            StubSuggestion(
                source_system="bank",
                suggestion_id=101,
                batch_reference="20260403",
                raw_description="Coffee Shop Basel",
                payment_type="debit_card",
                current_category="Dining",
                current_subcategory="Coffee",
                current_category_source="manual_override",
                current_confidence=Decimal("1.00"),
                suggested_merchant="Coffee Shop",
                suggested_category="Dining",
                suggested_subcategory="Coffee",
                confidence_score=Decimal("0.96"),
                source_provider="manual-review",
                review_status="pending",
                review_note="",
                evidence_summary="Matched merchant text from Basel coffee purchase",
            ),
            StubSuggestion(
                source_system="card",
                suggestion_id=202,
                batch_reference="202603_SCinvoice",
                raw_description="Online Retailer",
                payment_type="credit_card",
                current_category="Shopping",
                current_subcategory="Online",
                current_category_source="merchant_mapping",
                current_confidence=Decimal("0.80"),
                suggested_merchant="Online Retailer",
                suggested_category="Shopping",
                suggested_subcategory="Online",
                confidence_score=Decimal("0.88"),
                source_provider="web-enrichment",
                review_status="validated",
                review_note="accepted",
                evidence_summary="Provider matched retailer profile and category evidence",
            ),
            StubSuggestion(
                source_system="card",
                suggestion_id=203,
                batch_reference="202603_SCinvoice",
                raw_description="Train Ticket",
                payment_type="credit_card",
                current_category="Transport",
                current_subcategory="Public Transport",
                current_category_source="local_rule",
                current_confidence=Decimal("0.90"),
                suggested_merchant="SBB",
                suggested_category="Transport",
                suggested_subcategory="Public Transport",
                confidence_score=Decimal("0.82"),
                source_provider="web-enrichment",
                review_status="deferred",
                review_note="later",
                evidence_summary="Transit evidence from operator lookup",
            ),
        )
        self.duplicates = (
            StubDuplicate(
                source_system="bank",
                severity="high",
                record_key="bank-repair:88",
                issue_type="repair",
                batch_reference="20260403",
                description="Duplicate repair 88",
                detail="canonical=2 | duplicate=99 | reason=fingerprint_match",
                canonical_record_key="bank:2",
            ),
            StubDuplicate(
                source_system="card",
                severity="warning",
                record_key="card-run:15",
                issue_type="import_run",
                batch_reference="202603_SCinvoice",
                description="Card import 202603_SCinvoice",
                detail="duplicate_status=overlap_detected | duplicates=1",
                canonical_record_key="card:1",
            ),
        )
        self.rules = (
            CategoryRule(
                rule_id=11,
                priority=20,
                category="Dining",
                subcategory="Coffee",
                match_type="exact",
                pattern="Coffee Shop",
                confidence=Decimal("0.96"),
                is_active=True,
                source="operations_ui",
                conditions=(
                    RuleCondition(field_name="canonical_merchant", operator="equals", value="Coffee Shop"),
                    RuleCondition(field_name="payment_type", operator="equals", value="debit_card"),
                ),
                name="Coffee Shop narrow",
            ),
            CategoryRule(
                rule_id=12,
                priority=40,
                category="Shopping",
                subcategory="Online",
                match_type="contains",
                pattern="retailer",
                confidence=Decimal("0.82"),
                is_active=False,
                source="local",
                conditions=(
                    RuleCondition(field_name="raw_description", operator="contains", value="Retailer"),
                ),
                name="Retailer contains",
            ),
        )
        self.mappings = (
            StubMapping(
                canonical_merchant="Coffee Shop",
                alias_source="Coffee Shop Basel",
                default_category="Dining",
                default_subcategory="Coffee",
                mapping_source="operations_ui",
                enabled=True,
                last_used="2026-04-02 08:15:00",
                last_updated="2026-04-02 08:15:00",
            ),
        )
        self.saved_categories: list[tuple[tuple[str, ...], str, str]] = []
        self.saved_aliases: list[tuple[str, str, str, str]] = []
        self.saved_mappings: list[tuple[str, str, str, str, str]] = []
        self.created_rules: list[tuple[str, str, str]] = []
        self.saved_validation_states: list[tuple[tuple[str, ...], str, str]] = []
        self.saved_grouping_rules: list[tuple[str, str, str, str, str, str, str, str, str]] = []
        self.saved_category_definitions: list[tuple[str, str]] = []
        self.rule_enabled_updates: list[tuple[str, int, bool]] = []
        self.deleted_rules: list[tuple[str, int]] = []
        self.cloned_rules: list[tuple[str, int]] = []
        self.deleted_batches: list[tuple[str, str]] = []

    def list_bank_batches(self):
        return (StubBatch("20260403"),)

    def list_card_statements(self):
        return (StubCardStatement("202603_SCinvoice", "Swisscard"),)

    def load_transactions(self):
        return self.transactions

    def load_suggestions(self):
        return self.suggestions

    def load_duplicates(self):
        return self.duplicates

    def load_groups(self):
        return ()

    def list_import_history(self):
        return ()

    def list_monthly_view(self):
        return ()

    def category_choices(self):
        return ("Dining / Coffee", "Groceries / Supermarket", "Shopping / Online", "Transport / Public Transport")

    def category_names(self):
        return ("Dining", "Groceries", "Shopping", "Transport")

    def subcategory_names(self):
        return ("Coffee", "Online", "Public Transport", "Supermarket")

    def load_summary_metrics(self):
        return {
            "transaction_count": 5,
            "pending_validation_count": 3,
            "needs_review_count": 2,
            "pending_suggestion_count": 1,
            "duplicate_count": 2,
            "monthly_row_count": 0,
        }

    def list_card_output_keys(self):
        return ("202603_SCinvoice",)

    def list_delete_targets(self, source_system: str):
        if source_system == "bank":
            return ("20260403",)
        return ()

    def preview_batch_delete(self, source_system: str, identifier: str):
        return StubDeletePreview(source_system=source_system, identifier=identifier)

    def delete_batch(self, source_system: str, identifier: str):
        self.deleted_batches.append((source_system, identifier))
        return StubDeleteResult(
            source_system=source_system,
            identifier=identifier,
            canonical_rows_removed=1,
            canonical_rows_rehomed=1,
        )

    def list_rules(self, _source):
        return self.rules

    def list_mappings(self, _source):
        return self.mappings

    def read_bank_output(self, _name, *, batch_date=None):
        return f"bank output {batch_date or 'latest'}"

    def read_card_output(self, _name, *, statement_key=None):
        return f"card output {statement_key or 'latest'}"

    def load_bank_reconciliation_snapshot(self, batch_date=None):
        selected = batch_date or "20260403"
        return BankReconciliationSnapshot(
            batch_date=selected,
            summary_text=f"audit summary {selected}",
            summary_metrics={
                "transaction_count": 2,
                "anomaly_count": 1,
                "reconciliation_failures": 1,
            },
            comparison={
                "closing_balance_match": True,
                "opening_balance_match": True,
                "iban_match": False,
            },
            transactions=(
                BankReconciliationTransactionRow(
                    source_row_number="1",
                    booking_date="2026-04-02",
                    value_date="2026-04-02",
                    raw_description="Balance brought forward",
                    counterparty_guess="",
                    debit="0.00",
                    credit="0.00",
                    signed_amount="0.00",
                    running_balance="100.00",
                    row_type="opening_balance",
                    reconciliation_status="matched",
                    reconciliation_difference="0.00",
                ),
                BankReconciliationTransactionRow(
                    source_row_number="2",
                    booking_date="2026-04-03",
                    value_date="2026-04-03",
                    raw_description="Coffee Shop Basel",
                    counterparty_guess="Coffee Shop",
                    debit="-12.00",
                    credit="0.00",
                    signed_amount="-12.00",
                    running_balance="88.00",
                    row_type="transaction",
                    reconciliation_status="mismatch",
                    reconciliation_difference="-1.00",
                ),
            ),
            anomalies=(
                BankReconciliationAnomalyRow(
                    category="reconciliation_mismatch",
                    severity="high",
                    source_row_number="2",
                    transaction_number="TX-2",
                    message="Running balance mismatch",
                ),
            ),
        )

    def find_transaction(self, record_key: str):
        return next((row for row in self.transactions if row.record_key == record_key), None)

    def save_transaction_category(self, record_keys: tuple[str, ...], *, category: str, subcategory: str) -> int:
        self.saved_categories.append((record_keys, category, subcategory))
        self.saved_category_definitions.append((category, subcategory))
        return len(record_keys)

    def save_group_override(self, record_keys: tuple[str, ...], *, group_label: str) -> int:
        return len(record_keys)

    def save_validation_state(self, record_keys: tuple[str, ...], *, validation_status: str, note: str = "") -> int:
        self.saved_validation_states.append((record_keys, validation_status, note))
        return len(record_keys)

    def save_alias(self, _source_system: str, *, alias: str, canonical_merchant: str, payment_type: str) -> None:
        self.saved_aliases.append((_source_system, alias, canonical_merchant, payment_type))

    def save_mapping(self, _source_system: str, *, canonical_merchant: str, category: str, subcategory: str, mapping_source: str = "operations_ui") -> None:
        self.saved_mappings.append((_source_system, canonical_merchant, category, subcategory, mapping_source))

    def create_narrow_local_rule(self, record_key: str, *, category: str, subcategory: str) -> int:
        self.created_rules.append((record_key, category, subcategory))
        return len(self.created_rules)

    def preview_grouping_rule(
        self,
        *,
        source_scope: str,
        template_key: str,
        canonical_merchant: str,
        description_contains: str = "",
        amount_operator: str = "",
        amount_value: str = "",
    ) -> GroupingRulePreview:
        rows = []
        for row in self.transactions:
            merchant = row.canonical_merchant or row.raw_description
            if source_scope != "both" and row.source_system != source_scope:
                continue
            if merchant.strip().lower() != canonical_merchant.strip().lower():
                continue
            if description_contains and description_contains.strip().lower() not in row.raw_description.lower():
                continue
            if template_key in {"merchant_amount", "merchant_description_amount"}:
                threshold = abs(Decimal(amount_value))
                absolute_amount = abs(row.amount)
                if amount_operator == "=" and absolute_amount != threshold:
                    continue
                if amount_operator == ">=" and absolute_amount < threshold:
                    continue
                if amount_operator == "<=" and absolute_amount > threshold:
                    continue
            rows.append(row)
        return GroupingRulePreview(
            source_scope=source_scope,
            total_matches=len(rows),
            bank_matches=sum(1 for row in rows if row.source_system == "bank"),
            card_matches=sum(1 for row in rows if row.source_system == "card"),
            matched_rows=tuple(
                GroupingRulePreviewMatch(
                    source_system=row.source_system,
                    booking_date=row.booking_date or row.value_date,
                    merchant=row.canonical_merchant or row.raw_description,
                    raw_description=row.raw_description,
                    amount=row.amount,
                    batch_reference=row.batch_reference,
                    category=row.category,
                    subcategory=row.subcategory,
                )
                for row in rows
            ),
        )

    def save_grouping_rule(
        self,
        *,
        source_scope: str,
        group_label: str,
        category: str,
        subcategory: str,
        template_key: str,
        canonical_merchant: str,
        description_contains: str = "",
        amount_operator: str = "",
        amount_value: str = "",
    ) -> int:
        self.saved_category_definitions.append((category, subcategory))
        self.saved_grouping_rules.append(
            (
                source_scope,
                group_label,
                category,
                subcategory,
                template_key,
                canonical_merchant,
                description_contains,
                amount_operator,
                amount_value,
            )
        )
        return len(self.saved_grouping_rules)

    def apply_suggestion_decision(self, suggestion_keys: tuple[str, ...], *, decision: str, note: str = ""):
        return {"count": len(suggestion_keys), "decision": decision, "note": note}

    def set_mapping_enabled(self, _source_system: str, _canonical_merchant: str, _enabled: bool) -> None:
        return None

    def delete_mapping(self, _source_system: str, _canonical_merchant: str) -> None:
        return None

    def set_rule_enabled(self, source_system: str, rule_id: int, enabled: bool) -> None:
        self.rule_enabled_updates.append((source_system, rule_id, enabled))

    def delete_rule(self, source_system: str, rule_id: int) -> None:
        self.deleted_rules.append((source_system, rule_id))

    def clone_rule(self, source_system: str, rule_id: int) -> int:
        self.cloned_rules.append((source_system, rule_id))
        return 99

    def run_bank_reconciliation(self, _batch_date=None):
        raise NotImplementedError

    def ingest_card_statements(self):
        raise NotImplementedError

    def categorize_card_statements(self):
        raise NotImplementedError

    def export_validation_workbook(self, _batch_date=None):
        raise NotImplementedError


class OperationalReviewAppTests(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable in test environment: {exc}")
        self.root.withdraw()
        patcher = patch("finance_mvp.ui.operations_app.OperationalDataService", StubOperationsService)
        self.addCleanup(patcher.stop)
        patcher.start()
        self.app = OperationalReviewApp(self.root, Path.cwd())
        self.root.update_idletasks()

    def tearDown(self) -> None:
        self.root.destroy()

    def test_transactions_are_split_into_bank_and_card_tabs(self) -> None:
        labels = [self.app.transaction_notebook.tab(tab_id, "text") for tab_id in self.app.transaction_notebook.tabs()]
        self.assertEqual(["Bank Transactions", "Card Transactions"], labels)
        self.assertEqual(self.app.BANK_TRANSACTION_COLUMNS, self.app.bank_transactions_tree["columns"])
        self.assertEqual(self.app.CARD_TRANSACTION_COLUMNS, self.app.card_transactions_tree["columns"])
        self.assertEqual(3, len(self.app.bank_transactions_tree.get_children()))
        self.assertEqual(2, len(self.app.card_transactions_tree.get_children()))

    def test_overview_summary_explicitly_breaks_pending_validation_out_by_bank_and_card(self) -> None:
        summary = self.app.summary_var.get()
        overview = self.app.overview_text.get("1.0", "end").strip()

        self.assertIn("PendingValidation=3 (Bank=2, Card=1)", summary)
        self.assertIn("Bank pending validation: 2", overview)
        self.assertIn("Card pending validation: 1", overview)
        self.assertIn("Total pending validation: 3", overview)

    def test_transactions_summary_shows_separate_pending_counts_and_active_grid_counts(self) -> None:
        summary = self.app.transactions_summary_var.get()
        self.assertIn("Bank pending: 2", summary)
        self.assertIn("Card pending: 1", summary)
        self.assertIn("Total pending: 3", summary)
        self.assertIn("Active grid: Bank", summary)
        self.assertIn("Visible rows in active grid: 3", summary)
        self.assertIn("Visible pending in active grid: 2", summary)

        self.app.transaction_notebook.select(self.app.transaction_notebook.tabs()[1])
        self.app._on_transaction_tab_changed()

        summary = self.app.transactions_summary_var.get()
        self.assertIn("Active grid: Card", summary)
        self.assertIn("Visible rows in active grid: 2", summary)
        self.assertIn("Visible pending in active grid: 1", summary)

    def test_transactions_tab_removes_navigation_strip_and_lower_detail_panels(self) -> None:
        root_children = tuple(self.app.root.winfo_children())

        self.assertFalse(any(isinstance(child, ttk.LabelFrame) and child.cget("text") == "UI Navigation" for child in root_children))
        self.assertIsNone(self.app.transaction_detail_text)
        self.assertIsNone(self.app.category_edit_combo)
        self.assertIsNone(self.app.subcategory_edit_combo)

    def test_transaction_tables_show_merchant_values(self) -> None:
        bank_merchants = [
            self.app.bank_transactions_tree.item(item_id, "values")[self.app.BANK_TRANSACTION_COLUMNS.index("merchant")]
            for item_id in self.app.bank_transactions_tree.get_children()
        ]
        card_first = self.app.card_transactions_tree.item(self.app.card_transactions_tree.get_children()[0], "values")
        self.assertIn("Coffee Shop", bank_merchants)
        self.assertIn("Landlord AG", bank_merchants)
        self.assertEqual("Online Retailer", card_first[self.app.CARD_TRANSACTION_COLUMNS.index("merchant")])

    def test_visible_row_actions_keep_bulk_apply_and_review_guidance(self) -> None:
        self.assertIn("operator review state", self.app.review_state_help_var.get())
        self.assertIn("not payment settlement state", self.app.review_state_help_var.get())

    def test_bank_statement_review_tab_shows_reconciliation_rows_and_anomalies(self) -> None:
        review_tabs = [self.app.bank_outputs_notebook.tab(tab_id, "text") for tab_id in self.app.bank_outputs_notebook.tabs()]
        self.assertIn("Statement Review", review_tabs)
        self.assertEqual(2, len(self.app.bank_reconciliation_tree.get_children()))
        self.assertEqual(1, len(self.app.bank_reconciliation_anomalies_tree.get_children()))

        mismatch_values = self.app.bank_reconciliation_tree.item(self.app.bank_reconciliation_tree.get_children()[1], "values")
        anomaly_values = self.app.bank_reconciliation_anomalies_tree.item(
            self.app.bank_reconciliation_anomalies_tree.get_children()[0],
            "values",
        )

        self.assertEqual(
            "mismatch",
            mismatch_values[self.app.BANK_RECONCILIATION_COLUMNS.index("reconciliation_status")],
        )
        self.assertEqual(
            "reconciliation_mismatch",
            anomaly_values[self.app.BANK_RECONCILIATION_ANOMALY_COLUMNS.index("category")],
        )
        self.assertIn("Batch=20260403", self.app.bank_reconciliation_summary_var.get())
        self.assertIn("IBANMatch=False", self.app.bank_reconciliation_summary_var.get())

    def test_sort_transaction_tree_toggles_on_header_logic(self) -> None:
        self.app.sort_transaction_tree("bank", "amount")
        bank_items = self.app.bank_transactions_tree.get_children()
        first_values = self.app.bank_transactions_tree.item(bank_items[0], "values")
        self.assertEqual("-12.00", first_values[self.app.BANK_TRANSACTION_COLUMNS.index("amount")])
        self.app.sort_transaction_tree("bank", "amount")
        bank_items = self.app.bank_transactions_tree.get_children()
        first_values = self.app.bank_transactions_tree.item(bank_items[0], "values")
        self.assertEqual("-1500.00", first_values[self.app.BANK_TRANSACTION_COLUMNS.index("amount")])

    def test_inline_category_edit_uses_existing_save_path(self) -> None:
        tree = self.app.bank_transactions_tree
        item_id = tree.get_children()[0]
        self.app._transaction_editor_var = tk.StringVar(value="Dining")
        self.app._transaction_editor_var.set("Dining Updated")
        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True) as confirm:
            self.app._commit_transaction_cell_edit(tree, item_id, "category")

        self.assertEqual([((item_id,), "Dining Updated", "Coffee")], self.app.service.saved_categories)
        preview_text = confirm.call_args.args[1]
        self.assertIn("Apply scope: selected rows", preview_text)
        self.assertIn("Save this direct grid edit using the standard category override path.", preview_text)

    def test_transactions_filter_dropdowns_use_known_category_values(self) -> None:
        self.assertIsInstance(self.app.transaction_category_combo, ttk.Combobox)
        self.assertIsInstance(self.app.transaction_subcategory_combo, ttk.Combobox)
        self.assertIsInstance(self.app.grouping_category_combo, ttk.Combobox)
        self.assertIsInstance(self.app.grouping_subcategory_combo, ttk.Combobox)
        self.assertEqual("readonly", str(self.app.transaction_category_combo.cget("state")))
        self.assertEqual("readonly", str(self.app.transaction_subcategory_combo.cget("state")))
        self.assertIn("Dining", self.app.grouping_category_combo.cget("values"))
        self.assertIn("Coffee", self.app.grouping_subcategory_combo.cget("values"))
        self.assertIn("Dining", self.app.transaction_category_combo.cget("values"))
        self.assertIn("Coffee", self.app.transaction_subcategory_combo.cget("values"))

    def test_transactions_tab_keeps_grid_dominant_and_visible_row_actions_above_it(self) -> None:
        self.assertFalse(hasattr(self.app, "transaction_bottom_section"))
        self.assertEqual(
            "Preview + Apply To Visible Rows",
            self.app.bulk_apply_visible_button.cget("text"),
        )
        self.assertEqual("2", str(self.app.transaction_notebook.master.grid_info()["row"]))

    def test_bank_transaction_filters_include_operator_maintenance_slices_and_scope_filters(self) -> None:
        self.app.origin_var.set("bank")
        self.app.bank_slice_var.set("Low confidence only (<0.80)")
        self.app.bank_batch_scope_var.set("20260404")
        self.app.bank_account_scope_var.set("bank-account-2")

        self.app.populate_transactions()

        self.assertEqual(("bank:3",), self.app.bank_transactions_tree.get_children())
        self.assertEqual(0, len(self.app.card_transactions_tree.get_children()))

    def test_transaction_filters_support_merchant_description_category_and_subcategory_together(self) -> None:
        self.app.origin_var.set("card")
        self.app.merchant_filter_var.set("online")
        self.app.description_filter_var.set("retailer")
        self.app.category_var.set("Shopping")
        self.app.subcategory_var.set("Online")

        self.app.populate_transactions()

        self.assertEqual(("card:2",), self.app.card_transactions_tree.get_children())
        self.assertEqual(0, len(self.app.bank_transactions_tree.get_children()))

    def test_grouping_builder_seeds_from_selected_merchant_maintenance_row(self) -> None:
        self.app.mapping_source_var.set("bank")
        self.app.populate_rules_and_mappings()

        self.app.merchant_maintenance_tree.selection_set("Coffee Shop")
        self.app._on_merchant_maintenance_selection()

        self.assertEqual("Coffee Shop", self.app.grouping_merchant_var.get())
        self.assertEqual("Bank", self.app.grouping_scope_var.get())

    def test_grouping_builder_previews_and_saves_constrained_rule(self) -> None:
        self.app.service.transactions = self.app.service.transactions + (
            StubTransaction(
                record_key="card:9",
                source_system="card",
                transaction_id=9,
                account_scope="card-account-2",
                issuer_name="UBS",
                cardholder_name="Alex",
                batch_reference="202603_UBSCCinvoice",
                source_csv_path="cards/202603_UBSCCinvoice.csv",
                source_pdf_path="cards/202603_UBSCCinvoice.pdf",
                booking_date="2026-03-24",
                value_date="2026-03-24",
                amount=Decimal("-12.00"),
                running_balance=None,
                row_type="purchase",
                raw_description="Coffee Shop Zurich",
                canonical_merchant="Coffee Shop",
                payment_type="credit_card",
                category="Dining",
                subcategory="Coffee",
                category_source="uncategorized",
                knowledge_source="",
                confidence=Decimal("0.42"),
                source_detail="",
                rule_name="",
                needs_review=True,
                user_override=False,
                validation_status="pending",
                validation_note="",
                group_label="",
                group_override="",
                review_state="",
                semantic_source="",
                suspicious=True,
                duplicate_flag=False,
                seen_in_batches_count=1,
                duplicate_import_flag=False,
            ),
        )
        self.app.refresh_all()
        self.app.grouping_scope_var.set("Both")
        self.app.grouping_group_label_var.set("Coffee Routine")
        self.app.grouping_template_var.set("Merchant + Description contains + Amount")
        self.app.grouping_merchant_var.set("Coffee Shop")
        self.app.grouping_category_var.set("Dining")
        self.app.grouping_subcategory_var.set("Coffee")
        self.app.grouping_description_var.set("Coffee Shop")
        self.app.grouping_amount_operator_var.set("=")
        self.app.grouping_amount_value_var.set("12.00")
        self.app._update_grouping_builder_state()

        preview = self.app.preview_grouping_rule()

        self.assertIsNotNone(preview)
        assert preview is not None
        self.assertEqual(2, preview.total_matches)
        self.assertEqual(1, preview.bank_matches)
        self.assertEqual(1, preview.card_matches)
        self.assertIn("Total matches: 2", self.app.grouping_preview_summary_var.get())
        self.assertIn("absolute transaction amount", self.app.grouping_preview_summary_var.get())

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True):
            self.app.save_grouping_rule()

        self.assertEqual(
            [
                (
                    "both",
                    "Coffee Routine",
                    "Dining",
                    "Coffee",
                    "merchant_description_amount",
                    "Coffee Shop",
                    "Coffee Shop",
                    "=",
                    "12.00",
                )
            ],
            self.app.service.saved_grouping_rules,
        )

    def test_grouping_builder_supports_merchant_plus_amount_without_description(self) -> None:
        self.app.service.transactions = self.app.service.transactions + (
            StubTransaction(
                record_key="card:9",
                source_system="card",
                transaction_id=9,
                account_scope="card-account-2",
                issuer_name="UBS",
                cardholder_name="Alex",
                batch_reference="202603_UBSCCinvoice",
                source_csv_path="cards/202603_UBSCCinvoice.csv",
                source_pdf_path="cards/202603_UBSCCinvoice.pdf",
                booking_date="2026-03-24",
                value_date="2026-03-24",
                amount=Decimal("-12.00"),
                running_balance=None,
                row_type="purchase",
                raw_description="Coffee Shop Zurich",
                canonical_merchant="Coffee Shop",
                payment_type="credit_card",
                category="Dining",
                subcategory="Coffee",
                category_source="uncategorized",
                knowledge_source="",
                confidence=Decimal("0.42"),
                source_detail="",
                rule_name="",
                needs_review=True,
                user_override=False,
                validation_status="pending",
                validation_note="",
                group_label="",
                group_override="",
                review_state="",
                semantic_source="",
                suspicious=True,
                duplicate_flag=False,
                seen_in_batches_count=1,
                duplicate_import_flag=False,
            ),
        )
        self.app.refresh_all()
        self.app.grouping_scope_var.set("Both")
        self.app.grouping_group_label_var.set("Coffee Routine")
        self.app.grouping_template_var.set("Merchant + Amount")
        self.app.grouping_merchant_var.set("Coffee Shop")
        self.app.grouping_category_var.set("Dining")
        self.app.grouping_subcategory_var.set("Coffee")
        self.app.grouping_description_var.set("should clear")
        self.app.grouping_amount_operator_var.set("=")
        self.app.grouping_amount_value_var.set("12.00")
        self.app._update_grouping_builder_state()

        self.assertEqual("disabled", str(self.app.grouping_description_entry.cget("state")))
        self.assertEqual("", self.app.grouping_description_var.get())
        self.assertEqual("readonly", str(self.app.grouping_amount_operator_combo.cget("state")))

        preview = self.app.preview_grouping_rule()

        self.assertIsNotNone(preview)
        assert preview is not None
        self.assertEqual(2, preview.total_matches)
        self.assertEqual(1, preview.bank_matches)
        self.assertEqual(1, preview.card_matches)

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True):
            self.app.save_grouping_rule()

        self.assertEqual(
            [
                (
                    "both",
                    "Coffee Routine",
                    "Dining",
                    "Coffee",
                    "merchant_amount",
                    "Coffee Shop",
                    "",
                    "=",
                    "12.00",
                )
            ],
            self.app.service.saved_grouping_rules,
        )

    def test_grouping_builder_requires_category_and_subcategory_only_on_save(self) -> None:
        self.app.grouping_scope_var.set("Bank")
        self.app.grouping_group_label_var.set("Coffee Routine")
        self.app.grouping_template_var.set("Merchant")
        self.app.grouping_merchant_var.set("Coffee Shop")
        self.app.grouping_category_var.set("")
        self.app.grouping_subcategory_var.set("")
        self.app._update_grouping_builder_state()

        preview = self.app.preview_grouping_rule()

        self.assertIsNotNone(preview)
        assert preview is not None

        with patch("finance_mvp.ui.operations_app.messagebox.showinfo") as info_box:
            self.app.save_grouping_rule()

        self.assertEqual([], self.app.service.saved_grouping_rules)
        self.assertEqual("Category is required.", info_box.call_args.args[1])

        self.app.grouping_category_var.set("Dining")
        with patch("finance_mvp.ui.operations_app.messagebox.showinfo") as info_box:
            self.app.save_grouping_rule()

        self.assertEqual([], self.app.service.saved_grouping_rules)
        self.assertEqual("Subcategory is required.", info_box.call_args.args[1])

    def test_grouping_builder_accepts_new_typed_category_values_and_persists_them(self) -> None:
        self.app.grouping_scope_var.set("Bank")
        self.app.grouping_group_label_var.set("Fresh Rule")
        self.app.grouping_template_var.set("Merchant")
        self.app.grouping_merchant_var.set("Fresh Merchant")
        self.app.grouping_category_var.set("New Category")
        self.app.grouping_subcategory_var.set("New Subcategory")
        self.app._update_grouping_builder_state()

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True):
            self.app.save_grouping_rule()

        self.assertEqual(
            [("New Category", "New Subcategory")],
            self.app.service.saved_category_definitions,
        )
        self.assertEqual("Saved grouping rule 1 for Fresh Rule", self.app.status_var.get())

    def test_seed_grouping_builder_from_selected_transaction_prefills_category_and_subcategory(self) -> None:
        item_id = "bank:2"
        self.app.bank_transactions_tree.selection_set(item_id)
        self.app._on_transaction_selection()

        self.app.seed_grouping_builder_from_selected_transaction()

        self.assertEqual("Coffee Shop", self.app.grouping_merchant_var.get())
        self.assertEqual("Dining", self.app.grouping_category_var.get())
        self.assertEqual("Coffee", self.app.grouping_subcategory_var.get())

    def test_grouping_builder_preview_uses_grid_with_expected_columns(self) -> None:
        self.app.grouping_scope_var.set("Bank")
        self.app.grouping_group_label_var.set("Coffee Routine")
        self.app.grouping_template_var.set("Merchant")
        self.app.grouping_merchant_var.set("Coffee Shop")
        self.app._update_grouping_builder_state()

        preview = self.app.preview_grouping_rule()

        self.assertIsNotNone(preview)
        assert preview is not None
        self.assertEqual(self.app.GROUPING_PREVIEW_COLUMNS, self.app.grouping_preview_tree["columns"])
        self.assertEqual(("preview:0",), self.app.grouping_preview_tree.get_children())
        row_values = self.app.grouping_preview_tree.item("preview:0", "values")
        self.assertEqual("bank", row_values[0])
        self.assertEqual("2026-04-02", row_values[1])
        self.assertEqual("Coffee Shop", row_values[2])
        self.assertEqual("-12.00", row_values[3])
        self.assertEqual("20260403", row_values[4])
        self.assertEqual("Coffee Shop Basel", row_values[5])
        self.assertEqual("Dining", row_values[6])
        self.assertEqual("Coffee", row_values[7])

    def test_grouping_builder_preview_shows_all_matches_without_sample_wording(self) -> None:
        extra_rows = tuple(
            StubTransaction(
                record_key=f"bank:extra:{index}",
                source_system="bank",
                transaction_id=100 + index,
                account_scope="bank-account-1",
                issuer_name="bank",
                cardholder_name="",
                batch_reference="20260403",
                source_csv_path="bank/20260403transactions.csv",
                source_pdf_path="bank/20260403transactions.pdf",
                booking_date=f"2026-04-{10 + index:02d}",
                value_date=f"2026-04-{10 + index:02d}",
                amount=Decimal("-12.00"),
                running_balance=Decimal("900.00"),
                row_type="transaction",
                raw_description=f"Coffee Shop Variant {index}",
                canonical_merchant="Coffee Shop",
                payment_type="debit_card",
                category="Dining",
                subcategory="Coffee",
                category_source="local_rule",
                knowledge_source="rule",
                confidence=Decimal("0.90"),
                source_detail="rule",
                rule_name="Coffee",
                needs_review=False,
                user_override=False,
                validation_status="pending",
                validation_note="",
                group_label="",
                group_override="",
                review_state="",
                semantic_source="",
                suspicious=False,
                duplicate_flag=False,
                seen_in_batches_count=1,
                duplicate_import_flag=False,
            )
            for index in range(1, 6)
        )
        self.app.service.transactions = self.app.service.transactions + extra_rows
        self.app.refresh_all()
        self.app.grouping_scope_var.set("Bank")
        self.app.grouping_template_var.set("Merchant")
        self.app.grouping_merchant_var.set("Coffee Shop")
        self.app._update_grouping_builder_state()

        preview = self.app.preview_grouping_rule()

        self.assertIsNotNone(preview)
        assert preview is not None
        self.assertEqual(6, preview.total_matches)
        self.assertEqual(6, len(self.app.grouping_preview_tree.get_children()))
        summary = self.app.grouping_preview_summary_var.get()
        self.assertIn("Total matches: 6", summary)
        self.assertIn("Preview grid shows all matched rows.", summary)
        self.assertNotIn("sample", summary.lower())
        formatted = self.app._format_grouping_preview(preview)
        self.assertIn("Matched rows:", formatted)
        self.assertNotIn("sample", formatted.lower())

    def test_targeting_tree_cell_allows_individual_value_copy(self) -> None:
        tree = self.app.bank_transactions_tree
        self.app._set_tree_cell_selection(tree, "bank:2", "#2")

        self.assertIn("Selected cell: merchant = Coffee Shop", self.app.status_var.get())
        self.app.copy_selected_tree_cell()

        self.assertEqual("Coffee Shop", self.root.clipboard_get())
        self.assertEqual("Copied cell merchant", self.app.status_var.get())

    def test_copy_selected_tree_row_uses_tab_delimited_visible_values(self) -> None:
        tree = self.app.grouping_preview_tree
        self.app.grouping_scope_var.set("Bank")
        self.app.grouping_template_var.set("Merchant")
        self.app.grouping_merchant_var.set("Coffee Shop")
        self.app._update_grouping_builder_state()
        self.app.preview_grouping_rule()
        tree.focus_set()
        self.app._set_tree_cell_selection(tree, "preview:0", "#3")

        self.app.copy_selected_tree_row()

        self.assertEqual(
            "bank\t2026-04-02\tCoffee Shop\t-12.00\t20260403\tCoffee Shop Basel\tDining\tCoffee",
            self.root.clipboard_get(),
        )

    def test_operational_grids_register_excel_like_copy_bindings(self) -> None:
        for tree in (
            self.app.bank_transactions_tree,
            self.app.card_transactions_tree,
            self.app.grouping_preview_tree,
            self.app.merchant_maintenance_tree,
            self.app.suggestions_tree,
            self.app.duplicates_tree,
            self.app.bank_reconciliation_tree,
            self.app.bank_reconciliation_anomalies_tree,
        ):
            self.assertTrue(tree.bind("<Control-c>"))
            self.assertTrue(tree.bind("<Button-3>"))

    def test_transaction_category_filter_matches_parent_category(self) -> None:
        cash_parent = StubTransaction(
            record_key="bank:4",
            source_system="bank",
            transaction_id=4,
            account_scope="bank-account-1",
            issuer_name="bank",
            cardholder_name="",
            batch_reference="20260405",
            source_csv_path="bank/20260405transactions.csv",
            source_pdf_path="bank/20260405transactions.pdf",
            booking_date="2026-04-05",
            value_date="2026-04-05",
            amount=Decimal("-100.00"),
            running_balance=Decimal("900.00"),
            row_type="transaction",
            raw_description="ATM withdrawal",
            canonical_merchant="ATM",
            payment_type="cash",
            category="Cash",
            subcategory="Withdrawal",
            category_source="local_rule",
            knowledge_source="rule",
            confidence=Decimal("0.90"),
            source_detail="rule",
            rule_name="Cash withdrawal",
            needs_review=False,
            user_override=False,
            validation_status="pending",
            validation_note="",
            group_label="",
            group_override="",
            review_state="",
            semantic_source="",
            suspicious=False,
            duplicate_flag=False,
            seen_in_batches_count=1,
            duplicate_import_flag=False,
        )
        cash_only = StubTransaction(
            record_key="bank:5",
            source_system="bank",
            transaction_id=5,
            account_scope="bank-account-1",
            issuer_name="bank",
            cardholder_name="",
            batch_reference="20260405",
            source_csv_path="bank/20260405transactions.csv",
            source_pdf_path="bank/20260405transactions.pdf",
            booking_date="2026-04-05",
            value_date="2026-04-05",
            amount=Decimal("-20.00"),
            running_balance=Decimal("880.00"),
            row_type="transaction",
            raw_description="Cash adjustment",
            canonical_merchant="Cash Desk",
            payment_type="cash",
            category="Cash",
            subcategory="",
            category_source="manual_override",
            knowledge_source="operations_ui",
            confidence=Decimal("1.00"),
            source_detail="manual",
            rule_name="",
            needs_review=False,
            user_override=True,
            validation_status="validated",
            validation_note="",
            group_label="",
            group_override="",
            review_state="",
            semantic_source="",
            suspicious=False,
            duplicate_flag=False,
            seen_in_batches_count=1,
            duplicate_import_flag=False,
        )
        self.app.service.transactions = self.app.service.transactions + (cash_parent, cash_only)
        self.app.refresh_all()

        self.app.category_var.set("Cash")
        self.app.populate_transactions()

        self.assertEqual(("bank:4", "bank:5"), self.app.bank_transactions_tree.get_children())
        self.assertIn("Cash", self.app.transaction_category_combo.cget("values"))
        self.assertIn("Withdrawal", self.app.transaction_subcategory_combo.cget("values"))

    def test_transaction_category_and_subcategory_filters_match_exact_values(self) -> None:
        cash_parent = StubTransaction(
            record_key="bank:4",
            source_system="bank",
            transaction_id=4,
            account_scope="bank-account-1",
            issuer_name="bank",
            cardholder_name="",
            batch_reference="20260405",
            source_csv_path="bank/20260405transactions.csv",
            source_pdf_path="bank/20260405transactions.pdf",
            booking_date="2026-04-05",
            value_date="2026-04-05",
            amount=Decimal("-100.00"),
            running_balance=Decimal("900.00"),
            row_type="transaction",
            raw_description="ATM withdrawal",
            canonical_merchant="ATM",
            payment_type="cash",
            category="Cash",
            subcategory="Withdrawal",
            category_source="local_rule",
            knowledge_source="rule",
            confidence=Decimal("0.90"),
            source_detail="rule",
            rule_name="Cash withdrawal",
            needs_review=False,
            user_override=False,
            validation_status="pending",
            validation_note="",
            group_label="",
            group_override="",
            review_state="",
            semantic_source="",
            suspicious=False,
            duplicate_flag=False,
            seen_in_batches_count=1,
            duplicate_import_flag=False,
        )
        cash_only = StubTransaction(
            record_key="bank:5",
            source_system="bank",
            transaction_id=5,
            account_scope="bank-account-1",
            issuer_name="bank",
            cardholder_name="",
            batch_reference="20260405",
            source_csv_path="bank/20260405transactions.csv",
            source_pdf_path="bank/20260405transactions.pdf",
            booking_date="2026-04-05",
            value_date="2026-04-05",
            amount=Decimal("-20.00"),
            running_balance=Decimal("880.00"),
            row_type="transaction",
            raw_description="Cash adjustment",
            canonical_merchant="Cash Desk",
            payment_type="cash",
            category="Cash",
            subcategory="",
            category_source="manual_override",
            knowledge_source="operations_ui",
            confidence=Decimal("1.00"),
            source_detail="manual",
            rule_name="",
            needs_review=False,
            user_override=True,
            validation_status="validated",
            validation_note="",
            group_label="",
            group_override="",
            review_state="",
            semantic_source="",
            suspicious=False,
            duplicate_flag=False,
            seen_in_batches_count=1,
            duplicate_import_flag=False,
        )
        self.app.service.transactions = self.app.service.transactions + (cash_parent, cash_only)
        self.app.refresh_all()

        self.app.category_var.set("Cash")
        self.app.subcategory_var.set("Withdrawal")
        self.app.populate_transactions()

        self.assertEqual(("bank:4",), self.app.bank_transactions_tree.get_children())

    def test_refresh_defaults_selected_bank_batch_to_latest_valid_batch(self) -> None:
        self.app.service.list_bank_batches = lambda: (
            StubBatch("20260418", is_valid=True),
            StubBatch("20260404", is_valid=True),
            StubBatch("20260403", is_valid=True),
        )
        self.app.bank_batch_var.set("")

        self.app.refresh_all()

        self.assertEqual("20260418", self.app.bank_batch_var.get())
        self.assertEqual(("20260418", "20260404", "20260403"), self.app.bank_batch_combo.cget("values"))

    def test_apply_category_to_selected_rows_uses_existing_bulk_save_path(self) -> None:
        items = self.app.bank_transactions_tree.get_children()
        self.app.bank_transactions_tree.selection_set(items[0])
        self.app.bank_transactions_tree.selection_add(items[1])
        self.app.category_edit_var.set("Utilities")
        self.app.subcategory_edit_var.set("Bills")

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True) as confirm:
            self.app.save_category_for_selection()

        self.assertEqual(
            [((items[0], items[1]), "Utilities", "Bills")],
            self.app.service.saved_categories,
        )
        preview_text = confirm.call_args.args[1]
        self.assertIn("Affected rows: 2", preview_text)
        self.assertIn("Apply scope: selected rows", preview_text)
        self.assertIn("Source surface: bank", preview_text)
        self.assertIn("Batch scope: Multiple (2): 20260403, 20260404", preview_text)
        self.assertIn("Account scope: Multiple (2): bank-account-1, bank-account-2", preview_text)

    def test_bulk_apply_visible_rows_uses_active_bank_grid(self) -> None:
        self.app.origin_var.set("bank")
        self.app.bank_batch_scope_var.set("20260403")
        self.app.populate_transactions()
        self.app.bulk_category_var.set("Household")
        self.app.bulk_subcategory_var.set("Visible")

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True) as confirm:
            self.app.save_category_for_visible_rows()

        self.assertEqual(
            [(("bank:2", "bank:1"), "Household", "Visible")],
            self.app.service.saved_categories,
        )
        preview_text = confirm.call_args.args[1]
        self.assertIn("Apply scope: visible rows", preview_text)
        self.assertIn("Affected rows: 2", preview_text)
        self.assertIn("Source surface: bank", preview_text)
        self.assertIn("Batch scope: 20260403", preview_text)
        self.assertEqual("Saved category for 2 visible transaction(s)", self.app.status_var.get())

    def test_mark_visible_rows_validated_uses_existing_review_state_save_path_from_active_grid(self) -> None:
        self.app.origin_var.set("card")
        self.app.validation_var.set("pending")
        self.app.populate_transactions()
        self.app.transaction_notebook.select(self.app.transaction_notebook.tabs()[1])

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True) as confirm:
            self.app.mark_visible_rows_validated()

        self.assertEqual(
            [(
                ("card:2",),
                "validated",
                "",
            )],
            self.app.service.saved_validation_states,
        )
        self.assertIn("Apply scope: visible rows", confirm.call_args.args[1])
        self.assertIn("Affected rows: 1", confirm.call_args.args[1])
        self.assertEqual("Marked 1 visible transaction(s) validated", self.app.status_var.get())

    def test_bulk_apply_visible_rows_blocks_structural_card_rows(self) -> None:
        blocked_card_row = StubTransaction(
            record_key="card:10",
            source_system="card",
            transaction_id=10,
            account_scope="card-account-1",
            issuer_name="Swisscard",
            cardholder_name="Alex",
            batch_reference="202603_SCinvoice",
            source_csv_path="cards/202603_SCinvoice.csv",
            source_pdf_path="cards/202603_SCinvoice.pdf",
            booking_date="2026-03-18",
            value_date="2026-03-18",
            amount=Decimal("80.00"),
            running_balance=None,
            row_type="payment",
            raw_description="Payment Thank You",
            canonical_merchant="Payment Thank You",
            payment_type="credit_card",
            category="",
            subcategory="",
            category_source="uncategorized",
            knowledge_source="",
            confidence=Decimal("0.10"),
            source_detail="",
            rule_name="",
            needs_review=False,
            user_override=False,
            validation_status="pending",
            validation_note="",
            group_label="",
            group_override="",
            review_state="",
            semantic_source="",
            suspicious=False,
            duplicate_flag=False,
            seen_in_batches_count=1,
            duplicate_import_flag=False,
        )
        self.app.service.transactions = self.app.service.transactions + (blocked_card_row,)
        self.app.refresh_all()
        self.app.transaction_notebook.select(self.app.transaction_notebook.tabs()[1])
        self.app.bulk_category_var.set("Shopping")
        self.app.bulk_subcategory_var.set("Visible")

        with patch("finance_mvp.ui.operations_app.messagebox.showinfo") as info_box:
            self.app.save_category_for_visible_rows()

        self.assertEqual([], self.app.service.saved_categories)
        info_message = info_box.call_args.args[1]
        self.assertIn("economic rows only", info_message)
        self.assertIn("payment", info_message)

    def test_bulk_category_cancel_skips_write(self) -> None:
        item_id = self.app.bank_transactions_tree.get_children()[0]
        self.app.bank_transactions_tree.selection_set(item_id)
        self.app.category_edit_var.set("Utilities")

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=False):
            self.app.save_category_for_selection()

        self.assertEqual([], self.app.service.saved_categories)
        self.assertEqual("Bulk category apply cancelled", self.app.status_var.get())

    def test_save_category_and_create_narrow_rule_reuses_existing_paths(self) -> None:
        item_id = self.app.card_transactions_tree.get_children()[0]
        self.app.transaction_notebook.select(self.app.transaction_notebook.tabs()[1])
        self.app.card_transactions_tree.selection_set(item_id)
        self.app.category_edit_var.set("Shopping")
        self.app.subcategory_edit_var.set("Online")

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True) as confirm:
            self.app.save_category_and_create_narrow_rule_for_selection()

        self.assertEqual(
            [((item_id,), "Shopping", "Online")],
            self.app.service.saved_categories,
        )
        self.assertEqual(
            [(item_id, "Shopping", "Online")],
            self.app.service.created_rules,
        )
        preview_text = confirm.call_args.args[1]
        self.assertIn("Apply category: Shopping / Online", preview_text)
        self.assertIn("Also create a narrow local rule from this selected transaction after save.", preview_text)
        self.assertEqual("Saved category and created narrow local rule 1", self.app.status_var.get())

    def test_save_category_and_create_narrow_rule_requires_single_selection(self) -> None:
        items = self.app.bank_transactions_tree.get_children()
        self.app.bank_transactions_tree.selection_set(items[0])
        self.app.bank_transactions_tree.selection_add(items[1])
        self.app.category_edit_var.set("Utilities")

        with patch("finance_mvp.ui.operations_app.messagebox.showinfo") as info_box:
            self.app.save_category_and_create_narrow_rule_for_selection()

        self.assertEqual([], self.app.service.saved_categories)
        self.assertEqual([], self.app.service.created_rules)
        self.assertIn("exactly one selected transaction", info_box.call_args.args[1])

    def test_card_bulk_category_preview_shows_issuer_and_cardholder_scope(self) -> None:
        mixed_card_row = StubTransaction(
            record_key="card:9",
            source_system="card",
            transaction_id=9,
            account_scope="card-account-2",
            issuer_name="UBS Credit Cards",
            cardholder_name="Jordan",
            batch_reference="202604_UBSCCinvoice",
            source_csv_path="cards/202604_UBSCCinvoice.csv",
            source_pdf_path="cards/202604_UBSCCinvoice.pdf",
            booking_date="2026-04-01",
            value_date="2026-04-01",
            amount=Decimal("-45.00"),
            running_balance=None,
            row_type="refund",
            raw_description="Retail Refund",
            canonical_merchant="Retail Refund",
            payment_type="credit_card",
            category="",
            subcategory="",
            category_source="uncategorized",
            knowledge_source="",
            confidence=Decimal("0.20"),
            source_detail="",
            rule_name="",
            needs_review=True,
            user_override=False,
            validation_status="pending",
            validation_note="",
            group_label="",
            group_override="",
            review_state="",
            semantic_source="",
            suspicious=False,
            duplicate_flag=False,
            seen_in_batches_count=1,
            duplicate_import_flag=False,
        )
        self.app.service.transactions = self.app.service.transactions + (mixed_card_row,)
        self.app.refresh_all()
        self.app.transaction_notebook.select(self.app.transaction_notebook.tabs()[1])
        self.app.card_transactions_tree.selection_set(("card:2", "card:9"))
        self.app.category_edit_var.set("Shopping")
        self.app.subcategory_edit_var.set("Manual")

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True) as confirm:
            self.app.save_category_for_selection()

        self.assertEqual(
            [(("card:2", "card:9"), "Shopping", "Manual")],
            self.app.service.saved_categories,
        )
        preview_text = confirm.call_args.args[1]
        self.assertIn("Source surface: card", preview_text)
        self.assertIn("Apply scope: selected rows", preview_text)
        self.assertIn("Issuer scope: Multiple (2): Swisscard, UBS Credit Cards", preview_text)
        self.assertIn("Cardholder scope: Multiple (2): Alex, Jordan", preview_text)
        self.assertIn("Allowed row types: Multiple (2): purchase, refund", preview_text)

    def test_card_bulk_category_rejects_non_economic_rows(self) -> None:
        blocked_card_row = StubTransaction(
            record_key="card:10",
            source_system="card",
            transaction_id=10,
            account_scope="card-account-1",
            issuer_name="Swisscard",
            cardholder_name="Alex",
            batch_reference="202603_SCinvoice",
            source_csv_path="cards/202603_SCinvoice.csv",
            source_pdf_path="cards/202603_SCinvoice.pdf",
            booking_date="2026-03-18",
            value_date="2026-03-18",
            amount=Decimal("80.00"),
            running_balance=None,
            row_type="payment",
            raw_description="Payment Thank You",
            canonical_merchant="Payment Thank You",
            payment_type="credit_card",
            category="",
            subcategory="",
            category_source="uncategorized",
            knowledge_source="",
            confidence=Decimal("0.10"),
            source_detail="",
            rule_name="",
            needs_review=False,
            user_override=False,
            validation_status="pending",
            validation_note="",
            group_label="",
            group_override="",
            review_state="",
            semantic_source="",
            suspicious=False,
            duplicate_flag=False,
            seen_in_batches_count=1,
            duplicate_import_flag=False,
        )
        self.app.service.transactions = self.app.service.transactions + (blocked_card_row,)
        self.app.refresh_all()
        self.app.transaction_notebook.select(self.app.transaction_notebook.tabs()[1])
        self.app.card_transactions_tree.selection_set(("card:2", "card:10"))
        self.app.category_edit_var.set("Shopping")

        with patch("finance_mvp.ui.operations_app.messagebox.showinfo") as info_box:
            self.app.save_category_for_selection()

        self.assertEqual([], self.app.service.saved_categories)
        info_message = info_box.call_args.args[1]
        self.assertIn("economic rows only", info_message)
        self.assertIn("payment", info_message)

    def test_create_narrow_rule_only_blocks_non_economic_card_rows(self) -> None:
        blocked_card_row = StubTransaction(
            record_key="card:10",
            source_system="card",
            transaction_id=10,
            account_scope="card-account-1",
            issuer_name="Swisscard",
            cardholder_name="Alex",
            batch_reference="202603_SCinvoice",
            source_csv_path="cards/202603_SCinvoice.csv",
            source_pdf_path="cards/202603_SCinvoice.pdf",
            booking_date="2026-03-18",
            value_date="2026-03-18",
            amount=Decimal("80.00"),
            running_balance=None,
            row_type="payment",
            raw_description="Payment Thank You",
            canonical_merchant="Payment Thank You",
            payment_type="credit_card",
            category="",
            subcategory="",
            category_source="uncategorized",
            knowledge_source="",
            confidence=Decimal("0.10"),
            source_detail="",
            rule_name="",
            needs_review=False,
            user_override=False,
            validation_status="pending",
            validation_note="",
            group_label="",
            group_override="",
            review_state="",
            semantic_source="",
            suspicious=False,
            duplicate_flag=False,
            seen_in_batches_count=1,
            duplicate_import_flag=False,
        )
        self.app.service.transactions = self.app.service.transactions + (blocked_card_row,)
        self.app.refresh_all()
        self.app.transaction_notebook.select(self.app.transaction_notebook.tabs()[1])
        self.app.card_transactions_tree.selection_set("card:10")
        self.app.category_edit_var.set("Shopping")

        with patch("finance_mvp.ui.operations_app.messagebox.showinfo") as info_box:
            self.app.create_narrow_rule_for_selection()

        self.assertEqual([], self.app.service.created_rules)
        info_message = info_box.call_args.args[1]
        self.assertIn("economic rows only", info_message)
        self.assertIn("payment", info_message)

    def test_save_category_and_create_narrow_rule_blocks_non_economic_card_rows(self) -> None:
        blocked_card_row = StubTransaction(
            record_key="card:10",
            source_system="card",
            transaction_id=10,
            account_scope="card-account-1",
            issuer_name="Swisscard",
            cardholder_name="Alex",
            batch_reference="202603_SCinvoice",
            source_csv_path="cards/202603_SCinvoice.csv",
            source_pdf_path="cards/202603_SCinvoice.pdf",
            booking_date="2026-03-18",
            value_date="2026-03-18",
            amount=Decimal("80.00"),
            running_balance=None,
            row_type="payment",
            raw_description="Payment Thank You",
            canonical_merchant="Payment Thank You",
            payment_type="credit_card",
            category="",
            subcategory="",
            category_source="uncategorized",
            knowledge_source="",
            confidence=Decimal("0.10"),
            source_detail="",
            rule_name="",
            needs_review=False,
            user_override=False,
            validation_status="pending",
            validation_note="",
            group_label="",
            group_override="",
            review_state="",
            semantic_source="",
            suspicious=False,
            duplicate_flag=False,
            seen_in_batches_count=1,
            duplicate_import_flag=False,
        )
        self.app.service.transactions = self.app.service.transactions + (blocked_card_row,)
        self.app.refresh_all()
        self.app.transaction_notebook.select(self.app.transaction_notebook.tabs()[1])
        self.app.card_transactions_tree.selection_set("card:10")
        self.app.category_edit_var.set("Shopping")

        with patch("finance_mvp.ui.operations_app.messagebox.showinfo") as info_box:
            self.app.save_category_and_create_narrow_rule_for_selection()

        self.assertEqual([], self.app.service.saved_categories)
        self.assertEqual([], self.app.service.created_rules)
        info_message = info_box.call_args.args[1]
        self.assertIn("economic rows only", info_message)
        self.assertIn("payment", info_message)

    def test_save_as_alias_uses_explicit_promotion_action(self) -> None:
        item_id = self.app.bank_transactions_tree.get_children()[0]
        self.app.bank_transactions_tree.selection_set(item_id)
        self.app._on_transaction_selection()
        self.app.alias_source_var.set("Coffee Shop Basel")
        self.app.alias_merchant_var.set("Coffee Shop")
        self.app.alias_payment_type_var.set("debit_card")

        self.app.save_alias_for_selection()

        self.assertEqual(
            [("bank", "Coffee Shop Basel", "Coffee Shop", "debit_card")],
            self.app.service.saved_aliases,
        )

    def test_save_as_merchant_mapping_uses_explicit_promotion_action(self) -> None:
        item_id = self.app.card_transactions_tree.get_children()[0]
        self.app.transaction_notebook.select(self.app.transaction_notebook.tabs()[1])
        self.app.card_transactions_tree.selection_set(item_id)
        self.app._on_transaction_selection()
        self.app.category_edit_var.set("Shopping")
        self.app.subcategory_edit_var.set("Online")
        self.app.alias_merchant_var.set("Online Retailer")

        self.app.save_mapping_for_selection()

        self.assertEqual(
            [("card", "Online Retailer", "Shopping", "Online", "operations_ui")],
            self.app.service.saved_mappings,
        )

    def test_create_narrow_local_rule_uses_selected_row(self) -> None:
        item_id = self.app.card_transactions_tree.get_children()[0]
        self.app.transaction_notebook.select(self.app.transaction_notebook.tabs()[1])
        self.app.card_transactions_tree.selection_set(item_id)
        self.app._on_transaction_selection()
        self.app.category_edit_var.set("Shopping")
        self.app.subcategory_edit_var.set("Online")

        self.app.create_narrow_rule_for_selection()

        self.assertEqual(
            [(item_id, "Shopping", "Online")],
            self.app.service.created_rules,
        )

    def test_transaction_selection_still_seeds_existing_review_state_variables(self) -> None:
        item_id = "bank:3"
        self.app.bank_transactions_tree.selection_set(item_id)
        self.app._on_transaction_selection()

        self.assertEqual("", self.app.category_edit_var.get())
        self.assertEqual("", self.app.subcategory_edit_var.get())
        self.assertEqual("Landlord AG April", self.app.alias_source_var.get())
        self.assertEqual("Landlord AG", self.app.alias_merchant_var.get())
        self.assertEqual("", self.app.note_var.get())

    def test_rules_tab_keeps_operator_summary_and_merchant_sections_without_attention_queue(self) -> None:
        summary = self.app.rules_maintenance_summary_var.get()

        self.assertIn("Lead with operator decisions", summary)
        self.assertIn("operations-created narrow rule(s)", summary)
        self.assertIn("manual-only merchant(s)", summary)

        merchant_columns = self.app.merchant_maintenance_tree["columns"]
        self.assertIsNone(self.app.rules_attention_tree)
        self.assertEqual(
            ("merchant", "pending_rows", "suspicious_rows", "latest_batch"),
            merchant_columns,
        )

    def test_merchant_maintenance_view_sorts_by_pending_rows_descending(self) -> None:
        order = self.app.merchant_maintenance_tree.get_children()
        landlord = self.app.merchant_maintenance_tree.item("Landlord AG", "values")
        grocery = self.app.merchant_maintenance_tree.item("Grocery Store", "values")
        coffee = self.app.merchant_maintenance_tree.item("Coffee Shop", "values")
        columns = self.app.merchant_maintenance_tree["columns"]

        self.assertEqual("1", landlord[columns.index("pending_rows")])
        self.assertEqual("1", landlord[columns.index("suspicious_rows")])
        self.assertEqual("1", grocery[columns.index("pending_rows")])
        self.assertEqual("0", coffee[columns.index("pending_rows")])
        self.assertEqual(("Landlord AG", "Grocery Store", "Coffee Shop"), order)

    def test_save_grouping_rule_refreshes_and_reselects_merchant_maintenance(self) -> None:
        self.app.merchant_maintenance_tree.selection_set("Coffee Shop")
        self.app._on_merchant_maintenance_selection()
        self.app.grouping_group_label_var.set("Coffee Routine")
        self.app.grouping_template_var.set("Merchant")
        self.app.grouping_category_var.set("Dining")
        self.app.grouping_subcategory_var.set("Coffee")
        self.app._update_grouping_builder_state()

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True):
            self.app.save_grouping_rule()

        self.assertEqual(("Coffee Shop",), self.app.merchant_maintenance_tree.selection())
        self.assertEqual("Coffee Shop", self.app.merchant_maintenance_tree.focus())

    def test_rules_tab_removes_lower_inventory_and_action_sections(self) -> None:
        merchant_grid = self.app.merchant_maintenance_tree.master.master.grid_info()
        grouping_grid = self.app.grouping_preview_tree.master.master.grid_info()

        self.assertIsNone(self.app.rules_tree)
        self.assertIsNone(self.app.mappings_tree)
        self.assertIsNone(self.app.rules_attention_tree)
        self.assertEqual(2, int(merchant_grid["row"]))
        self.assertEqual(0, int(merchant_grid["column"]))
        self.assertEqual(2, int(merchant_grid["columnspan"]))
        self.assertEqual(3, int(grouping_grid["row"]))
        self.assertEqual(0, int(grouping_grid["column"]))
        self.assertEqual(2, int(grouping_grid["columnspan"]))

    def test_delete_batch_uses_preview_and_typed_confirmation(self) -> None:
        self.app.delete_source_var.set("bank")
        self.app._refresh_delete_target_choices()

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True) as confirm:
            with patch("finance_mvp.ui.operations_app.simpledialog.askstring", return_value="20260403"):
                self.app.delete_selected_import()

        self.assertEqual([("bank", "20260403")], self.app.service.deleted_batches)
        self.assertIn("Batch ID: 20260403", confirm.call_args.args[1])
        self.assertIn("Deleted bank 20260403", self.app.status_var.get())

    def test_delete_batch_cancelled_when_typed_identifier_does_not_match(self) -> None:
        self.app.delete_source_var.set("bank")
        self.app._refresh_delete_target_choices()

        with patch("finance_mvp.ui.operations_app.messagebox.askokcancel", return_value=True):
            with patch("finance_mvp.ui.operations_app.simpledialog.askstring", return_value="wrong"):
                self.app.delete_selected_import()

        self.assertEqual([], self.app.service.deleted_batches)
        self.assertEqual("Batch delete cancelled", self.app.status_var.get())

    def test_delete_panel_marks_card_deletion_as_not_supported(self) -> None:
        self.app.delete_source_var.set("card")
        self.app._refresh_delete_target_choices()

        preview_text = self.app.delete_preview_text.get("1.0", "end").strip()
        self.assertIn("not yet supported safely", preview_text)

        with patch("finance_mvp.ui.operations_app.messagebox.showinfo") as info_box:
            self.app.delete_selected_import()

        self.assertEqual([], self.app.service.deleted_batches)
        self.assertIn("not yet supported safely", info_box.call_args.args[1])

    def test_generic_tree_sorting_reorders_rows(self) -> None:
        self.app.import_history_tree.insert("", "end", iid="b", values=("20260402", "Account B", "2026-04-01", "2026-04-02", "ok", "8", "8", "0", "none"))
        self.app.import_history_tree.insert("", "end", iid="a", values=("20260401", "Account A", "2026-04-01", "2026-04-01", "ok", "4", "4", "0", "none"))
        self.app.sort_tree(self.app.import_history_tree, "batch_date")
        self.assertEqual(("b", "a"), self.app.import_history_tree.get_children())
        self.app.sort_tree(self.app.import_history_tree, "batch_date")
        self.assertEqual(("a", "b"), self.app.import_history_tree.get_children())

    def test_suggestion_filters_can_reduce_visible_rows(self) -> None:
        self.assertEqual(3, len(self.app.suggestions_tree.get_children()))

        self.app.suggestion_source_var.set("card")
        self.app.suggestion_provider_var.set("web-enrichment")
        self.app.suggestion_review_state_var.set("Reviewed only")
        self.app.suggestion_search_var.set("transit")
        self.app.populate_suggestions()

        visible = self.app.suggestions_tree.get_children()
        self.assertEqual(("card:203",), visible)

    def test_suggestion_filter_reset_restores_all_rows(self) -> None:
        self.app.suggestion_status_var.set("pending")
        self.app.populate_suggestions()
        self.assertEqual(("bank:101",), self.app.suggestions_tree.get_children())

        self.app.reset_suggestion_filters()

        self.assertEqual(3, len(self.app.suggestions_tree.get_children()))
        self.assertEqual("All", self.app.suggestion_status_var.get())
        self.assertEqual("All", self.app.suggestion_source_var.get())
        self.assertEqual("All", self.app.suggestion_provider_var.get())
        self.assertEqual("All", self.app.suggestion_review_state_var.get())
        self.assertEqual("", self.app.suggestion_search_var.get())

    def test_duplicate_selection_shows_canonical_transaction_context(self) -> None:
        item_id = self.app.duplicates_tree.get_children()[0]
        self.app.duplicates_tree.selection_set(item_id)
        self.app._on_duplicate_selection()

        detail = self.app.duplicate_detail_text.get("1.0", "end").strip()
        self.assertIn("Diagnostic key: bank-repair:88", detail)
        self.assertIn("Canonical target: bank:2", detail)
        self.assertIn("Merchant: Coffee Shop", detail)

    def test_duplicate_jump_focuses_matching_transaction_row(self) -> None:
        self.app.search_var.set("no-match")
        self.app.populate_transactions()
        self.assertEqual(0, len(self.app.bank_transactions_tree.get_children()))

        self.app.duplicates_tree.selection_set("card-run:15")
        self.app.jump_to_selected_duplicate_target()

        current_tab = self.app.transaction_notebook.tab(self.app.transaction_notebook.select(), "text")
        self.assertEqual("Card Transactions", current_tab)
        self.assertEqual(("card:1",), self.app.card_transactions_tree.selection())
        self.assertEqual("", self.app.search_var.get())


if __name__ == "__main__":
    unittest.main()
