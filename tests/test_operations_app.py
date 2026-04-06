from __future__ import annotations

import tkinter as tk
import unittest
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from finance_mvp.ui.operations_app import OperationalReviewApp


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
        self.saved_categories: list[tuple[tuple[str, ...], str, str]] = []

    def list_bank_batches(self):
        return (StubBatch("20260403"),)

    def list_card_statements(self):
        return (StubCardStatement("202603_SCinvoice", "Swisscard"),)

    def load_transactions(self):
        return self.transactions

    def load_suggestions(self):
        return ()

    def load_duplicates(self):
        return ()

    def load_groups(self):
        return ()

    def list_import_history(self):
        return ()

    def list_monthly_view(self):
        return ()

    def category_choices(self):
        return ("Dining / Coffee", "Groceries / Supermarket", "Shopping / Online", "Transport / Public Transport")

    def load_summary_metrics(self):
        return {
            "transaction_count": 4,
            "pending_validation_count": 2,
            "needs_review_count": 1,
            "pending_suggestion_count": 0,
            "duplicate_count": 0,
            "monthly_row_count": 0,
        }

    def list_card_output_keys(self):
        return ("202603_SCinvoice",)

    def list_rules(self, _source):
        return ()

    def list_mappings(self, _source):
        return ()

    def read_bank_output(self, _name, *, batch_date=None):
        return f"bank output {batch_date or 'latest'}"

    def read_card_output(self, _name, *, statement_key=None):
        return f"card output {statement_key or 'latest'}"

    def find_transaction(self, record_key: str):
        return next((row for row in self.transactions if row.record_key == record_key), None)

    def save_transaction_category(self, record_keys: tuple[str, ...], *, category: str, subcategory: str) -> int:
        self.saved_categories.append((record_keys, category, subcategory))
        return len(record_keys)

    def save_group_override(self, record_keys: tuple[str, ...], *, group_label: str) -> int:
        return len(record_keys)

    def save_validation_state(self, record_keys: tuple[str, ...], *, validation_status: str, note: str = "") -> int:
        return len(record_keys)

    def save_alias(self, _source_system: str, *, alias: str, canonical_merchant: str, payment_type: str) -> None:
        return None

    def save_mapping(self, _source_system: str, *, canonical_merchant: str, category: str, subcategory: str, mapping_source: str = "operations_ui") -> None:
        return None

    def apply_suggestion_decision(self, suggestion_keys: tuple[str, ...], *, decision: str, note: str = ""):
        return {"count": len(suggestion_keys), "decision": decision, "note": note}

    def set_mapping_enabled(self, _source_system: str, _canonical_merchant: str, _enabled: bool) -> None:
        return None

    def delete_mapping(self, _source_system: str, _canonical_merchant: str) -> None:
        return None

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
        self.assertEqual(2, len(self.app.bank_transactions_tree.get_children()))
        self.assertEqual(2, len(self.app.card_transactions_tree.get_children()))

    def test_transaction_tables_show_merchant_values(self) -> None:
        bank_first = self.app.bank_transactions_tree.item(self.app.bank_transactions_tree.get_children()[0], "values")
        card_first = self.app.card_transactions_tree.item(self.app.card_transactions_tree.get_children()[0], "values")
        self.assertEqual("Coffee Shop", bank_first[self.app.BANK_TRANSACTION_COLUMNS.index("merchant")])
        self.assertEqual("Online Retailer", card_first[self.app.CARD_TRANSACTION_COLUMNS.index("merchant")])

    def test_sort_transaction_tree_toggles_on_header_logic(self) -> None:
        self.app.sort_transaction_tree("bank", "amount")
        bank_items = self.app.bank_transactions_tree.get_children()
        first_values = self.app.bank_transactions_tree.item(bank_items[0], "values")
        self.assertEqual("-12.00", first_values[self.app.BANK_TRANSACTION_COLUMNS.index("amount")])
        self.app.sort_transaction_tree("bank", "amount")
        bank_items = self.app.bank_transactions_tree.get_children()
        first_values = self.app.bank_transactions_tree.item(bank_items[0], "values")
        self.assertEqual("-50.00", first_values[self.app.BANK_TRANSACTION_COLUMNS.index("amount")])

    def test_inline_category_edit_uses_existing_save_path(self) -> None:
        tree = self.app.bank_transactions_tree
        item_id = tree.get_children()[0]
        self.app._transaction_editor_var = tk.StringVar(value="Dining")
        self.app._transaction_editor_var.set("Dining Updated")
        self.app._commit_transaction_cell_edit(tree, item_id, "category")
        self.assertEqual([((item_id,), "Dining Updated", "Coffee")], self.app.service.saved_categories)

    def test_generic_tree_sorting_reorders_rows(self) -> None:
        self.app.import_history_tree.insert("", "end", iid="b", values=("20260402", "Account B", "2026-04-01", "2026-04-02", "ok", "8", "8", "0", "none"))
        self.app.import_history_tree.insert("", "end", iid="a", values=("20260401", "Account A", "2026-04-01", "2026-04-01", "ok", "4", "4", "0", "none"))
        self.app.sort_tree(self.app.import_history_tree, "batch_date")
        self.assertEqual(("b", "a"), self.app.import_history_tree.get_children())
        self.app.sort_tree(self.app.import_history_tree, "batch_date")
        self.assertEqual(("a", "b"), self.app.import_history_tree.get_children())


if __name__ == "__main__":
    unittest.main()
