from __future__ import annotations

import tkinter as tk
from decimal import Decimal
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

from finance_mvp.domain.models import RuleCondition
from finance_mvp.ui.operations_data import OperationalDataService


class OperationalReviewApp:
    ENTRYPOINT_GUIDANCE = (
        "Recommended daily-use surface: launch_operational_review.py. "
        "Use main.py for deeper legacy reconciliation, historical, and rule-authoring workflows. "
        "Use launch_audit_review.py for specialized audit and review work."
    )
    CARD_BULK_CATEGORY_ROW_TYPES = frozenset({"purchase", "refund", "fee"})
    GROUPING_SCOPE_OPTIONS = ("Bank", "Card", "Both")
    GROUPING_TEMPLATE_OPTIONS = (
        "Merchant",
        "Merchant + Amount",
        "Merchant + Description contains",
        "Merchant + Description contains + Amount",
    )
    GROUPING_AMOUNT_OPERATORS = ("=", ">=", "<=")
    GROUPING_PREVIEW_COLUMNS = (
        "source",
        "date",
        "merchant",
        "amount",
        "batch",
        "raw_description",
        "category",
        "subcategory",
    )
    BANK_TRANSACTION_COLUMNS = (
        "date",
        "merchant",
        "description",
        "amount",
        "current_balance",
        "row_type",
        "category",
        "subcategory",
        "source",
        "confidence",
        "validation",
        "group",
        "batch",
    )
    CARD_TRANSACTION_COLUMNS = (
        "date",
        "merchant",
        "description",
        "amount",
        "row_type",
        "category",
        "subcategory",
        "source",
        "confidence",
        "validation",
        "group",
        "issuer",
        "cardholder",
        "batch",
    )
    BANK_RECONCILIATION_COLUMNS = (
        "source_row_number",
        "booking_date",
        "value_date",
        "raw_description",
        "counterparty_guess",
        "debit",
        "credit",
        "signed_amount",
        "running_balance",
        "row_type",
        "reconciliation_status",
        "reconciliation_difference",
    )
    BANK_RECONCILIATION_ANOMALY_COLUMNS = (
        "category",
        "severity",
        "source_row_number",
        "transaction_number",
        "message",
    )

    def __init__(self, root: tk.Tk, project_root: Path) -> None:
        self.root = root
        self.project_root = Path(project_root)
        self.service = OperationalDataService(self.project_root)
        self.root.title("FinanceAgent Operations Review")
        self.root.geometry("1780x1020")

        self.status_var = tk.StringVar(value="Ready")
        self.summary_var = tk.StringVar(value="")
        self.transactions_summary_var = tk.StringVar(value="")
        self.navigation_help_var = tk.StringVar(value=self.ENTRYPOINT_GUIDANCE)
        self.review_state_help_var = tk.StringVar(
            value=(
                "Review status is operator review state for category/subcategory decisions. "
                "It is not payment settlement state."
            )
        )

        self.search_var = tk.StringVar()
        self.merchant_filter_var = tk.StringVar()
        self.description_filter_var = tk.StringVar()
        self.origin_var = tk.StringVar(value="All")
        self.validation_var = tk.StringVar(value="All")
        self.category_var = tk.StringVar(value="All")
        self.subcategory_var = tk.StringVar(value="All")
        self.only_pending_var = tk.BooleanVar(value=False)
        self.only_suspicious_var = tk.BooleanVar(value=False)
        self.bank_slice_var = tk.StringVar(value="All")
        self.bank_batch_scope_var = tk.StringVar(value="All")
        self.bank_account_scope_var = tk.StringVar(value="All")

        self.category_edit_var = tk.StringVar()
        self.subcategory_edit_var = tk.StringVar()
        self.bulk_category_var = tk.StringVar()
        self.bulk_subcategory_var = tk.StringVar()
        self.alias_source_var = tk.StringVar()
        self.alias_merchant_var = tk.StringVar()
        self.alias_payment_type_var = tk.StringVar()
        self.group_edit_var = tk.StringVar()
        self.note_var = tk.StringVar()

        self.bank_batch_var = tk.StringVar()
        self.card_statement_var = tk.StringVar()
        self.delete_source_var = tk.StringVar(value="bank")
        self.delete_target_var = tk.StringVar()
        self.suggestion_note_var = tk.StringVar()
        self.suggestion_status_var = tk.StringVar(value="All")
        self.suggestion_source_var = tk.StringVar(value="All")
        self.suggestion_provider_var = tk.StringVar(value="All")
        self.suggestion_review_state_var = tk.StringVar(value="All")
        self.suggestion_search_var = tk.StringVar()

        self.mapping_source_var = tk.StringVar(value="bank")
        self.mapping_filter_var = tk.StringVar(value="All")
        self.mapping_search_var = tk.StringVar()
        self.rules_maintenance_summary_var = tk.StringVar(value="")
        self.grouping_scope_var = tk.StringVar(value="Bank")
        self.grouping_template_var = tk.StringVar(value="Merchant")
        self.grouping_group_label_var = tk.StringVar()
        self.grouping_category_var = tk.StringVar()
        self.grouping_subcategory_var = tk.StringVar()
        self.grouping_merchant_var = tk.StringVar()
        self.grouping_description_var = tk.StringVar()
        self.grouping_amount_operator_var = tk.StringVar(value="=")
        self.grouping_amount_value_var = tk.StringVar()
        self.grouping_preview_summary_var = tk.StringVar(value="")

        self._transactions = ()
        self._suggestions = ()
        self._duplicates = ()
        self._groups = ()
        self._history_rows = ()
        self._monthly_rows = ()
        self._bank_batches = ()
        self._card_statements = ()
        self._bank_reconciliation_snapshot = None
        self._transaction_sort_states: dict[tuple[str, str], bool] = {}
        self._tree_sort_states: dict[tuple[int, str], bool] = {}
        self._transaction_editor: tk.Widget | None = None
        self._transaction_editor_var: tk.StringVar | None = None
        self._tree_cell_selection: dict[int, tuple[str, str]] = {}
        self._active_tree_widget: ttk.Treeview | None = None
        self._tree_context_target: tuple[ttk.Treeview, str, str] | None = None
        self._tree_context_menu = tk.Menu(self.root, tearoff=False)
        self._tree_context_menu.add_command(label="Copy Cell", command=self.copy_selected_tree_cell)
        self._tree_context_menu.add_command(label="Copy Row", command=self.copy_selected_tree_row)
        self.rules_tree: ttk.Treeview | None = None
        self.mappings_tree: ttk.Treeview | None = None
        self.category_edit_combo: ttk.Combobox | None = None
        self.subcategory_edit_combo: ttk.Combobox | None = None
        self.transaction_detail_text: tk.Text | None = None

        self._build_layout()
        self.refresh_all()

    def _build_layout(self) -> None:
        toolbar = ttk.Frame(self.root, padding=10)
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="Refresh", command=self.refresh_all).pack(side="left")
        ttk.Button(toolbar, text="Run Bank Reconciliation", command=self.run_selected_bank_batch).pack(
            side="left",
            padx=(8, 0),
        )
        ttk.Button(toolbar, text="Ingest Cards", command=self.ingest_cards).pack(side="left", padx=(8, 0))
        ttk.Button(toolbar, text="Categorize Cards", command=self.categorize_cards).pack(side="left", padx=(8, 0))
        ttk.Button(toolbar, text="Export Validation Workbook", command=self.export_validation_workbook).pack(
            side="left",
            padx=(8, 0),
        )
        ttk.Label(toolbar, textvariable=self.status_var).pack(side="left", padx=(16, 0))

        ttk.Label(self.root, textvariable=self.summary_var, padding=(10, 0)).pack(fill="x")

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self._build_overview_tab(notebook)
        self._build_transactions_tab(notebook)
        self._build_suggestions_tab(notebook)
        self._build_audit_tab(notebook)
        self._build_rules_tab(notebook)
        self._build_recurrence_tab(notebook)

    def _build_navigation_help_strip(self) -> None:
        frame = ttk.LabelFrame(self.root, text="UI Navigation", padding=8)
        frame.pack(fill="x", padx=10, pady=(6, 8))
        ttk.Label(
            frame,
            textvariable=self.navigation_help_var,
            justify="left",
            wraplength=1500,
        ).pack(fill="x")

    def _build_overview_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Overview")
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(1, weight=1)
        frame.rowconfigure(2, weight=1)

        summary = ttk.LabelFrame(frame, text="Operational Summary", padding=8)
        summary.grid(row=0, column=0, columnspan=2, sticky="nsew", pady=(0, 8))
        self.overview_text = self._build_text_widget(summary, height=8)
        self.overview_text.pack(fill="both", expand=True)

        bank_panel = ttk.LabelFrame(frame, text="Bank Batches", padding=8)
        bank_panel.grid(row=1, column=0, sticky="nsew", padx=(0, 4))
        bank_panel.rowconfigure(1, weight=1)
        bank_panel.columnconfigure(0, weight=1)
        top = ttk.Frame(bank_panel)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(top, text="Selected batch").pack(side="left")
        self.bank_batch_combo = ttk.Combobox(top, textvariable=self.bank_batch_var, state="readonly", width=18)
        self.bank_batch_combo.pack(side="left", padx=(8, 8))
        self.bank_batch_combo.bind("<<ComboboxSelected>>", lambda _event: self._populate_bank_outputs())
        bank_batches_container, self.bank_batches_tree = self._build_tree(
            bank_panel,
            ("batch_date", "valid", "csv_path", "pdf_path", "issues"),
        )
        bank_batches_container.grid(row=1, column=0, sticky="nsew")
        self.bank_batches_tree.bind("<<TreeviewSelect>>", self._on_bank_batch_selected)

        card_panel = ttk.LabelFrame(frame, text="Card Statements", padding=8)
        card_panel.grid(row=1, column=1, sticky="nsew", padx=(4, 0))
        card_panel.rowconfigure(1, weight=1)
        card_panel.columnconfigure(0, weight=1)
        top = ttk.Frame(card_panel)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(top, text="Selected statement").pack(side="left")
        self.card_statement_combo = ttk.Combobox(top, textvariable=self.card_statement_var, state="readonly", width=42)
        self.card_statement_combo.pack(side="left", padx=(8, 8))
        self.card_statement_combo.bind("<<ComboboxSelected>>", lambda _event: self._populate_card_outputs())
        card_statements_container, self.card_statements_tree = self._build_tree(
            card_panel,
            ("statement_key", "issuer", "valid", "csv_path", "pdf_path", "issues"),
        )
        card_statements_container.grid(row=1, column=0, sticky="nsew")
        self.card_statements_tree.bind("<<TreeviewSelect>>", self._on_card_statement_selected)

        delete_panel = ttk.LabelFrame(frame, text="Batch Removal", padding=8)
        delete_panel.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(8, 0))
        delete_panel.columnconfigure(3, weight=1)
        delete_panel.rowconfigure(3, weight=1)
        ttk.Label(
            delete_panel,
            text=(
                "Destructive operator action. Raw source files remain on disk. "
                "This removes persisted import records and generated outputs only."
            ),
            justify="left",
            wraplength=1450,
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        ttk.Label(delete_panel, text="Source").grid(row=1, column=0, sticky="w")
        self.delete_source_combo = ttk.Combobox(
            delete_panel,
            textvariable=self.delete_source_var,
            state="readonly",
            width=12,
            values=("bank", "card"),
        )
        self.delete_source_combo.grid(row=1, column=1, sticky="w", padx=(6, 12))
        self.delete_source_combo.bind("<<ComboboxSelected>>", lambda _event: self._refresh_delete_target_choices())
        ttk.Label(delete_panel, text="Imported batch / statement").grid(row=1, column=2, sticky="w")
        self.delete_target_combo = ttk.Combobox(
            delete_panel,
            textvariable=self.delete_target_var,
            state="readonly",
            width=42,
        )
        self.delete_target_combo.grid(row=1, column=3, sticky="ew", padx=(6, 0))
        self.delete_target_combo.bind("<<ComboboxSelected>>", lambda _event: self.populate_delete_preview())
        button_row = ttk.Frame(delete_panel)
        button_row.grid(row=2, column=0, columnspan=4, sticky="w", pady=(8, 8))
        ttk.Button(button_row, text="Refresh Delete Preview", command=self.populate_delete_preview).pack(side="left")
        ttk.Button(button_row, text="Delete Imported Batch / Statement", command=self.delete_selected_import).pack(
            side="left",
            padx=(8, 0),
        )
        self.delete_preview_text = self._build_text_widget(delete_panel, height=10)
        self.delete_preview_text.grid(row=3, column=0, columnspan=4, sticky="nsew")

    def _build_transactions_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Transactions")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(2, weight=1)

        filters = ttk.LabelFrame(frame, text="Filters", padding=8)
        filters.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(filters, text="Search").grid(row=0, column=0, sticky="w")
        ttk.Entry(filters, textvariable=self.search_var, width=34).grid(row=0, column=1, sticky="w", padx=(6, 12))
        ttk.Label(filters, text="Origin").grid(row=0, column=2, sticky="w")
        ttk.Combobox(
            filters,
            textvariable=self.origin_var,
            state="readonly",
            width=12,
            values=("All", "bank", "card"),
        ).grid(row=0, column=3, sticky="w", padx=(6, 12))
        ttk.Label(filters, text="Validation").grid(row=0, column=4, sticky="w")
        ttk.Combobox(
            filters,
            textvariable=self.validation_var,
            state="readonly",
            width=16,
            values=("All", "validated", "pending", "rejected"),
        ).grid(row=0, column=5, sticky="w", padx=(6, 12))
        ttk.Label(filters, text="Merchant").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(filters, textvariable=self.merchant_filter_var, width=34).grid(
            row=1,
            column=1,
            sticky="w",
            padx=(6, 12),
            pady=(8, 0),
        )
        ttk.Label(filters, text="Description").grid(row=1, column=2, sticky="w", pady=(8, 0))
        ttk.Entry(filters, textvariable=self.description_filter_var, width=34).grid(
            row=1,
            column=3,
            columnspan=3,
            sticky="w",
            padx=(6, 12),
            pady=(8, 0),
        )
        ttk.Label(filters, text="Category").grid(row=1, column=6, sticky="w", pady=(8, 0))
        self.transaction_category_combo = ttk.Combobox(
            filters,
            textvariable=self.category_var,
            state="readonly",
            width=22,
        )
        self.transaction_category_combo.grid(row=1, column=7, sticky="w", padx=(6, 12), pady=(8, 0))
        ttk.Label(filters, text="Subcategory").grid(row=1, column=8, sticky="w", pady=(8, 0))
        self.transaction_subcategory_combo = ttk.Combobox(
            filters,
            textvariable=self.subcategory_var,
            state="readonly",
            width=22,
        )
        self.transaction_subcategory_combo.grid(row=1, column=9, sticky="w", padx=(6, 0), pady=(8, 0))
        ttk.Checkbutton(filters, text="Pending only", variable=self.only_pending_var).grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Checkbutton(filters, text="Suspicious only", variable=self.only_suspicious_var).grid(row=2, column=1, sticky="w", pady=(8, 0))
        ttk.Button(filters, text="Apply Filters", command=self.populate_transactions).grid(row=2, column=2, sticky="w", pady=(8, 0))
        ttk.Button(filters, text="Reset", command=self.reset_transaction_filters).grid(row=2, column=3, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(filters, text="Bank slice").grid(row=3, column=0, sticky="w", pady=(8, 0))
        self.bank_slice_combo = ttk.Combobox(
            filters,
            textvariable=self.bank_slice_var,
            state="readonly",
            width=24,
        )
        self.bank_slice_combo.grid(row=3, column=1, sticky="w", padx=(6, 12), pady=(8, 0))
        ttk.Label(filters, text="Bank batch").grid(row=3, column=2, sticky="w", pady=(8, 0))
        self.bank_batch_scope_combo = ttk.Combobox(
            filters,
            textvariable=self.bank_batch_scope_var,
            state="readonly",
            width=18,
        )
        self.bank_batch_scope_combo.grid(row=3, column=3, sticky="w", padx=(6, 12), pady=(8, 0))
        ttk.Label(filters, text="Account").grid(row=3, column=4, sticky="w", pady=(8, 0))
        self.bank_account_scope_combo = ttk.Combobox(
            filters,
            textvariable=self.bank_account_scope_var,
            state="readonly",
            width=20,
        )
        self.bank_account_scope_combo.grid(row=3, column=5, sticky="w", padx=(6, 12), pady=(8, 0))

        bulk_apply = ttk.LabelFrame(frame, text="Visible Row Actions", padding=8)
        bulk_apply.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(
            bulk_apply,
            text="Apply review actions to the rows currently visible in the active transaction grid.",
            justify="left",
            wraplength=1500,
        ).grid(row=0, column=0, columnspan=7, sticky="w", pady=(0, 8))
        ttk.Label(bulk_apply, text="Category").grid(row=1, column=0, sticky="w")
        ttk.Entry(bulk_apply, textvariable=self.bulk_category_var, width=24).grid(
            row=1,
            column=1,
            sticky="w",
            padx=(6, 12),
        )
        ttk.Label(bulk_apply, text="Subcategory").grid(row=1, column=2, sticky="w")
        ttk.Entry(bulk_apply, textvariable=self.bulk_subcategory_var, width=22).grid(
            row=1,
            column=3,
            sticky="w",
            padx=(6, 12),
        )
        self.bulk_apply_visible_button = ttk.Button(
            bulk_apply,
            text="Preview + Apply To Visible Rows",
            command=self.save_category_for_visible_rows,
        )
        self.bulk_apply_visible_button.grid(row=1, column=4, sticky="w")
        ttk.Button(
            bulk_apply,
            text="Mark Visible Rows Validated",
            command=self.mark_visible_rows_validated,
        ).grid(row=1, column=5, sticky="w", padx=(8, 0))
        ttk.Label(
            bulk_apply,
            textvariable=self.review_state_help_var,
            justify="left",
            wraplength=560,
        ).grid(row=1, column=6, sticky="w", padx=(12, 0))

        grid_host = ttk.Frame(frame)
        grid_host.grid(row=2, column=0, sticky="nsew")
        grid_host.columnconfigure(0, weight=1)
        grid_host.rowconfigure(1, weight=1)
        ttk.Label(
            grid_host,
            textvariable=self.transactions_summary_var,
            justify="left",
            wraplength=1500,
        ).grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.transaction_notebook = ttk.Notebook(grid_host)
        self.transaction_notebook.grid(row=1, column=0, sticky="nsew")
        self.transaction_notebook.bind("<<NotebookTabChanged>>", lambda _event: self._on_transaction_tab_changed())

        bank_frame = ttk.Frame(self.transaction_notebook, padding=4)
        self.transaction_notebook.add(bank_frame, text="Bank Transactions")
        bank_frame.columnconfigure(0, weight=1)
        bank_frame.rowconfigure(0, weight=1)
        bank_transactions_container, self.bank_transactions_tree = self._build_tree(
            bank_frame,
            self.BANK_TRANSACTION_COLUMNS,
            sort_callback=lambda column: self.sort_transaction_tree("bank", column),
        )
        bank_transactions_container.grid(row=0, column=0, sticky="nsew")

        card_frame = ttk.Frame(self.transaction_notebook, padding=4)
        self.transaction_notebook.add(card_frame, text="Card Transactions")
        card_frame.columnconfigure(0, weight=1)
        card_frame.rowconfigure(0, weight=1)
        card_transactions_container, self.card_transactions_tree = self._build_tree(
            card_frame,
            self.CARD_TRANSACTION_COLUMNS,
            sort_callback=lambda column: self.sort_transaction_tree("card", column),
        )
        card_transactions_container.grid(row=0, column=0, sticky="nsew")

        self.transaction_trees = {
            "bank": self.bank_transactions_tree,
            "card": self.card_transactions_tree,
        }
        for tree in self.transaction_trees.values():
            tree.bind("<<TreeviewSelect>>", self._on_transaction_selection)
            tree.bind("<Double-1>", self._on_transaction_cell_double_click)
            tree.tag_configure("suspicious", background="#fff0f0")
            tree.tag_configure("pending", background="#fff8d9")
            tree.tag_configure("validated", background="#edf8ed")

    def _build_suggestions_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Suggestions")
        frame.columnconfigure(0, weight=3)
        frame.columnconfigure(1, weight=2)
        frame.rowconfigure(2, weight=1)

        top = ttk.Frame(frame)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(top, text="Review note").pack(side="left")
        ttk.Entry(top, textvariable=self.suggestion_note_var, width=50).pack(side="left", padx=(8, 12))
        ttk.Button(top, text="Validate", command=lambda: self.apply_suggestion_decision("validated")).pack(side="left")
        ttk.Button(top, text="Reject", command=lambda: self.apply_suggestion_decision("rejected")).pack(side="left", padx=(8, 0))
        ttk.Button(top, text="Defer", command=lambda: self.apply_suggestion_decision("deferred")).pack(side="left", padx=(8, 0))

        filters = ttk.LabelFrame(frame, text="Filters", padding=8)
        filters.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(filters, text="Review status").grid(row=0, column=0, sticky="w")
        self.suggestion_status_combo = ttk.Combobox(
            filters,
            textvariable=self.suggestion_status_var,
            state="readonly",
            width=14,
        )
        self.suggestion_status_combo.grid(row=0, column=1, sticky="w", padx=(6, 12))
        ttk.Label(filters, text="Source").grid(row=0, column=2, sticky="w")
        self.suggestion_source_combo = ttk.Combobox(
            filters,
            textvariable=self.suggestion_source_var,
            state="readonly",
            width=12,
        )
        self.suggestion_source_combo.grid(row=0, column=3, sticky="w", padx=(6, 12))
        ttk.Label(filters, text="Provider").grid(row=0, column=4, sticky="w")
        self.suggestion_provider_combo = ttk.Combobox(
            filters,
            textvariable=self.suggestion_provider_var,
            state="readonly",
            width=18,
        )
        self.suggestion_provider_combo.grid(row=0, column=5, sticky="w", padx=(6, 12))
        ttk.Label(filters, text="Reviewed").grid(row=0, column=6, sticky="w")
        ttk.Combobox(
            filters,
            textvariable=self.suggestion_review_state_var,
            state="readonly",
            width=18,
            values=("All", "Pending only", "Reviewed only"),
        ).grid(row=0, column=7, sticky="w", padx=(6, 12))
        ttk.Label(filters, text="Search").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(filters, textvariable=self.suggestion_search_var, width=42).grid(
            row=1,
            column=1,
            columnspan=3,
            sticky="w",
            padx=(6, 12),
            pady=(8, 0),
        )
        ttk.Button(filters, text="Apply Filters", command=self.populate_suggestions).grid(row=1, column=4, sticky="w", pady=(8, 0))
        ttk.Button(filters, text="Reset", command=self.reset_suggestion_filters).grid(row=1, column=5, sticky="w", padx=(8, 0), pady=(8, 0))

        suggestions_container, self.suggestions_tree = self._build_tree(
            frame,
            ("origin", "status", "batch", "description", "current", "suggested", "confidence", "provider"),
        )
        suggestions_container.grid(row=2, column=0, sticky="nsew", padx=(0, 6))
        self.suggestions_tree.tag_configure("pending", background="#fff8d9")
        self.suggestions_tree.bind("<<TreeviewSelect>>", self._on_suggestion_selection)

        detail = ttk.LabelFrame(frame, text="Selected Suggestion", padding=8)
        detail.grid(row=2, column=1, sticky="nsew", padx=(6, 0))
        self.suggestion_detail_text = self._build_text_widget(detail, height=16)
        self.suggestion_detail_text.pack(fill="both", expand=True)

    def _build_audit_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Audit")
        sub = ttk.Notebook(frame)
        sub.pack(fill="both", expand=True)

        bank_frame = ttk.Frame(sub, padding=8)
        sub.add(bank_frame, text="Bank Outputs")
        self.bank_outputs_notebook = ttk.Notebook(bank_frame)
        self.bank_outputs_notebook.pack(fill="both", expand=True)
        self._build_bank_reconciliation_tab(self.bank_outputs_notebook)
        self.bank_audit_text = self._add_text_tab(self.bank_outputs_notebook, "Audit Summary")
        self.bank_comparison_text = self._add_text_tab(self.bank_outputs_notebook, "Comparison")
        self.bank_reconciliation_text = self._add_text_tab(self.bank_outputs_notebook, "Reconciliation")

        card_frame = ttk.Frame(sub, padding=8)
        sub.add(card_frame, text="Card Outputs")
        self.card_outputs_notebook = ttk.Notebook(card_frame)
        self.card_outputs_notebook.pack(fill="both", expand=True)
        self.card_report_text = self._add_text_tab(self.card_outputs_notebook, "Statement Report")
        self.card_audit_text = self._add_text_tab(self.card_outputs_notebook, "Audit Summary")
        self.card_comparison_text = self._add_text_tab(self.card_outputs_notebook, "Comparison")

        diagnostics = ttk.Frame(sub, padding=8)
        sub.add(diagnostics, text="Diagnostics")
        diagnostics.columnconfigure(0, weight=1)
        diagnostics.columnconfigure(1, weight=1)
        diagnostics.rowconfigure(0, weight=1)
        history_container, self.import_history_tree = self._build_tree(
            diagnostics,
            (
                "batch_date",
                "account",
                "period_start",
                "period_end",
                "status",
                "rows",
                "inserted",
                "duplicates",
                "overlap",
            ),
        )
        history_container.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        duplicates_panel = ttk.Frame(diagnostics)
        duplicates_panel.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        duplicates_panel.columnconfigure(0, weight=1)
        duplicates_panel.rowconfigure(0, weight=1)
        duplicates_panel.rowconfigure(1, weight=1)
        duplicates_container, self.duplicates_tree = self._build_tree(
            duplicates_panel,
            ("origin", "severity", "batch", "description", "detail"),
        )
        duplicates_container.grid(row=0, column=0, sticky="nsew")
        self.duplicates_tree.tag_configure("suspicious", background="#fff0f0")
        self.duplicates_tree.bind("<<TreeviewSelect>>", self._on_duplicate_selection)

        duplicate_detail = ttk.LabelFrame(duplicates_panel, text="Selected Duplicate / Overlap", padding=8)
        duplicate_detail.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        duplicate_detail.columnconfigure(0, weight=1)
        duplicate_detail.rowconfigure(0, weight=1)
        self.duplicate_detail_text = self._build_text_widget(duplicate_detail, height=12)
        self.duplicate_detail_text.grid(row=0, column=0, sticky="nsew")
        ttk.Button(
            duplicate_detail,
            text="Jump to Canonical Transaction",
            command=self.jump_to_selected_duplicate_target,
        ).grid(row=1, column=0, sticky="w", pady=(8, 0))

    def _build_rules_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Rules && Mappings")
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(2, weight=1)
        frame.rowconfigure(3, weight=1)

        controls = ttk.Frame(frame)
        controls.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(controls, text="Mapping source").pack(side="left")
        ttk.Combobox(
            controls,
            textvariable=self.mapping_source_var,
            state="readonly",
            width=8,
            values=("bank", "card"),
        ).pack(side="left", padx=(8, 12))
        ttk.Label(controls, text="Enabled").pack(side="left")
        ttk.Combobox(
            controls,
            textvariable=self.mapping_filter_var,
            state="readonly",
            width=10,
            values=("All", "Enabled", "Disabled"),
        ).pack(side="left", padx=(8, 12))
        ttk.Label(controls, text="Search").pack(side="left")
        ttk.Entry(controls, textvariable=self.mapping_search_var, width=24).pack(side="left", padx=(8, 12))
        ttk.Button(controls, text="Refresh", command=self.populate_rules_and_mappings).pack(side="left")

        summary = ttk.LabelFrame(frame, text="Maintenance Summary", padding=8)
        summary.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(
            summary,
            textvariable=self.rules_maintenance_summary_var,
            justify="left",
            wraplength=1450,
        ).pack(fill="x")

        self.rules_attention_tree = None

        merchant_panel = ttk.LabelFrame(frame, text="Merchant-Oriented Maintenance", padding=8)
        merchant_panel.grid(row=2, column=0, columnspan=2, sticky="nsew")
        merchant_panel.columnconfigure(0, weight=1)
        merchant_panel.rowconfigure(0, weight=1)
        merchant_container, self.merchant_maintenance_tree = self._build_tree(
            merchant_panel,
            ("merchant", "pending_rows", "suspicious_rows", "latest_batch"),
        )
        merchant_container.grid(row=0, column=0, sticky="nsew")
        self.merchant_maintenance_tree.bind("<<TreeviewSelect>>", self._on_merchant_maintenance_selection)

        grouping_panel = ttk.LabelFrame(frame, text="Grouping Rule Builder", padding=8)
        grouping_panel.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(8, 0))
        for column in range(8):
            grouping_panel.columnconfigure(column, weight=1 if column in {1, 3, 5, 7} else 0)
        grouping_panel.rowconfigure(6, weight=1)
        ttk.Label(
            grouping_panel,
            text=(
                "Primary operator path: start from Merchant-Oriented Maintenance, preview matched rows, then save a "
                "constrained reusable grouping rule. Every grouping rule now also defines mandatory category and "
                "subcategory intent. Amount uses absolute transaction amount."
            ),
            justify="left",
            wraplength=1450,
        ).grid(row=0, column=0, columnspan=8, sticky="w", pady=(0, 8))
        ttk.Label(grouping_panel, text="Applies to").grid(row=1, column=0, sticky="w")
        ttk.Combobox(
            grouping_panel,
            textvariable=self.grouping_scope_var,
            state="readonly",
            width=12,
            values=self.GROUPING_SCOPE_OPTIONS,
        ).grid(row=1, column=1, sticky="ew", padx=(6, 12))
        ttk.Label(grouping_panel, text="Group label").grid(row=1, column=2, sticky="w")
        ttk.Entry(grouping_panel, textvariable=self.grouping_group_label_var, width=24).grid(
            row=1,
            column=3,
            sticky="ew",
            padx=(6, 12),
        )
        ttk.Label(grouping_panel, text="Template").grid(row=1, column=4, sticky="w")
        self.grouping_template_combo = ttk.Combobox(
            grouping_panel,
            textvariable=self.grouping_template_var,
            state="readonly",
            width=36,
            values=self.GROUPING_TEMPLATE_OPTIONS,
        )
        self.grouping_template_combo.grid(row=1, column=5, columnspan=3, sticky="ew", padx=(6, 0))
        self.grouping_template_combo.bind("<<ComboboxSelected>>", lambda _event: self._update_grouping_builder_state())

        ttk.Label(grouping_panel, text="Merchant").grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(grouping_panel, textvariable=self.grouping_merchant_var, width=28).grid(
            row=2,
            column=1,
            columnspan=3,
            sticky="ew",
            padx=(6, 12),
            pady=(8, 0),
        )
        ttk.Label(grouping_panel, text="Raw description contains").grid(row=2, column=4, sticky="w", pady=(8, 0))
        self.grouping_description_entry = ttk.Entry(
            grouping_panel,
            textvariable=self.grouping_description_var,
            width=36,
        )
        self.grouping_description_entry.grid(row=2, column=5, columnspan=3, sticky="ew", padx=(6, 0), pady=(8, 0))

        ttk.Label(grouping_panel, text="Category").grid(row=3, column=0, sticky="w", pady=(8, 0))
        self.grouping_category_combo = ttk.Combobox(
            grouping_panel,
            textvariable=self.grouping_category_var,
            width=24,
        )
        self.grouping_category_combo.grid(
            row=3,
            column=1,
            columnspan=3,
            sticky="ew",
            padx=(6, 12),
            pady=(8, 0),
        )
        ttk.Label(grouping_panel, text="Subcategory").grid(row=3, column=4, sticky="w", pady=(8, 0))
        self.grouping_subcategory_combo = ttk.Combobox(
            grouping_panel,
            textvariable=self.grouping_subcategory_var,
            width=30,
        )
        self.grouping_subcategory_combo.grid(
            row=3,
            column=5,
            columnspan=3,
            sticky="ew",
            padx=(6, 0),
            pady=(8, 0),
        )

        ttk.Label(grouping_panel, text="Amount condition").grid(row=4, column=0, sticky="w", pady=(8, 0))
        self.grouping_amount_operator_combo = ttk.Combobox(
            grouping_panel,
            textvariable=self.grouping_amount_operator_var,
            state="readonly",
            width=8,
            values=self.GROUPING_AMOUNT_OPERATORS,
        )
        self.grouping_amount_operator_combo.grid(row=4, column=1, sticky="w", padx=(6, 12), pady=(8, 0))
        self.grouping_amount_value_entry = ttk.Entry(
            grouping_panel,
            textvariable=self.grouping_amount_value_var,
            width=18,
        )
        self.grouping_amount_value_entry.grid(row=4, column=2, sticky="w", padx=(6, 12), pady=(8, 0))
        ttk.Button(
            grouping_panel,
            text="Use Selected Transaction",
            command=self.seed_grouping_builder_from_selected_transaction,
        ).grid(row=4, column=4, sticky="w", pady=(8, 0))
        ttk.Button(grouping_panel, text="Preview Matches", command=self.preview_grouping_rule).grid(
            row=4,
            column=5,
            sticky="ew",
            padx=(6, 8),
            pady=(8, 0),
        )
        ttk.Button(grouping_panel, text="Save Grouping Rule", command=self.save_grouping_rule).grid(
            row=4,
            column=6,
            columnspan=2,
            sticky="ew",
            pady=(8, 0),
        )
        ttk.Label(
            grouping_panel,
            textvariable=self.grouping_preview_summary_var,
            justify="left",
            wraplength=1450,
        ).grid(row=5, column=0, columnspan=8, sticky="w", pady=(8, 0))
        grouping_preview_container, self.grouping_preview_tree = self._build_tree(
            grouping_panel,
            self.GROUPING_PREVIEW_COLUMNS,
        )
        grouping_preview_container.grid(row=6, column=0, columnspan=8, sticky="nsew", pady=(8, 0))

        self.grouping_preview_summary_var.set(
            "Select a merchant from Merchant-Oriented Maintenance or seed from a transaction, then preview matches."
        )
        self._update_grouping_builder_state()

    def _build_recurrence_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Recurrence && Monthly")
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(0, weight=1)

        groups_container, self.groups_tree = self._build_tree(
            frame,
            ("group_id", "account_id", "merchant", "description", "category", "frequency", "occurrences", "confidence"),
        )
        groups_container.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        monthly_container, self.monthly_tree = self._build_tree(
            frame,
            (
                "month",
                "account",
                "income",
                "spending",
                "transfer_out",
                "card_payments",
                "investments",
                "fees",
                "taxes",
                "refunds",
                "net_cash_flow",
            ),
        )
        monthly_container.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

    def _build_bank_reconciliation_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Statement Review")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=3)
        frame.rowconfigure(2, weight=2)

        self.bank_reconciliation_summary_var = tk.StringVar(
            value="Bank statement reconciliation context will appear after a batch is selected."
        )
        ttk.Label(
            frame,
            textvariable=self.bank_reconciliation_summary_var,
            justify="left",
            wraplength=1400,
        ).grid(row=0, column=0, sticky="ew", pady=(0, 8))

        transactions_panel = ttk.LabelFrame(frame, text="Statement Transactions", padding=8)
        transactions_panel.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        transactions_panel.columnconfigure(0, weight=1)
        transactions_panel.rowconfigure(0, weight=1)
        transactions_container, self.bank_reconciliation_tree = self._build_tree(
            transactions_panel,
            self.BANK_RECONCILIATION_COLUMNS,
        )
        transactions_container.grid(row=0, column=0, sticky="nsew")
        self.bank_reconciliation_tree.tag_configure("opening_balance", background="#fff7cc")
        self.bank_reconciliation_tree.tag_configure("anomaly", background="#ffe6e6")
        self.bank_reconciliation_tree.tag_configure("mismatch", background="#ffe6e6")

        anomalies_panel = ttk.LabelFrame(frame, text="Anomalies", padding=8)
        anomalies_panel.grid(row=2, column=0, sticky="nsew")
        anomalies_panel.columnconfigure(0, weight=1)
        anomalies_panel.rowconfigure(0, weight=1)
        anomalies_container, self.bank_reconciliation_anomalies_tree = self._build_tree(
            anomalies_panel,
            self.BANK_RECONCILIATION_ANOMALY_COLUMNS,
        )
        anomalies_container.grid(row=0, column=0, sticky="nsew")

    def refresh_all(self) -> None:
        self._close_transaction_editor()
        self._bank_batches = self.service.list_bank_batches()
        self._card_statements = self.service.list_card_statements()
        self._transactions = self.service.load_transactions()
        self._suggestions = self.service.load_suggestions()
        self._duplicates = self.service.load_duplicates()
        self._groups = self.service.load_groups()
        self._history_rows = self.service.list_import_history()
        self._monthly_rows = self.service.list_monthly_view()
        self._refresh_choice_lists()
        self.populate_overview()
        self.populate_transactions()
        self.populate_suggestions()
        self.populate_import_history()
        self.populate_duplicates()
        self.populate_rules_and_mappings()
        self.populate_recurrence_and_monthly()
        self._populate_bank_outputs()
        self._populate_card_outputs()
        self.status_var.set("Data refreshed")

    def _refresh_choice_lists(self) -> None:
        categories = ["All"] + list(self._known_category_names())
        self.transaction_category_combo.configure(values=tuple(categories))
        subcategories = ["All"] + list(self._known_subcategory_names())
        self.transaction_subcategory_combo.configure(values=tuple(subcategories))
        if self.category_var.get() not in categories:
            self.category_var.set("All")
        if self.subcategory_var.get() not in subcategories:
            self.subcategory_var.set("All")
        if self.category_edit_combo is not None:
            self.category_edit_combo.configure(values=self._known_category_names())
        if self.subcategory_edit_combo is not None:
            self.subcategory_edit_combo.configure(values=self._known_subcategory_names())
        self.grouping_category_combo.configure(values=self._known_category_names())
        self.grouping_subcategory_combo.configure(values=self._known_subcategory_names())

        bank_rows = tuple(row for row in self._transactions if row.source_system == "bank")
        bank_slices = (
            "All",
            "Uncategorized only",
            "Needs review only",
            "Low confidence only (<0.80)",
            "Recurring candidate only",
            "Duplicate overlap flagged only",
        )
        bank_batches = ["All"] + sorted({row.batch_reference for row in bank_rows if row.batch_reference}, reverse=True)
        bank_accounts = ["All"] + sorted({row.account_scope for row in bank_rows if row.account_scope})
        self.bank_slice_combo.configure(values=bank_slices)
        self.bank_batch_scope_combo.configure(values=tuple(bank_batches))
        self.bank_account_scope_combo.configure(values=tuple(bank_accounts))
        if self.bank_slice_var.get() not in bank_slices:
            self.bank_slice_var.set("All")
        if self.bank_batch_scope_var.get() not in bank_batches:
            self.bank_batch_scope_var.set("All")
        if self.bank_account_scope_var.get() not in bank_accounts:
            self.bank_account_scope_var.set("All")

        suggestion_statuses = ["All"] + sorted({row.review_status for row in self._suggestions if row.review_status})
        suggestion_sources = ["All"] + sorted({row.source_system for row in self._suggestions if row.source_system})
        suggestion_providers = ["All"] + sorted({row.source_provider for row in self._suggestions if row.source_provider})
        self.suggestion_status_combo.configure(values=tuple(suggestion_statuses))
        self.suggestion_source_combo.configure(values=tuple(suggestion_sources))
        self.suggestion_provider_combo.configure(values=tuple(suggestion_providers))
        if self.suggestion_status_var.get() not in suggestion_statuses:
            self.suggestion_status_var.set("All")
        if self.suggestion_source_var.get() not in suggestion_sources:
            self.suggestion_source_var.set("All")
        if self.suggestion_provider_var.get() not in suggestion_providers:
            self.suggestion_provider_var.set("All")

        bank_values = [batch.batch_date for batch in self._bank_batches if batch.batch_date]
        card_values = list(self.service.list_card_output_keys()) or [
            item.statement_key for item in self._card_statements if item.statement_key
        ]
        self.bank_batch_combo.configure(values=tuple(bank_values))
        self.card_statement_combo.configure(values=tuple(card_values))
        if bank_values and self.bank_batch_var.get() not in bank_values:
            latest_valid_bank_batch = next(
                (batch.batch_date for batch in self._bank_batches if batch.is_valid and batch.batch_date),
                bank_values[0],
            )
            self.bank_batch_var.set(latest_valid_bank_batch)
        if card_values and self.card_statement_var.get() not in card_values:
            self.card_statement_var.set(card_values[-1])
        self._refresh_delete_target_choices()

    def populate_overview(self) -> None:
        metrics = self.service.load_summary_metrics()
        bank_transaction_count = int(
            metrics.get(
                "bank_transaction_count",
                sum(1 for row in self._transactions if row.source_system == "bank"),
            )
        )
        card_transaction_count = int(
            metrics.get(
                "card_transaction_count",
                sum(1 for row in self._transactions if row.source_system == "card"),
            )
        )
        bank_pending_validation_count = sum(
            1
            for row in self._transactions
            if row.source_system == "bank" and (row.validation_status or "pending") != "validated"
        )
        card_pending_validation_count = sum(
            1
            for row in self._transactions
            if row.source_system == "card" and (row.validation_status or "pending") != "validated"
        )
        total_pending_validation_count = bank_pending_validation_count + card_pending_validation_count
        lines = [
            f"Project root: {self.project_root}",
            f"Bank batches discovered: {len(self._bank_batches)}",
            f"Card statements discovered: {len(self._card_statements)}",
            f"Combined transactions loaded: {metrics['transaction_count']}",
            f"Bank transactions loaded: {bank_transaction_count}",
            f"Card transactions loaded: {card_transaction_count}",
            f"Bank pending validation: {bank_pending_validation_count}",
            f"Card pending validation: {card_pending_validation_count}",
            f"Total pending validation: {total_pending_validation_count}",
            f"Needs review: {metrics['needs_review_count']}",
            f"Pending suggestion rows: {metrics['pending_suggestion_count']}",
            f"Duplicate diagnostics: {metrics['duplicate_count']}",
            f"Monthly ledger rows: {metrics['monthly_row_count']}",
        ]
        self._set_text(self.overview_text, "\n".join(lines))
        self.summary_var.set(
            " | ".join(
                [
                    f"Transactions={metrics['transaction_count']} (Bank={bank_transaction_count}, Card={card_transaction_count})",
                    (
                        "PendingValidation="
                        f"{total_pending_validation_count} "
                        f"(Bank={bank_pending_validation_count}, Card={card_pending_validation_count})"
                    ),
                    f"NeedsReview={metrics['needs_review_count']}",
                    f"Suggestions={metrics['pending_suggestion_count']}",
                ]
            )
        )

        self.bank_batches_tree.delete(*self.bank_batches_tree.get_children())
        for batch in self._bank_batches:
            self.bank_batches_tree.insert(
                "",
                "end",
                iid=batch.batch_date or f"invalid:{len(self.bank_batches_tree.get_children())}",
                values=(
                    batch.batch_date,
                    "yes" if batch.is_valid else "no",
                    "" if batch.csv_path is None else batch.csv_path.as_posix(),
                    "" if batch.pdf_path is None else batch.pdf_path.as_posix(),
                    ", ".join(batch.issues),
                ),
            )

        self.card_statements_tree.delete(*self.card_statements_tree.get_children())
        for statement in self._card_statements:
            self.card_statements_tree.insert(
                "",
                "end",
                iid=statement.statement_key,
                values=(
                    statement.statement_key,
                    statement.issuer_name,
                    "yes" if statement.is_valid else "no",
                    "" if statement.csv_path is None else statement.csv_path.as_posix(),
                    "" if statement.pdf_path is None else statement.pdf_path.as_posix(),
                    ", ".join(statement.issues),
                ),
            )
        self.populate_delete_preview()

    def filtered_transactions(self):
        text = self.search_var.get().strip().lower()
        merchant_text = self.merchant_filter_var.get().strip().lower()
        description_text = self.description_filter_var.get().strip().lower()
        filtered = []
        for row in self._transactions:
            validation_status = row.validation_status or "pending"
            if self.origin_var.get() != "All" and row.source_system != self.origin_var.get():
                continue
            if self.validation_var.get() != "All" and validation_status != self.validation_var.get():
                continue
            if self.category_var.get() != "All" and row.category != self.category_var.get():
                continue
            if self.subcategory_var.get() != "All" and row.subcategory != self.subcategory_var.get():
                continue
            if self.only_pending_var.get() and validation_status == "validated":
                continue
            if self.only_suspicious_var.get() and not row.suspicious:
                continue
            if row.source_system == "bank":
                if self.bank_batch_scope_var.get() != "All" and row.batch_reference != self.bank_batch_scope_var.get():
                    continue
                if self.bank_account_scope_var.get() != "All" and row.account_scope != self.bank_account_scope_var.get():
                    continue
                if not self._matches_bank_slice(row):
                    continue
            if merchant_text and merchant_text not in row.canonical_merchant.lower():
                continue
            if description_text and description_text not in row.raw_description.lower():
                continue
            if text and text not in " ".join(
                [
                    row.raw_description.lower(),
                    row.canonical_merchant.lower(),
                    row.batch_reference.lower(),
                    row.category.lower(),
                    row.subcategory.lower(),
                    row.rule_name.lower(),
                ]
            ):
                continue
            filtered.append(row)
        return tuple(filtered)

    def _known_category_names(self) -> tuple[str, ...]:
        labels = set(self.service.category_names())
        for row in self._transactions:
            category = str(row.category or "").strip()
            if category:
                labels.add(category)
        return tuple(sorted(labels))

    def _known_subcategory_names(self) -> tuple[str, ...]:
        labels = set(self.service.subcategory_names())
        for row in self._transactions:
            subcategory = str(row.subcategory or "").strip()
            if subcategory:
                labels.add(subcategory)
        return tuple(sorted(labels))

    def _matches_bank_slice(self, row) -> bool:
        selected = self.bank_slice_var.get()
        if selected == "All":
            return True
        if selected == "Uncategorized only":
            return row.category_source == "uncategorized" or (not row.category and not row.subcategory)
        if selected == "Needs review only":
            return row.needs_review
        if selected == "Low confidence only (<0.80)":
            return row.confidence < Decimal("0.80")
        if selected == "Recurring candidate only":
            return bool((row.group_override or row.group_label).strip())
        if selected == "Duplicate overlap flagged only":
            return row.duplicate_import_flag
        return True

    def populate_transactions(self) -> None:
        self._close_transaction_editor()
        rows_by_origin = {"bank": [], "card": []}
        filtered_rows = self.filtered_transactions()
        for row in filtered_rows:
            rows_by_origin.setdefault(row.source_system, []).append(row)

        total_visible = 0
        for origin, tree in self.transaction_trees.items():
            tree.delete(*tree.get_children())
            origin_rows = rows_by_origin.get(origin, [])
            sorted_rows = self._sorted_transaction_rows(origin_rows, origin)
            total_visible += len(sorted_rows)
            for row in sorted_rows:
                validation = row.validation_status or "pending"
                tags = []
                if row.suspicious:
                    tags.append("suspicious")
                if validation == "pending":
                    tags.append("pending")
                if validation == "validated":
                    tags.append("validated")
                tree.insert(
                    "",
                    "end",
                    iid=row.record_key,
                    values=self._transaction_tree_values(row, origin, validation),
                    tags=tuple(tags),
                )
        self.status_var.set(
            " | ".join(
                [
                    f"Bank transactions: {len(self.bank_transactions_tree.get_children())}",
                    f"Card transactions: {len(self.card_transactions_tree.get_children())}",
                    f"Visible total: {total_visible}",
                ]
            )
        )
        self._update_transactions_summary(filtered_rows, rows_by_origin)

    def _update_transactions_summary(self, filtered_rows, rows_by_origin: dict[str, list[object]]) -> None:
        bank_pending = sum(
            1
            for row in rows_by_origin.get("bank", [])
            if (row.validation_status or "pending") != "validated"
        )
        card_pending = sum(
            1
            for row in rows_by_origin.get("card", [])
            if (row.validation_status or "pending") != "validated"
        )
        active_origin = self._transaction_origin_for_tree(self.active_transaction_tree())
        active_rows = rows_by_origin.get(active_origin, [])
        active_pending = sum(
            1
            for row in active_rows
            if (row.validation_status or "pending") != "validated"
        )
        active_label = "Bank" if active_origin == "bank" else "Card"
        self.transactions_summary_var.set(
            " | ".join(
                [
                    f"Bank pending: {bank_pending}",
                    f"Card pending: {card_pending}",
                    f"Total pending: {bank_pending + card_pending}",
                    f"Filtered rows total: {len(filtered_rows)}",
                    f"Active grid: {active_label}",
                    f"Visible rows in active grid: {len(active_rows)}",
                    f"Visible pending in active grid: {active_pending}",
                ]
            )
        )

    def populate_suggestions(self) -> None:
        self.suggestions_tree.delete(*self.suggestions_tree.get_children())
        visible = self.filtered_suggestions()
        for row in visible:
            self.suggestions_tree.insert(
                "",
                "end",
                iid=f"{row.source_system}:{row.suggestion_id}",
                values=(
                    row.source_system,
                    row.review_status,
                    row.batch_reference,
                    row.raw_description,
                    f"{row.current_category} / {row.current_subcategory}".strip(" /"),
                    f"{row.suggested_category} / {row.suggested_subcategory}".strip(" /"),
                    f"{row.confidence_score:.2f}",
                    row.source_provider,
                ),
                tags=("pending",) if row.review_status == "pending" else (),
            )
        self._set_text(self.suggestion_detail_text, "")
        self.status_var.set(f"Suggestions visible: {len(visible)}")

    def filtered_suggestions(self):
        text = self.suggestion_search_var.get().strip().lower()
        filtered = []
        for row in self._suggestions:
            review_status = row.review_status or "pending"
            is_reviewed = review_status != "pending"
            if self.suggestion_status_var.get() != "All" and review_status != self.suggestion_status_var.get():
                continue
            if self.suggestion_source_var.get() != "All" and row.source_system != self.suggestion_source_var.get():
                continue
            if self.suggestion_provider_var.get() != "All" and row.source_provider != self.suggestion_provider_var.get():
                continue
            if self.suggestion_review_state_var.get() == "Pending only" and is_reviewed:
                continue
            if self.suggestion_review_state_var.get() == "Reviewed only" and not is_reviewed:
                continue
            if text and text not in " ".join(
                [
                    row.suggested_merchant.lower(),
                    row.raw_description.lower(),
                    row.evidence_summary.lower(),
                ]
            ):
                continue
            filtered.append(row)
        return tuple(filtered)

    def populate_import_history(self) -> None:
        self.import_history_tree.delete(*self.import_history_tree.get_children())
        for row in self._history_rows:
            self.import_history_tree.insert(
                "",
                "end",
                values=(
                    row["batch_date"],
                    row["account_display"],
                    row["period_start"],
                    row["period_end"],
                    row["processing_status"],
                    row["row_count"],
                    row["inserted_transaction_count"],
                    row["duplicate_transaction_count"],
                    row["overlap_status"],
                ),
            )

    def populate_duplicates(self) -> None:
        self.duplicates_tree.delete(*self.duplicates_tree.get_children())
        for row in self._duplicates:
            self.duplicates_tree.insert(
                "",
                "end",
                iid=row.record_key,
                values=(row.source_system, row.severity, row.batch_reference, row.description, row.detail),
                tags=("suspicious",),
            )
        self._set_text(self.duplicate_detail_text, "")

    def populate_rules_and_mappings(self) -> None:
        source = self.mapping_source_var.get()
        rules = self.service.list_rules(source)
        mappings = self.service.list_mappings(source)
        source_transactions = tuple(row for row in self._transactions if row.source_system == source)
        search = self.mapping_search_var.get().strip().lower()
        self._populate_rules_maintenance_summary(source, rules, mappings, source_transactions)
        self._populate_merchant_maintenance(rules, mappings, source_transactions, search=search)
        if self.rules_tree is None or self.mappings_tree is None:
            return
        self.rules_tree.delete(*self.rules_tree.get_children())
        for rule in rules:
            if self.mapping_filter_var.get() == "Enabled" and not rule.is_active:
                continue
            if self.mapping_filter_var.get() == "Disabled" and rule.is_active:
                continue
            text = " ".join(
                [
                    str(rule.rule_id or ""),
                    rule.name.lower(),
                    rule.source.lower(),
                    rule.category.lower(),
                    rule.subcategory.lower(),
                    rule.pattern.lower(),
                    self._rule_summary_text(rule).lower(),
                ]
            )
            if search and search not in text:
                continue
            self.rules_tree.insert(
                "",
                "end",
                iid=str(rule.rule_id),
                values=(
                    rule.rule_id,
                    rule.name,
                    "yes" if rule.is_active else "no",
                    rule.source,
                    self._rule_summary_text(rule),
                    self._rule_target_text(rule),
                    rule.priority,
                ),
            )

        self.mappings_tree.delete(*self.mappings_tree.get_children())
        for mapping in mappings:
            if self.mapping_filter_var.get() == "Enabled" and not mapping.enabled:
                continue
            if self.mapping_filter_var.get() == "Disabled" and mapping.enabled:
                continue
            text = " ".join(
                [
                    mapping.canonical_merchant.lower(),
                    mapping.alias_source.lower(),
                    mapping.default_category.lower(),
                    mapping.default_subcategory.lower(),
                    mapping.mapping_source.lower(),
                ]
            )
            if search and search not in text:
                continue
            self.mappings_tree.insert(
                "",
                "end",
                iid=mapping.canonical_merchant,
                values=(
                    mapping.canonical_merchant,
                    mapping.alias_source,
                    mapping.default_category,
                    mapping.default_subcategory,
                    mapping.mapping_source,
                    "yes" if mapping.enabled else "no",
                    mapping.last_used or "",
                    mapping.last_updated or "",
                ),
            )

    def _populate_rules_maintenance_summary(self, source: str, rules, mappings, source_transactions) -> None:
        active_rules = sum(1 for rule in rules if rule.is_active)
        disabled_rules = sum(1 for rule in rules if not rule.is_active)
        active_mappings = sum(1 for mapping in mappings if mapping.enabled)
        disabled_mappings = sum(1 for mapping in mappings if not mapping.enabled)
        operations_narrow_rules = sum(1 for rule in rules if self._looks_like_operations_narrow_rule(rule))
        merchant_summaries = self._build_merchant_maintenance_rows(rules, mappings, source_transactions)
        merchants_needing_attention = sum(1 for summary in merchant_summaries if summary["attention_label"] != "Healthy")
        manual_only_merchants = sum(1 for summary in merchant_summaries if summary["coverage"] == "manual only")
        stale_mappings = sum(1 for mapping in mappings if mapping.enabled and not (mapping.last_used or "").strip())
        self.rules_maintenance_summary_var.set(
            "Lead with operator decisions, not stored objects. "
            f"{source.title()} currently has {merchants_needing_attention} merchant maintenance queue item(s), "
            f"{manual_only_merchants} manual-only merchant(s), "
            f"{operations_narrow_rules} operations-created narrow rule(s), "
            f"{stale_mappings} enabled mapping(s) with no last-used signal, "
            f"{active_rules} active rule(s) / {disabled_rules} disabled rule(s), and "
            f"{active_mappings} active mapping(s) / {disabled_mappings} disabled mapping(s)."
        )

    def _populate_merchant_maintenance(self, rules, mappings, source_transactions, *, search: str) -> None:
        self.merchant_maintenance_tree.delete(*self.merchant_maintenance_tree.get_children())
        for summary in self._build_merchant_maintenance_rows(rules, mappings, source_transactions):
            text = " ".join(
                (
                    summary["merchant"],
                    summary["reason"],
                    summary["latest_batch"],
                )
            ).lower()
            if search and search not in text:
                continue
            self.merchant_maintenance_tree.insert(
                "",
                "end",
                iid=summary["merchant"],
                values=(
                    summary["merchant"],
                    summary["pending_rows"],
                    summary["suspicious_rows"],
                    summary["latest_batch"],
                ),
            )

    def _build_merchant_maintenance_rows(self, rules, mappings, source_transactions):
        mapping_lookup = {mapping.canonical_merchant: mapping for mapping in mappings}
        summaries: dict[str, dict[str, object]] = {}
        for row in source_transactions:
            merchant = (str(row.canonical_merchant or "").strip() or str(row.raw_description or "").strip() or "(unknown merchant)")
            summary = summaries.setdefault(
                merchant,
                {
                    "merchant": merchant,
                    "latest_batch": "",
                    "uncategorized_rows": 0,
                    "needs_review_rows": 0,
                    "suspicious_rows": 0,
                    "pending_rows": 0,
                    "manual_override_rows": 0,
                },
            )
            latest_batch = str(row.batch_reference or "").strip()
            if latest_batch and latest_batch > str(summary["latest_batch"]):
                summary["latest_batch"] = latest_batch
            if row.category_source == "uncategorized":
                summary["uncategorized_rows"] = int(summary["uncategorized_rows"]) + 1
            if row.needs_review:
                summary["needs_review_rows"] = int(summary["needs_review_rows"]) + 1
            if row.suspicious:
                summary["suspicious_rows"] = int(summary["suspicious_rows"]) + 1
            if (row.validation_status or "pending") == "pending":
                summary["pending_rows"] = int(summary["pending_rows"]) + 1
            if row.category_source == "manual_override":
                summary["manual_override_rows"] = int(summary["manual_override_rows"]) + 1

        merchant_rows: list[dict[str, object]] = []
        for merchant, summary in summaries.items():
            mapping = mapping_lookup.get(merchant)
            has_active_rule = any(self._rule_targets_merchant(rule, merchant) and rule.is_active for rule in rules)
            has_disabled_rule = any(self._rule_targets_merchant(rule, merchant) and not rule.is_active for rule in rules)
            if mapping is not None and mapping.enabled:
                coverage = "mapping active"
            elif has_active_rule:
                coverage = "rule active"
            elif (mapping is not None and not mapping.enabled) or has_disabled_rule:
                coverage = "disabled setup"
            elif int(summary["manual_override_rows"]) > 0:
                coverage = "manual only"
            else:
                coverage = "no local setup"

            reasons: list[str] = []
            if int(summary["uncategorized_rows"]) > 0:
                reasons.append(f"{summary['uncategorized_rows']} uncategorized")
            if int(summary["needs_review_rows"]) > 0:
                reasons.append(f"{summary['needs_review_rows']} needs review")
            if int(summary["suspicious_rows"]) > 0:
                reasons.append(f"{summary['suspicious_rows']} suspicious")
            if coverage == "manual only":
                reasons.append("relies on manual corrections")
            elif coverage == "disabled setup":
                reasons.append("local setup is disabled")
            elif coverage == "no local setup":
                reasons.append("no reusable local setup")

            attention_score = (
                int(summary["uncategorized_rows"]) * 5
                + int(summary["needs_review_rows"]) * 4
                + int(summary["suspicious_rows"]) * 3
                + int(summary["pending_rows"])
                + (2 if coverage in {"manual only", "disabled setup", "no local setup"} else 0)
            )
            attention_label = "Healthy"
            if attention_score >= 8:
                attention_label = "High"
            elif attention_score >= 3:
                attention_label = "Medium"

            merchant_rows.append(
                {
                    "merchant": merchant,
                    "coverage": coverage,
                    "attention_label": attention_label,
                    "reason": ", ".join(reasons) if reasons else "stable local coverage",
                    "pending_rows": summary["pending_rows"],
                    "suspicious_rows": summary["suspicious_rows"],
                    "latest_batch": summary["latest_batch"] or "-",
                    "attention_score": attention_score,
                }
            )

        return tuple(
            sorted(
                merchant_rows,
                key=lambda item: (
                    -int(item["pending_rows"]),
                    -int(item["suspicious_rows"]),
                    str(item["merchant"]).lower(),
                ),
            )
        )

    @staticmethod
    def _rule_targets_merchant(rule, merchant: str) -> bool:
        merchant_normalized = merchant.strip().lower()
        if not merchant_normalized:
            return False
        for condition in getattr(rule, "conditions", ()) or ():
            field_name = str(condition.field_name or "").strip().lower()
            operator = str(condition.operator or "").strip().lower()
            value = str(condition.value or "").strip().lower()
            if field_name == "canonical_merchant" and operator == "equals" and value == merchant_normalized:
                return True
        match_type = str(getattr(rule, "match_type", "") or "").strip().lower()
        pattern = str(getattr(rule, "pattern", "") or "").strip().lower()
        if match_type in {"exact", "equals"} and pattern == merchant_normalized:
            return True
        return False

    @staticmethod
    def _looks_like_operations_narrow_rule(rule) -> bool:
        source = str(getattr(rule, "source", "") or "").strip().lower()
        if source != "operations_ui":
            return False
        conditions = getattr(rule, "conditions", ()) or ()
        if len(conditions) < 2:
            return False
        return any(
            str(condition.field_name or "").strip().lower() == "raw_description"
            and str(condition.operator or "").strip().lower() == "equals"
            for condition in conditions
        )

    def _rule_summary_text(self, rule) -> str:
        if rule.conditions:
            first = self._format_rule_condition(rule.conditions[0])
            extra = len(rule.conditions) - 1
            return f"{first} (+{extra} more)" if extra > 0 else first
        if rule.payment_type:
            return f"payment_type equals '{rule.payment_type}'"
        if rule.match_type and rule.pattern:
            return f"{rule.match_type} '{rule.pattern}'"
        return "-"

    @staticmethod
    def _rule_target_text(rule) -> str:
        target = (rule.category or "").strip() or "-"
        if (rule.subcategory or "").strip():
            return f"{target} / {rule.subcategory.strip()}"
        return target

    @staticmethod
    def _format_rule_condition(condition: RuleCondition) -> str:
        field_name = str(condition.field_name or "").strip()
        operator = str(condition.operator or "").strip()
        if operator == "between":
            return f"{field_name} between {condition.value_min} and {condition.value_max}"
        if operator == "greater_or_equal":
            return f"{field_name} >= {condition.value_min}"
        if operator == "less_or_equal":
            return f"{field_name} <= {condition.value_max}"
        value = str(condition.value or "").strip()
        return f"{field_name} {operator} '{value}'"

    def populate_recurrence_and_monthly(self) -> None:
        self.groups_tree.delete(*self.groups_tree.get_children())
        for row in self._groups:
            self.groups_tree.insert(
                "",
                "end",
                values=(
                    row["recurrence_group_id"],
                    row["account_id"],
                    row["merchant"],
                    row["description"],
                    f"{row['category']} / {row['subcategory']}".strip(" /"),
                    row["frequency"],
                    row["occurrence_count"],
                    row["confidence_score"],
                ),
            )

        self.monthly_tree.delete(*self.monthly_tree.get_children())
        for row in self._monthly_rows:
            self.monthly_tree.insert(
                "",
                "end",
                values=(
                    row["month_key"],
                    row["account_display"],
                    row["total_income"],
                    row["total_real_spending"],
                    row["total_transfer_out"],
                    row["total_credit_card_payments"],
                    row["total_investments"],
                    row["total_fees"],
                    row["total_taxes"],
                    row["total_refunds"],
                    row["net_cash_flow"],
                ),
            )

    def _populate_bank_outputs(self) -> None:
        batch_date = self.bank_batch_var.get().strip()
        self._bank_reconciliation_snapshot = self.service.load_bank_reconciliation_snapshot(batch_date or None)
        self._set_text(self.bank_audit_text, self.service.read_bank_output("audit_summary.txt", batch_date=batch_date or None))
        self._set_text(self.bank_comparison_text, self.service.read_bank_output("document_comparison.json", batch_date=batch_date or None))
        self._set_text(self.bank_reconciliation_text, self.service.read_bank_output("reconciliation_report.json", batch_date=batch_date or None))
        self._populate_bank_reconciliation_review()

    def _populate_card_outputs(self) -> None:
        statement_key = self.card_statement_var.get().strip()
        self._set_text(self.card_report_text, self.service.read_card_output("card_statement_report.json", statement_key=statement_key or None))
        self._set_text(self.card_audit_text, self.service.read_card_output("card_audit_summary.txt", statement_key=statement_key or None))
        self._set_text(self.card_comparison_text, self.service.read_card_output("card_document_comparison.json", statement_key=statement_key or None))

    def _populate_bank_reconciliation_review(self) -> None:
        self.bank_reconciliation_tree.delete(*self.bank_reconciliation_tree.get_children())
        self.bank_reconciliation_anomalies_tree.delete(*self.bank_reconciliation_anomalies_tree.get_children())
        snapshot = self._bank_reconciliation_snapshot
        if snapshot is None:
            self.bank_reconciliation_summary_var.set("No bank reconciliation outputs are available for the selected batch.")
            return

        anomaly_row_numbers = {
            str(row.source_row_number)
            for row in snapshot.anomalies
            if str(row.source_row_number).strip()
        }
        summary = snapshot.summary_metrics
        comparison = snapshot.comparison
        self.bank_reconciliation_summary_var.set(
            " | ".join(
                [
                    f"Batch={snapshot.batch_date}",
                    f"Rows={summary.get('transaction_count', len(snapshot.transactions))}",
                    f"Anomalies={summary.get('anomaly_count', len(snapshot.anomalies))}",
                    f"Failures={summary.get('reconciliation_failures', 0)}",
                    f"ClosingMatch={comparison.get('closing_balance_match', 'n/a')}",
                    f"OpeningMatch={comparison.get('opening_balance_match', 'n/a')}",
                    f"IBANMatch={comparison.get('iban_match', 'n/a')}",
                ]
            )
        )

        for row in snapshot.transactions:
            tags: list[str] = []
            if row.row_type == "opening_balance":
                tags.append("opening_balance")
            if row.reconciliation_status == "mismatch":
                tags.append("mismatch")
            if row.source_row_number in anomaly_row_numbers:
                tags.append("anomaly")
            self.bank_reconciliation_tree.insert(
                "",
                "end",
                values=(
                    row.source_row_number,
                    row.booking_date,
                    row.value_date,
                    row.raw_description,
                    row.counterparty_guess,
                    row.debit,
                    row.credit,
                    row.signed_amount,
                    row.running_balance,
                    row.row_type,
                    row.reconciliation_status,
                    row.reconciliation_difference,
                ),
                tags=tuple(tags),
            )

        for row in snapshot.anomalies:
            self.bank_reconciliation_anomalies_tree.insert(
                "",
                "end",
                values=(
                    row.category,
                    row.severity,
                    row.source_row_number,
                    row.transaction_number,
                    row.message,
                ),
            )

    def selected_transaction_keys(self) -> tuple[str, ...]:
        tree = self.active_transaction_tree()
        return tuple(str(item) for item in tree.selection())

    def selected_transaction_rows(self):
        return tuple(
            row
            for record_key in self.selected_transaction_keys()
            for row in (self.service.find_transaction(record_key),)
            if row is not None
        )

    def visible_transaction_rows(self, origin: str | None = None):
        selected_origin = origin or self._transaction_origin_for_tree(self.active_transaction_tree())
        return tuple(row for row in self.filtered_transactions() if row.source_system == selected_origin)

    def selected_suggestion_keys(self) -> tuple[str, ...]:
        return tuple(str(item) for item in self.suggestions_tree.selection())

    def _on_transaction_selection(self, _event=None) -> None:
        self._close_transaction_editor()
        selection = self.selected_transaction_keys()
        if not selection:
            return
        row = self.service.find_transaction(selection[0])
        if row is None:
            return
        self.category_edit_var.set(row.category)
        self.subcategory_edit_var.set(row.subcategory)
        self.alias_source_var.set(row.raw_description)
        self.alias_merchant_var.set(row.canonical_merchant)
        self.alias_payment_type_var.set(row.payment_type)
        self.group_edit_var.set(row.group_override or row.group_label)
        self.note_var.set(row.validation_note)

    def _on_merchant_maintenance_selection(self, _event=None) -> None:
        selection = self.merchant_maintenance_tree.selection()
        if not selection:
            return
        merchant = str(selection[0])
        self._seed_grouping_builder(
            merchant=merchant,
            scope_label=self.mapping_source_var.get().strip().title() or "Bank",
        )
        self.status_var.set(f"Seeded grouping builder from merchant maintenance: {merchant}")

    def seed_grouping_builder_from_selected_transaction(self) -> None:
        rows = self.selected_transaction_rows()
        if not rows:
            messagebox.showinfo("Operations Review", "Select a transaction first.")
            return
        row = rows[0]
        merchant = (str(row.canonical_merchant or "").strip() or str(row.raw_description or "").strip())
        self._seed_grouping_builder(
            merchant=merchant,
            description=row.raw_description,
            amount=f"{abs(row.amount):.2f}",
            category=row.category,
            subcategory=row.subcategory,
            scope_label=row.source_system.title(),
        )
        if not self.grouping_group_label_var.get().strip():
            self.grouping_group_label_var.set(merchant)
        self.status_var.set(f"Seeded grouping builder from transaction {row.record_key}")

    def _seed_grouping_builder(
        self,
        *,
        merchant: str,
        description: str = "",
        amount: str = "",
        category: str = "",
        subcategory: str = "",
        scope_label: str | None = None,
    ) -> None:
        if scope_label in self.GROUPING_SCOPE_OPTIONS:
            self.grouping_scope_var.set(scope_label)
        self.grouping_merchant_var.set(merchant)
        if description:
            self.grouping_description_var.set(description)
        if amount:
            self.grouping_amount_value_var.set(amount)
        if category:
            self.grouping_category_var.set(category)
        if subcategory:
            self.grouping_subcategory_var.set(subcategory)
        self._update_grouping_builder_state()

    def _update_grouping_builder_state(self) -> None:
        template_key = self._grouping_template_key()
        description_enabled = template_key in {"merchant_description", "merchant_description_amount"}
        amount_enabled = template_key in {"merchant_amount", "merchant_description_amount"}
        self.grouping_description_entry.configure(state="normal" if description_enabled else "disabled")
        self.grouping_amount_operator_combo.configure(state="readonly" if amount_enabled else "disabled")
        self.grouping_amount_value_entry.configure(state="normal" if amount_enabled else "disabled")
        if not description_enabled:
            self.grouping_description_var.set("")
        if not amount_enabled:
            self.grouping_amount_value_var.set("")

    def preview_grouping_rule(self):
        try:
            preview = self.service.preview_grouping_rule(
                source_scope=self._grouping_scope_key(),
                template_key=self._grouping_template_key(),
                canonical_merchant=self.grouping_merchant_var.get().strip(),
                description_contains=self.grouping_description_var.get().strip(),
                amount_operator=self.grouping_amount_operator_var.get().strip(),
                amount_value=self.grouping_amount_value_var.get().strip(),
            )
        except ValueError as exc:
            messagebox.showinfo("Operations Review", str(exc))
            return None
        self._populate_grouping_preview(preview)
        self.status_var.set(
            f"Grouping preview: total={preview.total_matches} | bank={preview.bank_matches} | card={preview.card_matches}"
        )
        return preview

    def save_grouping_rule(self) -> None:
        preview = self.preview_grouping_rule()
        if preview is None:
            return
        try:
            group_label = self.grouping_group_label_var.get().strip()
            if not group_label:
                raise ValueError("Group label is required.")
            category = self.grouping_category_var.get().strip()
            if not category:
                raise ValueError("Category is required.")
            subcategory = self.grouping_subcategory_var.get().strip()
            if not subcategory:
                raise ValueError("Subcategory is required.")
            confirm_message = "\n".join(
                (
                    f"Save grouping rule for label: {group_label}",
                    f"Category / Subcategory: {category} / {subcategory}",
                    "",
                    self._format_grouping_preview(preview),
                )
            )
            if not messagebox.askokcancel("Confirm Grouping Rule Save", confirm_message):
                self.status_var.set("Grouping rule save cancelled")
                return
            rule_id = self.service.save_grouping_rule(
                source_scope=self._grouping_scope_key(),
                group_label=group_label,
                category=category,
                subcategory=subcategory,
                template_key=self._grouping_template_key(),
                canonical_merchant=self.grouping_merchant_var.get().strip(),
                description_contains=self.grouping_description_var.get().strip(),
                amount_operator=self.grouping_amount_operator_var.get().strip(),
                amount_value=self.grouping_amount_value_var.get().strip(),
            )
        except ValueError as exc:
            messagebox.showinfo("Operations Review", str(exc))
            return
        self._refresh_merchant_maintenance_after_grouping_save(self.grouping_merchant_var.get().strip())
        self.status_var.set(f"Saved grouping rule {rule_id} for {group_label}")

    def _refresh_merchant_maintenance_after_grouping_save(self, merchant: str) -> None:
        self.refresh_all()
        merchant_key = str(merchant or "").strip()
        if not merchant_key or not self.merchant_maintenance_tree.exists(merchant_key):
            return
        self.merchant_maintenance_tree.selection_set(merchant_key)
        self.merchant_maintenance_tree.focus(merchant_key)
        self.merchant_maintenance_tree.see(merchant_key)

    def _on_transaction_tab_changed(self) -> None:
        self._close_transaction_editor()
        self._update_transactions_summary(
            self.filtered_transactions(),
            {
                "bank": list(self.visible_transaction_rows("bank")),
                "card": list(self.visible_transaction_rows("card")),
            },
        )
        self._on_transaction_selection()

    def _on_suggestion_selection(self, _event=None) -> None:
        selection = self.selected_suggestion_keys()
        if not selection:
            self._set_text(self.suggestion_detail_text, "")
            return
        key = selection[0]
        row = next(
            (item for item in self._suggestions if f"{item.source_system}:{item.suggestion_id}" == key),
            None,
        )
        if row is None:
            self._set_text(self.suggestion_detail_text, "")
            return
        lines = [
            f"Source: {row.source_system}",
            f"Suggestion ID: {row.suggestion_id}",
            f"Batch: {row.batch_reference}",
            f"Provider: {row.source_provider}",
            f"Status: {row.review_status}",
            f"Confidence: {row.confidence_score:.2f}",
            f"Current confidence: {row.current_confidence:.2f}",
            f"Payment type: {row.payment_type or '-'}",
            f"Current category: {row.current_category} / {row.current_subcategory}".strip(" /"),
            f"Current source: {row.current_category_source or '-'}",
            f"Suggested merchant: {row.suggested_merchant or '-'}",
            f"Suggested category: {row.suggested_category} / {row.suggested_subcategory}".strip(" /"),
            f"Existing review note: {row.review_note or '-'}",
            "",
            "Description:",
            row.raw_description,
            "",
            "Evidence:",
            row.evidence_summary or "-",
        ]
        self._set_text(self.suggestion_detail_text, "\n".join(lines))

    def _on_duplicate_selection(self, _event=None) -> None:
        row = self._selected_duplicate_row()
        if row is None:
            self._set_text(self.duplicate_detail_text, "")
            return
        lines = [
            f"Diagnostic key: {row.record_key}",
            f"Source: {row.source_system}",
            f"Issue type: {row.issue_type}",
            f"Severity: {row.severity}",
            f"Batch: {row.batch_reference or '-'}",
            f"Description: {row.description}",
            f"Detail: {row.detail}",
            f"Canonical target: {row.canonical_record_key or 'unavailable'}",
        ]
        canonical_row = None
        if row.canonical_record_key:
            canonical_row = self.service.find_transaction(row.canonical_record_key)
        if canonical_row is not None:
            lines.extend(
                [
                    "",
                    "Canonical transaction context:",
                    f"Record key: {canonical_row.record_key}",
                    f"Date: {canonical_row.booking_date or canonical_row.value_date or '-'}",
                    f"Amount: {canonical_row.amount:.2f}",
                    f"Merchant: {canonical_row.canonical_merchant or '-'}",
                    f"Description: {canonical_row.raw_description or '-'}",
                    f"Row type: {canonical_row.row_type or '-'}",
                    f"Batch: {canonical_row.batch_reference or '-'}",
                    f"Account scope: {canonical_row.account_scope or '-'}",
                    f"Seen in batches: {canonical_row.seen_in_batches_count}",
                    f"Duplicate import overlap: {canonical_row.duplicate_import_flag}",
                ]
            )
        self._set_text(self.duplicate_detail_text, "\n".join(lines))

    def _selected_duplicate_row(self):
        selection = self.duplicates_tree.selection()
        if not selection:
            return None
        return next((item for item in self._duplicates if item.record_key == str(selection[0])), None)

    def jump_to_selected_duplicate_target(self) -> None:
        duplicate_row = self._selected_duplicate_row()
        if duplicate_row is None:
            messagebox.showinfo("Operations Review", "Select a duplicate diagnostic first.")
            return
        if not duplicate_row.canonical_record_key:
            messagebox.showinfo("Operations Review", "No canonical transaction target is available for this diagnostic.")
            return
        target_row = self.service.find_transaction(duplicate_row.canonical_record_key)
        if target_row is None:
            messagebox.showinfo("Operations Review", "The canonical transaction is not currently available in the main grids.")
            return
        self.search_var.set("")
        self.merchant_filter_var.set("")
        self.description_filter_var.set("")
        self.origin_var.set("All")
        self.validation_var.set("All")
        self.category_var.set("All")
        self.subcategory_var.set("All")
        self.only_pending_var.set(False)
        self.only_suspicious_var.set(False)
        self.bank_slice_var.set("All")
        self.bank_batch_scope_var.set("All")
        self.bank_account_scope_var.set("All")
        self.populate_transactions()
        tab_index = 0 if target_row.source_system == "bank" else 1
        self.transaction_notebook.select(self.transaction_notebook.tabs()[tab_index])
        tree = self.transaction_trees[target_row.source_system]
        if not tree.exists(target_row.record_key):
            messagebox.showinfo("Operations Review", "The canonical transaction could not be focused in the active grids.")
            return
        tree.selection_set(target_row.record_key)
        tree.focus(target_row.record_key)
        tree.see(target_row.record_key)
        self._on_transaction_selection()
        self.status_var.set(f"Focused canonical transaction {target_row.record_key} from duplicate diagnostics")

    def _on_bank_batch_selected(self, _event=None) -> None:
        selection = self.bank_batches_tree.selection()
        if selection:
            self.bank_batch_var.set(str(selection[0]))
            if self.delete_source_var.get() == "bank":
                self.delete_target_var.set(str(selection[0]))
                self.populate_delete_preview()
            self._populate_bank_outputs()

    def _on_card_statement_selected(self, _event=None) -> None:
        selection = self.card_statements_tree.selection()
        if selection:
            self.card_statement_var.set(str(selection[0]))
            if self.delete_source_var.get() == "card":
                self.delete_target_var.set(str(selection[0]))
                self.populate_delete_preview()
            self._populate_card_outputs()

    def _refresh_delete_target_choices(self) -> None:
        source_system = self.delete_source_var.get().strip() or "bank"
        try:
            values = self.service.list_delete_targets(source_system)
        except Exception:
            values = ()
        self.delete_target_combo.configure(values=tuple(values))
        if values and self.delete_target_var.get() not in values:
            preferred = self.bank_batch_var.get().strip() if source_system == "bank" else self.card_statement_var.get().strip()
            self.delete_target_var.set(preferred if preferred in values else values[0])
        if not values:
            self.delete_target_var.set("")
        self.populate_delete_preview()

    def populate_delete_preview(self) -> None:
        source_system = self.delete_source_var.get().strip() or "bank"
        if source_system == "card":
            self._set_text(
                self.delete_preview_text,
                "Card statement deletion is not yet supported safely in v1.",
            )
            return
        identifier = self.delete_target_var.get().strip()
        if not identifier:
            self._set_text(
                self.delete_preview_text,
                f"No imported {source_system} target is available for deletion.",
            )
            return
        try:
            preview = self.service.preview_batch_delete(source_system, identifier)
        except Exception as exc:
            self._set_text(self.delete_preview_text, str(exc))
            return
        self._set_text(self.delete_preview_text, preview.to_text())

    def delete_selected_import(self) -> None:
        source_system = self.delete_source_var.get().strip() or "bank"
        if source_system == "card":
            messagebox.showinfo("Operations Review", "Card statement deletion is not yet supported safely in v1.")
            return
        identifier = self.delete_target_var.get().strip()
        if not identifier:
            messagebox.showinfo("Operations Review", "Select an imported batch or statement first.")
            return
        try:
            preview = self.service.preview_batch_delete(source_system, identifier)
        except Exception as exc:
            messagebox.showerror("Operations Review", str(exc))
            return
        if not preview.can_delete:
            messagebox.showerror("Operations Review", preview.block_reason or f"Delete blocked for {identifier}")
            return
        confirm_message = (
            f"{preview.to_text()}\n\n"
            "Raw source files stay on disk.\n"
            "Only persisted import data and generated outputs are removed.\n\n"
            f"Proceed with deleting {preview.identifier}?"
        )
        if not messagebox.askokcancel("Confirm Batch Delete", confirm_message):
            self.status_var.set("Batch delete cancelled")
            return
        typed_identifier = simpledialog.askstring(
            "Type Batch ID",
            f"Type {preview.identifier} to confirm permanent deletion.",
            parent=self.root,
        )
        if typed_identifier != preview.identifier:
            self.status_var.set("Batch delete cancelled")
            return
        try:
            result = self.service.delete_batch(source_system, preview.identifier)
        except Exception as exc:
            messagebox.showerror("Operations Review", str(exc))
            return
        self.refresh_all()
        self.status_var.set(
            f"Deleted {result.source_system} {result.identifier} | removed={result.canonical_rows_removed} | rehomed={result.canonical_rows_rehomed}"
        )

    def save_category_for_selection(self) -> None:
        rows = self.selected_transaction_rows()
        result = self._save_category_for_rows(rows)
        if result is None:
            return
        updated, _category, _subcategory = result
        self.refresh_all()
        self.status_var.set(f"Saved category for {updated} transaction(s)")

    def save_category_for_visible_rows(self) -> None:
        origin = self._transaction_origin_for_tree(self.active_transaction_tree())
        rows = self.visible_transaction_rows(origin)
        self.category_edit_var.set(self.bulk_category_var.get())
        self.subcategory_edit_var.set(self.bulk_subcategory_var.get())
        result = self._save_category_for_rows(
            rows,
            confirm_title="Confirm Visible Rows Bulk Apply",
            scope_label="visible rows",
        )
        if result is None:
            return
        updated, _category, _subcategory = result
        self.refresh_all()
        self.status_var.set(f"Saved category for {updated} visible transaction(s)")

    def save_category_and_create_narrow_rule_for_selection(self) -> None:
        row = self._selected_narrow_rule_row(
            prompt="Save category/subcategory + create narrow rule requires exactly one selected transaction.",
        )
        if row is None:
            return
        rows = (row,)
        result = self._save_category_for_rows(
            rows,
            confirm_title="Confirm Category Save + Narrow Rule",
            extra_confirmation_lines=(
                "Also create a narrow local rule from this selected transaction after save.",
            ),
        )
        if result is None:
            return
        _updated, category, subcategory = result
        rule_id = self.service.create_narrow_local_rule(
            row.record_key,
            category=category,
            subcategory=subcategory,
        )
        self.refresh_all()
        self.status_var.set(f"Saved category and created narrow local rule {rule_id}")

    def _save_category_for_rows(
        self,
        rows,
        *,
        confirm_title: str = "Confirm Bulk Category Apply",
        extra_confirmation_lines: tuple[str, ...] = (),
        scope_label: str = "selected rows",
    ) -> tuple[int, str, str] | None:
        if not rows:
            messagebox.showinfo("Operations Review", f"No {scope_label} are available for category apply.")
            return
        category = self.category_edit_var.get().strip()
        if not category:
            messagebox.showinfo("Operations Review", "Category is required.")
            return
        preview_message = self._build_bulk_category_preview(
            rows,
            category=category,
            subcategory=self.subcategory_edit_var.get().strip(),
            scope_label=scope_label,
        )
        if preview_message is None:
            return
        if extra_confirmation_lines:
            preview_message = "\n".join((preview_message, "", *extra_confirmation_lines))
        if not messagebox.askokcancel(confirm_title, preview_message):
            self.status_var.set("Bulk category apply cancelled")
            return
        updated = self.service.save_transaction_category(
            tuple(row.record_key for row in rows),
            category=category,
            subcategory=self.subcategory_edit_var.get().strip(),
        )
        return updated, category, self.subcategory_edit_var.get().strip()

    def _build_bulk_category_preview(self, rows, *, category: str, subcategory: str, scope_label: str) -> str | None:
        source_systems = {row.source_system for row in rows}
        if len(source_systems) != 1:
            messagebox.showinfo("Operations Review", "Bulk category apply requires rows from a single source surface.")
            return None
        source_system = next(iter(source_systems))
        if source_system == "card":
            blocked = sorted({row.row_type or "unknown" for row in rows if row.row_type not in self.CARD_BULK_CATEGORY_ROW_TYPES})
            if blocked:
                blocked_label = ", ".join(blocked)
                messagebox.showinfo(
                    "Operations Review",
                    "Card bulk category apply is limited to economic rows only. "
                    f"Blocked row types: {blocked_label}.",
                )
                return None

        lines = [
            f"Apply category: {category}" + (f" / {subcategory}" if subcategory else ""),
            f"Affected rows: {len(rows)}",
            f"Apply scope: {scope_label}",
            f"Source surface: {source_system}",
            f"Batch scope: {self._summarize_preview_values(row.batch_reference for row in rows)}",
            f"Account scope: {self._summarize_preview_values(row.account_scope for row in rows)}",
        ]
        if source_system == "card":
            lines.extend(
                (
                    f"Issuer scope: {self._summarize_preview_values(row.issuer_name for row in rows)}",
                    f"Cardholder scope: {self._summarize_preview_values(row.cardholder_name for row in rows)}",
                    f"Allowed row types: {self._summarize_preview_values(row.row_type for row in rows)}",
                )
            )
        return "\n".join(lines)

    @staticmethod
    def _summarize_preview_values(values) -> str:
        unique = tuple(sorted({str(value).strip() for value in values if str(value or "").strip()}))
        if not unique:
            return "-"
        if len(unique) == 1:
            return unique[0]
        return f"Multiple ({len(unique)}): {', '.join(unique)}"

    def _grouping_scope_key(self) -> str:
        return str(self.grouping_scope_var.get() or "").strip().lower()

    def _grouping_template_key(self) -> str:
        mapping = {
            "Merchant": "merchant",
            "Merchant + Amount": "merchant_amount",
            "Merchant + Description contains": "merchant_description",
            "Merchant + Description contains + Amount": "merchant_description_amount",
        }
        return mapping.get(self.grouping_template_var.get().strip(), "merchant")

    @staticmethod
    def _format_grouping_preview(preview) -> str:
        lines = [
            f"Preview scope: {preview.source_scope}",
            f"Total matches: {preview.total_matches}",
            f"Bank matches: {preview.bank_matches}",
            f"Card matches: {preview.card_matches}",
            "Amount matching uses absolute transaction amount (abs(signed amount)).",
        ]
        if preview.matched_rows:
            lines.append("")
            lines.append("Matched rows:")
            for row in preview.matched_rows:
                lines.append(
                    f"- {row.source_system} | {row.booking_date or '-'} | {row.merchant or '-'} | "
                    f"{row.amount:.2f} | {row.batch_reference or '-'} | {row.raw_description}"
                )
        else:
            lines.append("")
            lines.append("Matched rows: none")
        return "\n".join(lines)

    def _populate_grouping_preview(self, preview) -> None:
        self.grouping_preview_summary_var.set(
            "\n".join(
                (
                    f"Preview scope: {preview.source_scope}",
                    f"Total matches: {preview.total_matches}",
                    f"Bank matches: {preview.bank_matches}",
                    f"Card matches: {preview.card_matches}",
                    "Preview grid shows all matched rows.",
                    "Amount matching uses absolute transaction amount (abs(signed amount)).",
                )
            )
        )
        self.grouping_preview_tree.delete(*self.grouping_preview_tree.get_children())
        for index, row in enumerate(preview.matched_rows):
            self.grouping_preview_tree.insert(
                "",
                "end",
                iid=f"preview:{index}",
                values=(
                    row.source_system,
                    row.booking_date or "-",
                    row.merchant or "-",
                    f"{row.amount:.2f}",
                    row.batch_reference or "-",
                    row.raw_description,
                    row.category or "",
                    row.subcategory or "",
                ),
            )

    def save_alias_for_selection(self) -> None:
        record_keys = self.selected_transaction_keys()
        if not record_keys:
            messagebox.showinfo("Operations Review", "Select a transaction first.")
            return
        row = self.service.find_transaction(record_keys[0])
        if row is None:
            return
        alias = self.alias_source_var.get().strip()
        merchant = self.alias_merchant_var.get().strip()
        if not alias or not merchant:
            messagebox.showinfo("Operations Review", "Alias source and canonical merchant are required.")
            return
        self.service.save_alias(
            row.source_system,
            alias=alias,
            canonical_merchant=merchant,
            payment_type=self.alias_payment_type_var.get().strip(),
        )
        self.refresh_all()
        self.status_var.set(f"Saved alias for {row.source_system}")

    def save_mapping_for_selection(self) -> None:
        record_keys = self.selected_transaction_keys()
        if not record_keys:
            messagebox.showinfo("Operations Review", "Select a transaction first.")
            return
        row = self.service.find_transaction(record_keys[0])
        if row is None:
            return
        category = self.category_edit_var.get().strip()
        merchant = self.alias_merchant_var.get().strip() or row.canonical_merchant
        if not merchant or not category:
            messagebox.showinfo("Operations Review", "Canonical merchant and category are required.")
            return
        self.service.save_mapping(
            row.source_system,
            canonical_merchant=merchant,
            category=category,
            subcategory=self.subcategory_edit_var.get().strip(),
        )
        self.refresh_all()
        self.status_var.set(f"Saved merchant mapping for {merchant}")

    def create_narrow_rule_for_selection(self) -> None:
        row = self._selected_narrow_rule_row(prompt="Select a transaction first.")
        if row is None:
            return
        category = self.category_edit_var.get().strip()
        if not category:
            messagebox.showinfo("Operations Review", "Category is required.")
            return
        rule_id = self.service.create_narrow_local_rule(
            row.record_key,
            category=category,
            subcategory=self.subcategory_edit_var.get().strip(),
        )
        self.refresh_all()
        self.status_var.set(f"Created narrow local rule {rule_id}")

    def _selected_narrow_rule_row(self, *, prompt: str):
        rows = self.selected_transaction_rows()
        if not rows:
            messagebox.showinfo("Operations Review", prompt)
            return None
        if len(rows) != 1:
            messagebox.showinfo("Operations Review", prompt)
            return None
        row = rows[0]
        if row.source_system == "card" and row.row_type not in self.CARD_BULK_CATEGORY_ROW_TYPES:
            blocked_label = row.row_type or "unknown"
            messagebox.showinfo(
                "Operations Review",
                "Card narrow rule creation is limited to economic rows only. "
                f"Blocked row types: {blocked_label}.",
            )
            return None
        return row

    def save_group_for_selection(self) -> None:
        record_keys = self.selected_transaction_keys()
        if not record_keys:
            messagebox.showinfo("Operations Review", "Select at least one transaction.")
            return
        updated = self.service.save_group_override(record_keys, group_label=self.group_edit_var.get().strip())
        self.refresh_all()
        self.status_var.set(f"Saved group override for {updated} transaction(s)")

    def set_validation_for_selection(self, status: str) -> None:
        record_keys = self.selected_transaction_keys()
        if not record_keys:
            messagebox.showinfo("Operations Review", "Select at least one transaction.")
            return
        updated = self.service.save_validation_state(
            record_keys,
            validation_status=status,
            note=self.note_var.get().strip(),
        )
        self.refresh_all()
        self.status_var.set(f"Updated validation for {updated} transaction(s)")

    def mark_visible_rows_validated(self) -> None:
        origin = self._transaction_origin_for_tree(self.active_transaction_tree())
        pending_rows = tuple(
            row
            for row in self.visible_transaction_rows(origin)
            if (row.validation_status or "pending") != "validated"
        )
        if not pending_rows:
            messagebox.showinfo("Operations Review", "No visible pending transactions are available to validate.")
            return
        preview_lines = [
            "Mark the currently visible pending rows as validated?",
            f"Source surface: {origin}",
            "Apply scope: visible rows",
            f"Affected rows: {len(pending_rows)}",
        ]
        if not messagebox.askokcancel("Confirm Visible Rows Validation", "\n".join(preview_lines)):
            self.status_var.set("Visible row validation cancelled")
            return
        updated = self.service.save_validation_state(
            tuple(row.record_key for row in pending_rows),
            validation_status="validated",
            note="",
        )
        self.refresh_all()
        self.status_var.set(f"Marked {updated} visible transaction(s) validated")

    def apply_suggestion_decision(self, decision: str) -> None:
        keys = self.selected_suggestion_keys()
        if not keys:
            messagebox.showinfo("Operations Review", "Select at least one suggestion.")
            return
        self.service.apply_suggestion_decision(keys, decision=decision, note=self.suggestion_note_var.get().strip())
        self.refresh_all()
        self.status_var.set(f"Applied {decision} to {len(keys)} suggestion(s)")

    def set_selected_mapping_enabled(self, enabled: bool) -> None:
        if self.mappings_tree is None:
            messagebox.showinfo("Operations Review", "Detailed merchant mapping inventory is not available on this surface.")
            return
        selection = self.mappings_tree.selection()
        if not selection:
            messagebox.showinfo("Operations Review", "Select a mapping first.")
            return
        self.service.set_mapping_enabled(self.mapping_source_var.get(), str(selection[0]), enabled)
        self.refresh_all()
        self.status_var.set(f"Updated mapping {selection[0]}")

    def delete_selected_mapping(self) -> None:
        if self.mappings_tree is None:
            messagebox.showinfo("Operations Review", "Detailed merchant mapping inventory is not available on this surface.")
            return
        selection = self.mappings_tree.selection()
        if not selection:
            messagebox.showinfo("Operations Review", "Select a mapping first.")
            return
        self.service.delete_mapping(self.mapping_source_var.get(), str(selection[0]))
        self.refresh_all()
        self.status_var.set(f"Deleted mapping {selection[0]}")

    def set_selected_rule_enabled(self, enabled: bool) -> None:
        if self.rules_tree is None:
            messagebox.showinfo("Operations Review", "Detailed rule inventory is not available on this surface.")
            return
        selection = self.rules_tree.selection()
        if not selection:
            messagebox.showinfo("Operations Review", "Select a rule first.")
            return
        rule_id = int(selection[0])
        self.service.set_rule_enabled(self.mapping_source_var.get(), rule_id, enabled)
        self.refresh_all()
        self.status_var.set(f"{'Enabled' if enabled else 'Disabled'} rule {rule_id}")

    def delete_selected_rule(self) -> None:
        if self.rules_tree is None:
            messagebox.showinfo("Operations Review", "Detailed rule inventory is not available on this surface.")
            return
        selection = self.rules_tree.selection()
        if not selection:
            messagebox.showinfo("Operations Review", "Select a rule first.")
            return
        rule_id = int(selection[0])
        if not messagebox.askokcancel("Operations Review", f"Delete rule {rule_id}?"):
            self.status_var.set("Rule delete cancelled")
            return
        self.service.delete_rule(self.mapping_source_var.get(), rule_id)
        self.refresh_all()
        self.status_var.set(f"Deleted rule {rule_id}")

    def clone_selected_rule(self) -> None:
        if self.rules_tree is None:
            messagebox.showinfo("Operations Review", "Detailed rule inventory is not available on this surface.")
            return
        selection = self.rules_tree.selection()
        if not selection:
            messagebox.showinfo("Operations Review", "Select a rule first.")
            return
        rule_id = int(selection[0])
        cloned_rule_id = self.service.clone_rule(self.mapping_source_var.get(), rule_id)
        self.refresh_all()
        if self.rules_tree.exists(str(cloned_rule_id)):
            self.rules_tree.selection_set(str(cloned_rule_id))
            self.rules_tree.focus(str(cloned_rule_id))
            self.rules_tree.see(str(cloned_rule_id))
        self.status_var.set(f"Cloned rule {rule_id} to {cloned_rule_id}")

    def run_selected_bank_batch(self) -> None:
        batch_date = self.bank_batch_var.get().strip() or None
        try:
            result = self.service.run_bank_reconciliation(batch_date)
        except Exception as exc:
            messagebox.showerror("Operations Review", str(exc))
            return
        self.refresh_all()
        self.status_var.set(f"Processed bank batch {result.batch.batch_date}")

    def ingest_cards(self) -> None:
        try:
            results = self.service.ingest_card_statements()
        except Exception as exc:
            messagebox.showerror("Operations Review", str(exc))
            return
        self.refresh_all()
        self.status_var.set(f"Ingested {len(results)} card statement(s)")

    def categorize_cards(self) -> None:
        try:
            results = self.service.categorize_card_statements()
        except Exception as exc:
            messagebox.showerror("Operations Review", str(exc))
            return
        self.refresh_all()
        self.status_var.set(f"Categorized {len(results)} card statement(s)")

    def export_validation_workbook(self) -> None:
        try:
            path = self.service.export_validation_workbook(self.bank_batch_var.get().strip() or None)
        except Exception as exc:
            messagebox.showerror("Operations Review", str(exc))
            return
        self.status_var.set(f"Validation workbook exported to {path}")

    def reset_transaction_filters(self) -> None:
        self.search_var.set("")
        self.merchant_filter_var.set("")
        self.description_filter_var.set("")
        self.origin_var.set("All")
        self.validation_var.set("All")
        self.category_var.set("All")
        self.subcategory_var.set("All")
        self.only_pending_var.set(False)
        self.only_suspicious_var.set(False)
        self.bank_slice_var.set("All")
        self.bank_batch_scope_var.set("All")
        self.bank_account_scope_var.set("All")
        self.populate_transactions()

    def reset_suggestion_filters(self) -> None:
        self.suggestion_status_var.set("All")
        self.suggestion_source_var.set("All")
        self.suggestion_provider_var.set("All")
        self.suggestion_review_state_var.set("All")
        self.suggestion_search_var.set("")
        self.populate_suggestions()

    def _build_tree(
        self,
        parent: ttk.Frame,
        columns: tuple[str, ...],
        *,
        sort_callback=None,
    ) -> tuple[ttk.Frame, ttk.Treeview]:
        container = ttk.Frame(parent)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(0, weight=1)
        tree = ttk.Treeview(container, columns=columns, show="headings", selectmode="extended")
        vertical = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
        horizontal = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        container.grid_propagate(True)
        for column in columns:
            heading_command = (
                (lambda selected_column=column: sort_callback(selected_column))
                if sort_callback is not None
                else (lambda selected_column=column, selected_tree=tree: self.sort_tree(selected_tree, selected_column))
            )
            tree.heading(column, text=column.replace("_", " ").title(), command=heading_command)
            width = 130
            if column in {
                "description",
                "detail",
                "merchant",
                "canonical_merchant",
                "alias_source",
                "current",
                "suggested",
                "csv_path",
                "pdf_path",
                "issues",
                "summary",
                "target",
            }:
                width = 260
            if column in {"category", "subcategory"}:
                width = 160
            tree.column(column, width=width, stretch=True)
        self._register_copyable_tree(tree)
        return container, tree

    def _register_copyable_tree(self, tree: ttk.Treeview) -> None:
        tree.bind("<ButtonRelease-1>", self._on_tree_click_select_cell, add="+")
        tree.bind("<Button-3>", self._show_tree_context_menu, add="+")
        tree.bind("<Control-c>", self.copy_selected_tree_cell, add="+")
        tree.bind("<Control-C>", self.copy_selected_tree_cell, add="+")
        tree.bind("<Control-Shift-C>", self.copy_selected_tree_row, add="+")

    def _on_tree_click_select_cell(self, event: tk.Event) -> None:
        tree = event.widget
        if not isinstance(tree, ttk.Treeview):
            return
        item_id = tree.identify_row(event.y)
        column_id = tree.identify_column(event.x)
        if not item_id or column_id == "#0":
            return
        tree.focus_set()
        self._set_tree_cell_selection(tree, item_id, column_id)

    def _show_tree_context_menu(self, event: tk.Event) -> str | None:
        tree = event.widget
        if not isinstance(tree, ttk.Treeview):
            return None
        item_id = tree.identify_row(event.y)
        column_id = tree.identify_column(event.x)
        if item_id and column_id != "#0":
            tree.focus_set()
            tree.selection_set(item_id)
            tree.focus(item_id)
            self._set_tree_cell_selection(tree, item_id, column_id)
            self._tree_context_target = (tree, item_id, column_id)
            self._tree_context_menu.tk_popup(event.x_root, event.y_root)
            self._tree_context_menu.grab_release()
            return "break"
        return None

    def _set_tree_cell_selection(self, tree: ttk.Treeview, item_id: str, column_id: str) -> None:
        self._active_tree_widget = tree
        self._tree_cell_selection[id(tree)] = (item_id, column_id)
        column_name = self._tree_column_name(tree, column_id)
        value = tree.set(item_id, column_name)
        self.status_var.set(f"Selected cell: {column_name} = {value or '-'}")

    @staticmethod
    def _tree_column_name(tree: ttk.Treeview, column_id: str) -> str:
        columns = tuple(str(column) for column in tree["columns"])
        column_index = int(column_id[1:]) - 1
        return columns[column_index]

    def _tree_selection_target(self, event: tk.Event | None = None) -> tuple[ttk.Treeview, str, str] | None:
        if event is not None and isinstance(event.widget, ttk.Treeview):
            tree = event.widget
            selected = self._tree_cell_selection.get(id(tree))
            if selected is not None:
                return tree, selected[0], selected[1]
        if self._tree_context_target is not None:
            return self._tree_context_target
        if self._active_tree_widget is not None:
            selected = self._tree_cell_selection.get(id(self._active_tree_widget))
            if selected is not None:
                return self._active_tree_widget, selected[0], selected[1]
        widget = self.root.focus_get()
        if isinstance(widget, ttk.Treeview):
            selected = self._tree_cell_selection.get(id(widget))
            if selected is not None:
                return widget, selected[0], selected[1]
        return None

    def copy_selected_tree_cell(self, event: tk.Event | None = None) -> str | None:
        target = self._tree_selection_target(event)
        if target is None:
            return None
        tree, item_id, column_id = target
        column_name = self._tree_column_name(tree, column_id)
        value = tree.set(item_id, column_name)
        self._copy_to_clipboard(value)
        self.status_var.set(f"Copied cell {column_name}")
        return "break" if event is not None else None

    def copy_selected_tree_row(self, event: tk.Event | None = None) -> str | None:
        target = self._tree_selection_target(event)
        if target is None:
            return None
        tree, item_id, _column_id = target
        values = tree.item(item_id, "values")
        row_text = "\t".join(str(value) for value in values)
        self._copy_to_clipboard(row_text)
        self.status_var.set(f"Copied row {item_id}")
        return "break" if event is not None else None

    def _copy_to_clipboard(self, value: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(value or "")
        self.root.update_idletasks()

    @staticmethod
    def _build_text_widget(parent: ttk.Frame, *, height: int = 12) -> tk.Text:
        widget = tk.Text(parent, wrap="word", height=height)
        widget.configure(state="disabled")
        return widget

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    def _add_text_tab(self, notebook: ttk.Notebook, title: str) -> tk.Text:
        frame = ttk.Frame(notebook)
        notebook.add(frame, text=title)
        text = self._build_text_widget(frame, height=20)
        text.pack(fill="both", expand=True)
        return text

    def active_transaction_tree(self) -> ttk.Treeview:
        selected_tab = self.transaction_notebook.select()
        active = self.transaction_notebook.nametowidget(selected_tab)
        if active is self.transaction_notebook.nametowidget(self.transaction_notebook.tabs()[0]):
            return self.bank_transactions_tree
        return self.card_transactions_tree

    def _transaction_columns_for_origin(self, origin: str) -> tuple[str, ...]:
        if origin == "bank":
            return self.BANK_TRANSACTION_COLUMNS
        return self.CARD_TRANSACTION_COLUMNS

    def _transaction_columns_for_tree(self, tree: ttk.Treeview) -> tuple[str, ...]:
        return self._transaction_columns_for_origin(self._transaction_origin_for_tree(tree))

    def _transaction_origin_for_tree(self, tree: ttk.Treeview) -> str:
        return "bank" if tree is self.bank_transactions_tree else "card"

    def _transaction_column_index(self, column_name: str) -> int:
        return self.BANK_TRANSACTION_COLUMNS.index(column_name)

    def _transaction_tree_values(self, row, origin: str, validation: str) -> tuple[str, ...]:
        if origin == "bank":
            return (
                row.booking_date or row.value_date,
                row.canonical_merchant or "-",
                row.raw_description,
                f"{row.amount:.2f}",
                "" if row.running_balance is None else f"{row.running_balance:.2f}",
                row.row_type,
                row.category,
                row.subcategory,
                row.category_source,
                f"{row.confidence:.2f}",
                validation,
                row.group_override or row.group_label,
                row.batch_reference,
            )
        return (
            row.booking_date or row.value_date,
            row.canonical_merchant or "-",
            row.raw_description,
            f"{row.amount:.2f}",
            row.row_type,
            row.category,
            row.subcategory,
            row.category_source,
            f"{row.confidence:.2f}",
            validation,
            row.group_override or row.group_label,
            row.issuer_name,
            row.cardholder_name,
            row.batch_reference,
        )

    def sort_transaction_tree(self, origin: str, column: str) -> None:
        current = self._transaction_sort_states.get((origin, column), False)
        self._transaction_sort_states = {
            key: value for key, value in self._transaction_sort_states.items() if key[0] != origin
        }
        self._transaction_sort_states[(origin, column)] = not current
        self.populate_transactions()

    def _sorted_transaction_rows(self, rows, origin: str):
        active = next(((column, descending) for (tree_origin, column), descending in self._transaction_sort_states.items() if tree_origin == origin), None)
        if active is None:
            return tuple(rows)
        column, descending = active
        return tuple(sorted(rows, key=lambda item: self._transaction_sort_value(item, column), reverse=descending))

    @staticmethod
    def _transaction_sort_value(row, column: str):
        if column == "date":
            return row.booking_date or row.value_date or ""
        if column == "batch":
            return row.batch_reference or ""
        if column == "issuer":
            return row.issuer_name or ""
        if column == "cardholder":
            return row.cardholder_name or ""
        if column == "merchant":
            return row.canonical_merchant or ""
        if column == "description":
            return row.raw_description or ""
        if column == "amount":
            return row.amount
        if column == "current_balance":
            return row.running_balance if row.running_balance is not None else ""
        if column == "row_type":
            return row.row_type or ""
        if column == "category":
            return row.category or ""
        if column == "subcategory":
            return row.subcategory or ""
        if column == "source":
            return row.category_source or ""
        if column == "confidence":
            return row.confidence
        if column == "validation":
            return row.validation_status or "pending"
        if column == "group":
            return row.group_override or row.group_label or ""
        return ""

    def sort_tree(self, tree: ttk.Treeview, column: str) -> None:
        current = self._tree_sort_states.get((id(tree), column), False)
        self._tree_sort_states = {key: value for key, value in self._tree_sort_states.items() if key[0] != id(tree)}
        descending = not current
        self._tree_sort_states[(id(tree), column)] = descending
        items = [(self._treeview_value_for_sort(tree, item, column), item) for item in tree.get_children("")]
        items.sort(key=lambda pair: pair[0], reverse=descending)
        for index, (_, item) in enumerate(items):
            tree.move(item, "", index)

    def _treeview_value_for_sort(self, tree: ttk.Treeview, item: str, column: str):
        raw_value = tree.set(item, column)
        return self._coerce_sort_value(raw_value)

    @staticmethod
    def _coerce_sort_value(value: str):
        text = str(value or "").strip()
        if not text:
            return (0, "")
        normalized = text.replace(",", "")
        if normalized.lower() in {"yes", "enabled", "validated"}:
            return (1, 1)
        if normalized.lower() in {"no", "disabled", "pending", "rejected"}:
            return (1, 0)
        try:
            return (2, float(normalized))
        except ValueError:
            pass
        return (3, text.lower())

    def _on_transaction_cell_double_click(self, event: tk.Event) -> None:
        tree = event.widget
        if not isinstance(tree, ttk.Treeview):
            return
        region = tree.identify("region", event.x, event.y)
        column_id = tree.identify_column(event.x)
        item_id = tree.identify_row(event.y)
        if region != "cell" or not item_id:
            return
        columns = self._transaction_columns_for_tree(tree)
        column_index = int(column_id[1:]) - 1
        if column_index < 0 or column_index >= len(columns):
            return
        column_name = columns[column_index]
        if column_name not in {"category", "subcategory"}:
            return
        tree.selection_set(item_id)
        tree.focus(item_id)
        self._on_transaction_selection()
        self._begin_transaction_cell_edit(tree, item_id, column_id)

    def _begin_transaction_cell_edit(self, tree: ttk.Treeview, item_id: str, column_id: str) -> None:
        self._close_transaction_editor()
        x, y, width, height = tree.bbox(item_id, column_id)
        if width <= 0 or height <= 0:
            return
        columns = self._transaction_columns_for_tree(tree)
        column_name = columns[int(column_id[1:]) - 1]
        current_value = tree.set(item_id, column_name)
        self._transaction_editor_var = tk.StringVar(value=current_value)
        values = self._known_category_names() if column_name == "category" else self._known_subcategory_names()
        editor = ttk.Combobox(tree, textvariable=self._transaction_editor_var, values=values)
        editor.place(x=x, y=y, width=width, height=height)
        editor.focus_set()
        editor.selection_range(0, "end")
        editor.bind(
            "<Return>",
            lambda _event: self._commit_transaction_cell_edit(tree, item_id, column_name),
        )
        editor.bind(
            "<FocusOut>",
            lambda _event: self._commit_transaction_cell_edit(tree, item_id, column_name),
        )
        editor.bind("<Escape>", lambda _event: self._close_transaction_editor())
        self._transaction_editor = editor

    def _commit_transaction_cell_edit(self, tree: ttk.Treeview, item_id: str, column_name: str) -> None:
        if self._transaction_editor_var is None:
            return
        row = self.service.find_transaction(item_id)
        if row is None:
            self._close_transaction_editor()
            return
        new_value = self._transaction_editor_var.get().strip()
        category = row.category
        subcategory = row.subcategory
        if column_name == "category":
            category = new_value
        elif column_name == "subcategory":
            subcategory = new_value
        else:
            self._close_transaction_editor()
            return
        self._close_transaction_editor()
        self.category_edit_var.set(category)
        self.subcategory_edit_var.set(subcategory)
        result = self._save_category_for_rows(
            (row,),
            confirm_title="Confirm Direct Grid Edit",
            extra_confirmation_lines=("Save this direct grid edit using the standard category override path.",),
        )
        if result is None:
            return
        self.refresh_all()
        tree = self.transaction_trees[self._transaction_origin_for_tree(tree)]
        if tree.exists(item_id):
            tree.selection_set(item_id)
            tree.focus(item_id)
            tree.see(item_id)
        self.status_var.set(f"Saved category update for {item_id}")

    def _close_transaction_editor(self) -> None:
        if self._transaction_editor is not None:
            self._transaction_editor.destroy()
            self._transaction_editor = None
        self._transaction_editor_var = None


def launch_operations_review_app(project_root: Path) -> None:
    root = tk.Tk()
    OperationalReviewApp(root, project_root)
    root.mainloop()
