from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from finance_mvp.ui.operations_data import OperationalDataService


class OperationalReviewApp:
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

    def __init__(self, root: tk.Tk, project_root: Path) -> None:
        self.root = root
        self.project_root = Path(project_root)
        self.service = OperationalDataService(self.project_root)
        self.root.title("FinanceAgent Operations Review")
        self.root.geometry("1780x1020")

        self.status_var = tk.StringVar(value="Ready")
        self.summary_var = tk.StringVar(value="")

        self.search_var = tk.StringVar()
        self.origin_var = tk.StringVar(value="All")
        self.validation_var = tk.StringVar(value="All")
        self.category_var = tk.StringVar(value="All")
        self.only_pending_var = tk.BooleanVar(value=False)
        self.only_suspicious_var = tk.BooleanVar(value=False)

        self.category_edit_var = tk.StringVar()
        self.subcategory_edit_var = tk.StringVar()
        self.alias_source_var = tk.StringVar()
        self.alias_merchant_var = tk.StringVar()
        self.alias_payment_type_var = tk.StringVar()
        self.group_edit_var = tk.StringVar()
        self.note_var = tk.StringVar()

        self.bank_batch_var = tk.StringVar()
        self.card_statement_var = tk.StringVar()
        self.suggestion_note_var = tk.StringVar()

        self.mapping_source_var = tk.StringVar(value="bank")
        self.mapping_filter_var = tk.StringVar(value="All")
        self.mapping_search_var = tk.StringVar()

        self._transactions = ()
        self._suggestions = ()
        self._duplicates = ()
        self._groups = ()
        self._history_rows = ()
        self._monthly_rows = ()
        self._bank_batches = ()
        self._card_statements = ()
        self._transaction_sort_states: dict[tuple[str, str], bool] = {}
        self._tree_sort_states: dict[tuple[int, str], bool] = {}
        self._transaction_editor: tk.Widget | None = None
        self._transaction_editor_var: tk.StringVar | None = None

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

    def _build_overview_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Overview")
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(1, weight=1)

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

    def _build_transactions_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Transactions")
        frame.columnconfigure(0, weight=3)
        frame.columnconfigure(1, weight=2)
        frame.rowconfigure(1, weight=1)

        filters = ttk.LabelFrame(frame, text="Filters", padding=8)
        filters.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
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
        ttk.Label(filters, text="Category").grid(row=0, column=6, sticky="w")
        self.transaction_category_combo = ttk.Combobox(
            filters,
            textvariable=self.category_var,
            state="readonly",
            width=26,
        )
        self.transaction_category_combo.grid(row=0, column=7, sticky="w", padx=(6, 12))
        ttk.Checkbutton(filters, text="Pending only", variable=self.only_pending_var).grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Checkbutton(filters, text="Suspicious only", variable=self.only_suspicious_var).grid(row=1, column=1, sticky="w", pady=(8, 0))
        ttk.Button(filters, text="Apply Filters", command=self.populate_transactions).grid(row=1, column=2, sticky="w", pady=(8, 0))
        ttk.Button(filters, text="Reset", command=self.reset_transaction_filters).grid(row=1, column=3, sticky="w", padx=(8, 0), pady=(8, 0))

        grid_host = ttk.Frame(frame)
        grid_host.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        grid_host.columnconfigure(0, weight=1)
        grid_host.rowconfigure(0, weight=1)
        self.transaction_notebook = ttk.Notebook(grid_host)
        self.transaction_notebook.grid(row=0, column=0, sticky="nsew")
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

        right = ttk.Frame(frame)
        right.grid(row=1, column=1, sticky="nsew", padx=(6, 0))
        detail_box = ttk.LabelFrame(right, text="Selected Transaction", padding=8)
        detail_box.pack(fill="both", expand=True)
        self.transaction_detail_text = self._build_text_widget(detail_box, height=16)
        self.transaction_detail_text.pack(fill="both", expand=True)

        actions = ttk.LabelFrame(right, text="Manual Actions", padding=8)
        actions.pack(fill="x", pady=(8, 0))
        ttk.Label(actions, text="Category").grid(row=0, column=0, sticky="w")
        ttk.Entry(actions, textvariable=self.category_edit_var, width=20).grid(row=0, column=1, sticky="w", padx=(6, 12))
        ttk.Label(actions, text="Subcategory").grid(row=0, column=2, sticky="w")
        ttk.Entry(actions, textvariable=self.subcategory_edit_var, width=18).grid(row=0, column=3, sticky="w", padx=(6, 12))
        ttk.Button(actions, text="Save Category", command=self.save_category_for_selection).grid(row=0, column=4, sticky="w")

        ttk.Label(actions, text="Alias source").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(actions, textvariable=self.alias_source_var, width=30).grid(row=1, column=1, sticky="w", padx=(6, 12), pady=(8, 0))
        ttk.Label(actions, text="Canonical merchant").grid(row=1, column=2, sticky="w", pady=(8, 0))
        ttk.Entry(actions, textvariable=self.alias_merchant_var, width=24).grid(row=1, column=3, sticky="w", padx=(6, 12), pady=(8, 0))
        ttk.Button(actions, text="Save Alias", command=self.save_alias_for_selection).grid(row=1, column=4, sticky="w", pady=(8, 0))

        ttk.Label(actions, text="Payment type").grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(actions, textvariable=self.alias_payment_type_var, width=20).grid(row=2, column=1, sticky="w", padx=(6, 12), pady=(8, 0))
        ttk.Label(actions, text="Group").grid(row=2, column=2, sticky="w", pady=(8, 0))
        ttk.Entry(actions, textvariable=self.group_edit_var, width=24).grid(row=2, column=3, sticky="w", padx=(6, 12), pady=(8, 0))
        ttk.Button(actions, text="Save Group", command=self.save_group_for_selection).grid(row=2, column=4, sticky="w", pady=(8, 0))

        ttk.Label(actions, text="Note").grid(row=3, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(actions, textvariable=self.note_var, width=42).grid(row=3, column=1, columnspan=2, sticky="we", padx=(6, 12), pady=(8, 0))
        ttk.Button(actions, text="Mark Validated", command=lambda: self.set_validation_for_selection("validated")).grid(row=3, column=3, sticky="w", pady=(8, 0))
        ttk.Button(actions, text="Mark Pending", command=lambda: self.set_validation_for_selection("pending")).grid(row=3, column=4, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Button(actions, text="Mark Rejected", command=lambda: self.set_validation_for_selection("rejected")).grid(row=3, column=5, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Button(actions, text="Save Mapping For Merchant", command=self.save_mapping_for_selection).grid(
            row=4,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(8, 0),
        )

    def _build_suggestions_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Suggestions")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)

        top = ttk.Frame(frame)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(top, text="Review note").pack(side="left")
        ttk.Entry(top, textvariable=self.suggestion_note_var, width=50).pack(side="left", padx=(8, 12))
        ttk.Button(top, text="Validate", command=lambda: self.apply_suggestion_decision("validated")).pack(side="left")
        ttk.Button(top, text="Reject", command=lambda: self.apply_suggestion_decision("rejected")).pack(side="left", padx=(8, 0))
        ttk.Button(top, text="Defer", command=lambda: self.apply_suggestion_decision("deferred")).pack(side="left", padx=(8, 0))

        suggestions_container, self.suggestions_tree = self._build_tree(
            frame,
            ("origin", "status", "batch", "description", "current", "suggested", "confidence", "provider"),
        )
        suggestions_container.grid(row=1, column=0, sticky="nsew")
        self.suggestions_tree.tag_configure("pending", background="#fff8d9")

    def _build_audit_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Audit")
        sub = ttk.Notebook(frame)
        sub.pack(fill="both", expand=True)

        bank_frame = ttk.Frame(sub, padding=8)
        sub.add(bank_frame, text="Bank Outputs")
        self.bank_outputs_notebook = ttk.Notebook(bank_frame)
        self.bank_outputs_notebook.pack(fill="both", expand=True)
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
        duplicates_container, self.duplicates_tree = self._build_tree(
            diagnostics,
            ("origin", "severity", "batch", "description", "detail"),
        )
        duplicates_container.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self.duplicates_tree.tag_configure("suspicious", background="#fff0f0")

    def _build_rules_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook, padding=8)
        notebook.add(frame, text="Rules && Mappings")
        frame.columnconfigure(0, weight=2)
        frame.columnconfigure(1, weight=2)
        frame.columnconfigure(2, weight=1)
        frame.rowconfigure(1, weight=1)

        controls = ttk.Frame(frame)
        controls.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 8))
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

        rules_container, self.rules_tree = self._build_tree(
            frame,
            ("rule_id", "name", "priority", "category", "subcategory", "match_type", "pattern", "source", "enabled"),
        )
        rules_container.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        mappings_container, self.mappings_tree = self._build_tree(
            frame,
            ("merchant", "category", "subcategory", "source", "enabled", "last_used", "last_updated"),
        )
        mappings_container.grid(row=1, column=1, sticky="nsew", padx=(6, 6))

        side = ttk.LabelFrame(frame, text="Mapping Actions", padding=8)
        side.grid(row=1, column=2, sticky="nsew", padx=(6, 0))
        ttk.Label(
            side,
            text=(
                "Rule authoring remains available in the legacy desktop UI.\n"
                "This operations screen exposes live rule visibility and\n"
                "focused mapping maintenance."
            ),
            wraplength=240,
            justify="left",
        ).pack(anchor="w")
        ttk.Button(side, text="Enable Selected Mapping", command=lambda: self.set_selected_mapping_enabled(True)).pack(fill="x", pady=(12, 4))
        ttk.Button(side, text="Disable Selected Mapping", command=lambda: self.set_selected_mapping_enabled(False)).pack(fill="x", pady=4)
        ttk.Button(side, text="Delete Selected Mapping", command=self.delete_selected_mapping).pack(fill="x", pady=4)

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
        categories = ["All"] + list(self.service.category_choices())
        self.transaction_category_combo.configure(values=tuple(categories))
        if self.category_var.get() not in categories:
            self.category_var.set("All")

        bank_values = [batch.batch_date for batch in self._bank_batches if batch.batch_date]
        card_values = list(self.service.list_card_output_keys()) or [
            item.statement_key for item in self._card_statements if item.statement_key
        ]
        self.bank_batch_combo.configure(values=tuple(bank_values))
        self.card_statement_combo.configure(values=tuple(card_values))
        if bank_values and self.bank_batch_var.get() not in bank_values:
            self.bank_batch_var.set(bank_values[-1])
        if card_values and self.card_statement_var.get() not in card_values:
            self.card_statement_var.set(card_values[-1])

    def populate_overview(self) -> None:
        metrics = self.service.load_summary_metrics()
        lines = [
            f"Project root: {self.project_root}",
            f"Bank batches discovered: {len(self._bank_batches)}",
            f"Card statements discovered: {len(self._card_statements)}",
            f"Combined transactions loaded: {metrics['transaction_count']}",
            f"Pending validation: {metrics['pending_validation_count']}",
            f"Needs review: {metrics['needs_review_count']}",
            f"Pending suggestion rows: {metrics['pending_suggestion_count']}",
            f"Duplicate diagnostics: {metrics['duplicate_count']}",
            f"Monthly ledger rows: {metrics['monthly_row_count']}",
        ]
        self._set_text(self.overview_text, "\n".join(lines))
        self.summary_var.set(
            " | ".join(
                [
                    f"Transactions={metrics['transaction_count']}",
                    f"PendingValidation={metrics['pending_validation_count']}",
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

    def filtered_transactions(self):
        text = self.search_var.get().strip().lower()
        filtered = []
        for row in self._transactions:
            category_label = row.category if not row.subcategory else f"{row.category} / {row.subcategory}"
            validation_status = row.validation_status or "pending"
            if self.origin_var.get() != "All" and row.source_system != self.origin_var.get():
                continue
            if self.validation_var.get() != "All" and validation_status != self.validation_var.get():
                continue
            if self.category_var.get() != "All" and category_label != self.category_var.get():
                continue
            if self.only_pending_var.get() and validation_status == "validated":
                continue
            if self.only_suspicious_var.get() and not row.suspicious:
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

    def populate_transactions(self) -> None:
        self._close_transaction_editor()
        rows_by_origin = {"bank": [], "card": []}
        for row in self.filtered_transactions():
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

    def populate_suggestions(self) -> None:
        self.suggestions_tree.delete(*self.suggestions_tree.get_children())
        for row in self._suggestions:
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
                values=(row.source_system, row.severity, row.batch_reference, row.description, row.detail),
                tags=("suspicious",),
            )

    def populate_rules_and_mappings(self) -> None:
        source = self.mapping_source_var.get()
        rules = self.service.list_rules(source)
        mappings = self.service.list_mappings(source)
        search = self.mapping_search_var.get().strip().lower()
        self.rules_tree.delete(*self.rules_tree.get_children())
        for rule in rules:
            text = " ".join(
                [
                    str(rule.rule_id or ""),
                    rule.name.lower(),
                    rule.category.lower(),
                    rule.subcategory.lower(),
                    rule.pattern.lower(),
                ]
            )
            if search and search not in text:
                continue
            self.rules_tree.insert(
                "",
                "end",
                values=(
                    rule.rule_id,
                    rule.name,
                    rule.priority,
                    rule.category,
                    rule.subcategory,
                    rule.match_type,
                    rule.pattern,
                    rule.source,
                    "yes" if rule.is_active else "no",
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
                    mapping.default_category.lower(),
                    mapping.default_subcategory.lower(),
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
                    mapping.default_category,
                    mapping.default_subcategory,
                    mapping.mapping_source,
                    "yes" if mapping.enabled else "no",
                    mapping.last_used or "",
                    mapping.last_updated or "",
                ),
            )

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
        self._set_text(self.bank_audit_text, self.service.read_bank_output("audit_summary.txt", batch_date=batch_date or None))
        self._set_text(self.bank_comparison_text, self.service.read_bank_output("document_comparison.json", batch_date=batch_date or None))
        self._set_text(self.bank_reconciliation_text, self.service.read_bank_output("reconciliation_report.json", batch_date=batch_date or None))

    def _populate_card_outputs(self) -> None:
        statement_key = self.card_statement_var.get().strip()
        self._set_text(self.card_report_text, self.service.read_card_output("card_statement_report.json", statement_key=statement_key or None))
        self._set_text(self.card_audit_text, self.service.read_card_output("card_audit_summary.txt", statement_key=statement_key or None))
        self._set_text(self.card_comparison_text, self.service.read_card_output("card_document_comparison.json", statement_key=statement_key or None))

    def selected_transaction_keys(self) -> tuple[str, ...]:
        tree = self.active_transaction_tree()
        return tuple(str(item) for item in tree.selection())

    def selected_suggestion_keys(self) -> tuple[str, ...]:
        return tuple(str(item) for item in self.suggestions_tree.selection())

    def _on_transaction_selection(self, _event=None) -> None:
        self._close_transaction_editor()
        selection = self.selected_transaction_keys()
        if not selection:
            self._set_text(self.transaction_detail_text, "")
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
        lines = [
            f"Record key: {row.record_key}",
            f"Source: {row.source_system}",
            f"Batch: {row.batch_reference}",
            f"Seen in batches: {row.seen_in_batches_count}",
            f"Duplicate import overlap: {row.duplicate_import_flag}",
            f"Account scope: {row.account_scope}",
            f"Issuer: {row.issuer_name}",
            f"Cardholder: {row.cardholder_name}",
            f"Booking date: {row.booking_date}",
            f"Value date: {row.value_date}",
            f"Amount: {row.amount:.2f}",
            f"Row type: {row.row_type}",
            f"Category: {row.category} / {row.subcategory}".strip(" /"),
            f"Category source: {row.category_source}",
            f"Knowledge source: {row.knowledge_source}",
            f"Rule: {row.rule_name}",
            f"Source detail: {row.source_detail}",
            f"Needs review: {row.needs_review}",
            f"User override: {row.user_override}",
            f"Validation: {row.validation_status or 'pending'}",
            f"Validation note: {row.validation_note}",
            f"Group label: {row.group_label}",
            f"Group override: {row.group_override}",
            f"Semantic source: {row.semantic_source}",
            f"Review state: {row.review_state}",
            f"Duplicate flag: {row.duplicate_flag}",
            f"CSV path: {row.source_csv_path}",
            f"PDF path: {row.source_pdf_path}",
            "",
            row.raw_description,
        ]
        self._set_text(self.transaction_detail_text, "\n".join(lines))

    def _on_transaction_tab_changed(self) -> None:
        self._close_transaction_editor()
        self._on_transaction_selection()

    def _on_bank_batch_selected(self, _event=None) -> None:
        selection = self.bank_batches_tree.selection()
        if selection:
            self.bank_batch_var.set(str(selection[0]))
            self._populate_bank_outputs()

    def _on_card_statement_selected(self, _event=None) -> None:
        selection = self.card_statements_tree.selection()
        if selection:
            self.card_statement_var.set(str(selection[0]))
            self._populate_card_outputs()

    def save_category_for_selection(self) -> None:
        record_keys = self.selected_transaction_keys()
        if not record_keys:
            messagebox.showinfo("Operations Review", "Select at least one transaction.")
            return
        category = self.category_edit_var.get().strip()
        if not category:
            messagebox.showinfo("Operations Review", "Category is required.")
            return
        updated = self.service.save_transaction_category(
            record_keys,
            category=category,
            subcategory=self.subcategory_edit_var.get().strip(),
        )
        self.refresh_all()
        self.status_var.set(f"Saved category for {updated} transaction(s)")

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

    def apply_suggestion_decision(self, decision: str) -> None:
        keys = self.selected_suggestion_keys()
        if not keys:
            messagebox.showinfo("Operations Review", "Select at least one suggestion.")
            return
        self.service.apply_suggestion_decision(keys, decision=decision, note=self.suggestion_note_var.get().strip())
        self.refresh_all()
        self.status_var.set(f"Applied {decision} to {len(keys)} suggestion(s)")

    def set_selected_mapping_enabled(self, enabled: bool) -> None:
        selection = self.mappings_tree.selection()
        if not selection:
            messagebox.showinfo("Operations Review", "Select a mapping first.")
            return
        self.service.set_mapping_enabled(self.mapping_source_var.get(), str(selection[0]), enabled)
        self.refresh_all()
        self.status_var.set(f"Updated mapping {selection[0]}")

    def delete_selected_mapping(self) -> None:
        selection = self.mappings_tree.selection()
        if not selection:
            messagebox.showinfo("Operations Review", "Select a mapping first.")
            return
        self.service.delete_mapping(self.mapping_source_var.get(), str(selection[0]))
        self.refresh_all()
        self.status_var.set(f"Deleted mapping {selection[0]}")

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
        self.origin_var.set("All")
        self.validation_var.set("All")
        self.category_var.set("All")
        self.only_pending_var.set(False)
        self.only_suspicious_var.set(False)
        self.populate_transactions()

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
            if column in {"description", "detail", "merchant", "current", "suggested", "csv_path", "pdf_path", "issues"}:
                width = 260
            if column in {"category", "subcategory"}:
                width = 160
            tree.column(column, width=width, stretch=True)
        return container, tree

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
        editor = ttk.Entry(tree, textvariable=self._transaction_editor_var)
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
        if not category:
            self.status_var.set("Category is required")
            self._close_transaction_editor()
            return
        self.category_edit_var.set(category)
        self.subcategory_edit_var.set(subcategory)
        self.service.save_transaction_category((item_id,), category=category, subcategory=subcategory)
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
