from __future__ import annotations

import json
import re
import tkinter as tk
from decimal import Decimal
from pathlib import Path
from tkinter import messagebox, ttk

from finance_mvp.categorization.diagnostics import (
    collect_categorization_diagnostics,
    generate_enrichment_debug_report,
)
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.categorization.rule_engine import match_rule
from finance_mvp.categorization.web_enrichment import build_default_web_enricher
from finance_mvp.historical.service import (
    generate_financial_validation_report,
    get_financial_validation_report_path,
    list_import_history,
    list_financial_semantics,
    list_monthly_account_summaries,
    set_financial_role_override,
)
from finance_mvp.historical.semantics import FINANCIAL_ROLES
from finance_mvp.localization import (
    column_label,
    financial_role_label,
    planning_role_label,
    semantic_source_label,
    tr,
    tr_format,
)
from finance_mvp.categorization.services import (
    apply_category_to_similar_transactions,
    create_rule_from_manual_correction,
    delete_merchant_mapping,
    list_category_rules,
    list_merchant_mappings,
    save_category_rule,
    save_merchant_mapping,
    set_merchant_mapping_enabled,
    set_transaction_category_override,
    set_transaction_category_overrides,
    set_transaction_excluded_from_categorization,
    update_merchant_alias,
)
from finance_mvp.domain.models import CategoryRule, MerchantCategoryMapping, RuleCondition
from finance_mvp.services.batch_discovery_service import get_batch_discovery_report_path
from finance_mvp.services.reconciliation_service import get_discovery_snapshot, process_batch


class FinanceApp:
    _CATEGORIZATION_COLUMNS = (
        "date",
        "raw_description",
        "canonical_merchant",
        "payment_type",
        "signed_amount",
        "category",
        "subcategory",
        "confidence",
        "source",
        "source_detail",
        "rule_name",
        "enrichment_status",
        "enrichment_confidence",
        "needs_review",
        "transaction_key",
    )
    _CATEGORIZATION_VALUE_INDEX = {column: index for index, column in enumerate(_CATEGORIZATION_COLUMNS)}
    _CATEGORIZATION_SORTABLE_COLUMNS = {
        "date",
        "raw_description",
        "canonical_merchant",
        "signed_amount",
        "category",
        "subcategory",
        "confidence",
        "source",
        "source_detail",
        "rule_name",
        "enrichment_status",
    }
    _MERCHANT_MAPPING_COLUMNS = (
        "canonical_merchant",
        "default_category",
        "default_subcategory",
        "mapping_source",
        "linked_rule_count",
        "last_used",
        "last_updated",
        "enabled",
    )
    _RULE_FIELD_SPECS = {
        "canonical_merchant": {"label": "Canonical Merchant", "kind": "text"},
        "raw_description": {"label": "Raw Description", "kind": "text"},
        "signed_amount": {"label": "Signed Amount", "kind": "numeric"},
        "payment_type": {"label": "Payment Type", "kind": "text"},
    }
    _RULE_TEXT_OPERATORS = ("equals", "contains", "starts_with", "ends_with", "regex")
    _RULE_NUMERIC_OPERATORS = ("equals", "greater_or_equal", "less_or_equal", "between")

    def __init__(self, root: tk.Tk, bank_root: Path) -> None:
        self.root = root
        self.bank_root = bank_root
        self.root.title(tr("Personal Finance Reconciliation MVP"))
        self.root.geometry("1500x940")

        self.batch_discovery_snapshot = get_discovery_snapshot(bank_root)
        self.batch_discovery_report_path = get_batch_discovery_report_path(bank_root)
        self.batches = self.batch_discovery_snapshot.batches
        self.batch_lookup = {batch.batch_date: batch for batch in self.batches if batch.batch_date}
        self.selected_batch = tk.StringVar(value="")
        self.summary_var = tk.StringVar(value=tr("No batch processed yet."))
        self.current_result = None

        self.categorization_search_var = tk.StringVar()
        self.categorization_category_var = tk.StringVar(value="All")
        self.categorization_merchant_var = tk.StringVar()
        self.categorization_source_var = tk.StringVar(value="All")
        self.categorization_payment_type_var = tk.StringVar(value="All")
        self.filter_uncategorized_var = tk.BooleanVar(value=False)
        self.filter_low_confidence_var = tk.BooleanVar(value=False)
        self.filter_needs_review_var = tk.BooleanVar(value=False)
        self.filter_recurring_var = tk.BooleanVar(value=False)
        self.categorization_summary_var = tk.StringVar(value=tr("Categorization source summary will appear after processing."))
        self.web_enrichment_summary_var = tk.StringVar(
            value=tr("Web enrichment is optional and only runs when triggered manually.")
        )
        self.enrichment_diagnostics_var = tk.StringVar(
            value="Enrichment diagnostics: provider configured unknown | cache rows 0 | failed rows 0"
        )
        self.enrichment_debug_report_var = tk.StringVar(value="Last debug report: not generated")
        self.historical_semantics_rows: tuple[dict[str, object], ...] = ()
        self.manual_financial_role_var = tk.StringVar(value=financial_role_label(FINANCIAL_ROLES[0]))
        self.manual_category_var = tk.StringVar()
        self.manual_subcategory_var = tk.StringVar()
        self.bulk_category_var = tk.StringVar()
        self.bulk_subcategory_var = tk.StringVar()
        self.alias_merchant_var = tk.StringVar()
        self.alias_payment_type_var = tk.StringVar()
        self.exclude_var = tk.BooleanVar(value=False)
        self._inline_editor: ttk.Entry | None = None
        self._inline_editor_item: str | None = None
        self._inline_editor_column: str | None = None
        self._categorization_sort_column = "date"
        self._categorization_sort_descending = False
        self.merchant_mapping_search_var = tk.StringVar()
        self.merchant_mapping_category_var = tk.StringVar()
        self.mapping_merchant_var = tk.StringVar()
        self.mapping_category_var = tk.StringVar()
        self.mapping_subcategory_var = tk.StringVar()
        self.mapping_source_var = tk.StringVar(value="local")
        self.mapping_enabled_var = tk.BooleanVar(value=True)
        self._merchant_mapping_sort_column = "canonical_merchant"
        self._merchant_mapping_sort_descending = False
        self.selected_rule_id: int | None = None
        self.rule_name_var = tk.StringVar()
        self.rule_priority_var = tk.StringVar(value="100")
        self.rule_enabled_var = tk.BooleanVar(value=True)
        self.rule_source_var = tk.StringVar(value="local")
        self.rule_category_var = tk.StringVar()
        self.rule_subcategory_var = tk.StringVar()
        self.rule_confidence_var = tk.StringVar(value="0.80")
        self.rule_preview_var = tk.StringVar(value="If no conditions are defined, the rule preview will appear here.")
        self.rule_test_var = tk.StringVar(value="Test Rule will show draft matches without saving.")
        self.rule_condition_rows: list[dict[str, object]] = []
        self._bind_rule_preview_updates()

        self._build_layout()
        self._reload_batch_discovery(select_latest=True)
        self._refresh_batch_details()
        self._refresh_import_history()
        self._refresh_monthly_summary()
        self._refresh_historical_transactions()
        self._refresh_enrichment_diagnostics_summary()

    def _bind_rule_preview_updates(self) -> None:
        for variable in (
            self.rule_name_var,
            self.rule_category_var,
            self.rule_subcategory_var,
        ):
            variable.trace_add("write", lambda *_: self._update_rule_preview())

    def _build_layout(self) -> None:
        top = ttk.Frame(self.root, padding=12)
        top.pack(fill="x")

        ttk.Label(top, text=tr("Batch")).grid(row=0, column=0, sticky="w")
        values = [batch.batch_date for batch in self.batches if batch.batch_date]
        self.batch_combo = ttk.Combobox(top, values=values, textvariable=self.selected_batch, state="readonly", width=18)
        self.batch_combo.grid(row=0, column=1, sticky="w", padx=(8, 12))
        self.batch_combo.bind("<<ComboboxSelected>>", lambda _: self._refresh_batch_details())

        ttk.Button(top, text=tr("Refresh Batches"), command=self._refresh_batches).grid(row=0, column=2, sticky="w")
        ttk.Button(top, text=tr("Run Reconciliation"), command=self._run_selected_batch).grid(row=0, column=3, sticky="w", padx=(8, 0))
        ttk.Button(top, text=tr("Export Validation Workbook"), command=self._export_validation_workbook).grid(
            row=0,
            column=4,
            sticky="w",
            padx=(8, 0),
        )
        ttk.Label(top, textvariable=self.summary_var).grid(row=0, column=5, sticky="w", padx=(12, 0))

        details = ttk.LabelFrame(self.root, text=tr("Selected Batch"), padding=12)
        details.pack(fill="x", padx=12, pady=(0, 12))
        self.details_text = tk.Text(details, height=4, wrap="word")
        self.details_text.pack(fill="x")
        self.details_text.configure(state="disabled")

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self.transaction_tree = self._build_transaction_tab(notebook)
        self.anomaly_tree = self._build_anomaly_tab(notebook)
        self.summary_text = self._build_text_tab(notebook, tr("Statement Summary"))
        self.comparison_text = self._build_text_tab(notebook, tr("CSV/PDF Comparison"))
        self.batch_diagnostics_text = self._build_text_tab(notebook, tr("Batch Diagnostics"))
        self.import_history_text = self._build_text_tab(notebook, tr("Import History"))
        self.monthly_summary_text = self._build_text_tab(notebook, tr("Monthly Summary"))
        self.historical_transactions_tree = self._build_historical_transactions_tab(notebook)
        self._build_categorization_tab(notebook)
        self._build_merchant_mapping_tab(notebook)
        self._build_rules_tab(notebook)

    def _create_scrollable_tab(self, notebook: ttk.Notebook, title: str, *, padding: int = 8) -> ttk.Frame:
        outer = ttk.Frame(notebook)
        notebook.add(outer, text=title)

        canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0)
        vertical_scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        horizontal_scrollbar = ttk.Scrollbar(outer, orient="horizontal", command=canvas.xview)
        canvas.configure(
            yscrollcommand=vertical_scrollbar.set,
            xscrollcommand=horizontal_scrollbar.set,
        )

        canvas.pack(side="left", fill="both", expand=True)
        vertical_scrollbar.pack(side="right", fill="y")
        horizontal_scrollbar.pack(side="bottom", fill="x")

        content = ttk.Frame(canvas, padding=padding)
        window_id = canvas.create_window((0, 0), window=content, anchor="nw")

        def sync_scroll_region(_event=None) -> None:
            canvas.itemconfigure(
                window_id,
                width=max(canvas.winfo_width(), content.winfo_reqwidth()),
                height=max(canvas.winfo_height(), content.winfo_reqheight()),
            )
            bbox = canvas.bbox("all")
            if bbox is not None:
                canvas.configure(scrollregion=bbox)

        content.bind("<Configure>", sync_scroll_region)
        canvas.bind("<Configure>", sync_scroll_region)
        return content

    @staticmethod
    def _build_treeview_with_scrollbars(parent: ttk.Frame, **tree_kwargs) -> ttk.Treeview:
        container = ttk.Frame(parent)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(0, weight=1)

        tree = ttk.Treeview(container, **tree_kwargs)
        vertical_scrollbar = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
        horizontal_scrollbar = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
        tree.configure(
            yscrollcommand=vertical_scrollbar.set,
            xscrollcommand=horizontal_scrollbar.set,
        )

        tree.grid(row=0, column=0, sticky="nsew")
        vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        return tree

    @staticmethod
    def _build_text_widget(parent: ttk.Frame, *, wrap: str = "none", height: int | None = None) -> tk.Text:
        container = ttk.Frame(parent)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(0, weight=1)

        widget = tk.Text(container, wrap=wrap, height=height)
        vertical_scrollbar = ttk.Scrollbar(container, orient="vertical", command=widget.yview)
        horizontal_scrollbar = ttk.Scrollbar(container, orient="horizontal", command=widget.xview)
        widget.configure(
            yscrollcommand=vertical_scrollbar.set,
            xscrollcommand=horizontal_scrollbar.set,
        )

        widget.grid(row=0, column=0, sticky="nsew")
        vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        widget.configure(state="disabled")
        return widget

    def _build_transaction_tab(self, notebook: ttk.Notebook) -> ttk.Treeview:
        frame = ttk.Frame(notebook)
        notebook.add(frame, text=tr("Transactions"))
        columns = (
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
        tree = self._build_treeview_with_scrollbars(frame, columns=columns, show="headings")
        for column in columns:
            tree.heading(column, text=column_label(column))
            width = 110 if column not in {"raw_description", "counterparty_guess"} else 280
            tree.column(column, width=width, stretch=True)
        tree.tag_configure("anomaly", background="#ffe6e6")
        tree.tag_configure("opening", background="#fff7cc")
        return tree

    def _build_anomaly_tab(self, notebook: ttk.Notebook) -> ttk.Treeview:
        frame = ttk.Frame(notebook)
        notebook.add(frame, text=tr("Anomalies"))
        columns = ("category", "severity", "source_row_number", "transaction_number", "message")
        tree = self._build_treeview_with_scrollbars(frame, columns=columns, show="headings")
        for column in columns:
            tree.heading(column, text=column_label(column))
            width = 120 if column != "message" else 800
            tree.column(column, width=width, stretch=True)
        return tree

    def _build_historical_transactions_tab(self, notebook: ttk.Notebook) -> ttk.Treeview:
        frame = ttk.Frame(notebook)
        notebook.add(frame, text=tr("Historical Transactions"))
        controls = ttk.LabelFrame(frame, text=tr("Override Editor"), padding=8)
        controls.pack(fill="x", padx=8, pady=(8, 4))
        ttk.Label(controls, text=tr("Financial Role")).grid(row=0, column=0, sticky="w")
        role_labels = [financial_role_label(role) for role in FINANCIAL_ROLES]
        self.manual_financial_role_combo = ttk.Combobox(
            controls,
            textvariable=self.manual_financial_role_var,
            state="readonly",
            values=role_labels,
            width=30,
        )
        self.manual_financial_role_combo.grid(row=0, column=1, sticky="w", padx=(8, 12))
        ttk.Button(controls, text=tr("Save Financial Role"), command=self._save_financial_role_override).grid(
            row=0,
            column=2,
            sticky="w",
        )

        columns = (
            "historical_transaction_id",
            "batch_date",
            "source_row_number",
            "booking_date",
            "raw_description",
            "signed_amount",
            "financial_role",
            "planning_role",
            "semantic_source",
            "semantic_reason",
            "updated_at",
        )
        tree = self._build_treeview_with_scrollbars(frame, columns=columns, show="headings")
        for column in columns:
            tree.heading(column, text=column_label(column))
            width = 130
            if column == "raw_description":
                width = 360
            elif column in {"semantic_reason", "semantic_source"}:
                width = 200
            tree.column(column, width=width, stretch=True)
        tree.tag_configure("manual_override", background="#e8f4ff")
        tree.bind("<<TreeviewSelect>>", lambda _event: self._on_historical_transaction_selection())
        return tree

    def _build_text_tab(self, notebook: ttk.Notebook, title: str) -> tk.Text:
        frame = ttk.Frame(notebook)
        notebook.add(frame, text=title)
        return self._build_text_widget(frame, wrap="none")

    def _build_categorization_tab(self, notebook: ttk.Notebook) -> None:
        frame = self._create_scrollable_tab(notebook, tr("Categorization"))

        filters = ttk.LabelFrame(frame, text=tr("Filters"), padding=8)
        filters.pack(fill="x")
        ttk.Checkbutton(filters, text=tr("Uncategorized only"), variable=self.filter_uncategorized_var).grid(
            row=0, column=0, sticky="w"
        )
        ttk.Checkbutton(filters, text=tr("Low confidence"), variable=self.filter_low_confidence_var).grid(
            row=0, column=1, sticky="w", padx=(12, 0)
        )
        ttk.Checkbutton(filters, text=tr("Needs review"), variable=self.filter_needs_review_var).grid(
            row=0, column=2, sticky="w", padx=(12, 0)
        )
        ttk.Checkbutton(filters, text=tr("Recurring candidates"), variable=self.filter_recurring_var).grid(
            row=0, column=3, sticky="w", padx=(12, 0)
        )
        ttk.Label(filters, textvariable=self.categorization_summary_var, justify="left").grid(
            row=1, column=0, columnspan=6, sticky="w", pady=(8, 0)
        )
        ttk.Label(filters, textvariable=self.web_enrichment_summary_var, justify="left").grid(
            row=2, column=0, columnspan=7, sticky="w", pady=(4, 0)
        )
        ttk.Label(filters, textvariable=self.enrichment_diagnostics_var, justify="left").grid(
            row=3, column=0, columnspan=7, sticky="w", pady=(4, 0)
        )
        ttk.Label(filters, textvariable=self.enrichment_debug_report_var, justify="left").grid(
            row=4, column=0, columnspan=7, sticky="w", pady=(4, 0)
        )
        ttk.Label(filters, text=tr("Category")).grid(row=5, column=0, sticky="w", pady=(8, 0))
        self.category_filter_combo = ttk.Combobox(
            filters, textvariable=self.categorization_category_var, state="readonly", width=22
        )
        self.category_filter_combo.grid(row=5, column=1, sticky="w", pady=(8, 0))
        ttk.Label(filters, text=tr("Merchant")).grid(row=5, column=2, sticky="w", pady=(8, 0), padx=(12, 0))
        ttk.Entry(filters, textvariable=self.categorization_merchant_var, width=24).grid(
            row=5, column=3, sticky="w", pady=(8, 0)
        )
        ttk.Label(filters, text=tr("Source")).grid(row=5, column=4, sticky="w", pady=(8, 0), padx=(12, 0))
        self.source_filter_combo = ttk.Combobox(
            filters, textvariable=self.categorization_source_var, state="readonly", width=18
        )
        self.source_filter_combo.grid(row=5, column=5, sticky="w", pady=(8, 0))
        ttk.Label(filters, text=tr("Payment Type")).grid(row=6, column=0, sticky="w", pady=(8, 0))
        self.payment_filter_combo = ttk.Combobox(
            filters, textvariable=self.categorization_payment_type_var, state="readonly", width=18
        )
        self.payment_filter_combo.grid(row=6, column=1, sticky="w", pady=(8, 0))
        ttk.Label(filters, text=tr("Search")).grid(row=6, column=2, sticky="w", pady=(8, 0))
        ttk.Entry(filters, textvariable=self.categorization_search_var, width=60).grid(
            row=6, column=3, columnspan=2, sticky="w", pady=(8, 0)
        )
        ttk.Button(filters, text=tr("Apply Filters"), command=self._populate_categorization).grid(
            row=6, column=5, sticky="w", pady=(8, 0), padx=(12, 0)
        )
        ttk.Button(filters, text=tr("Reset"), command=self._reset_categorization_filters).grid(
            row=6, column=6, sticky="w", pady=(8, 0), padx=(8, 0)
        )

        columns = self._CATEGORIZATION_COLUMNS
        table_frame = ttk.Frame(frame)
        table_frame.pack(fill="both", expand=True, pady=(8, 8))
        self.categorization_tree = self._build_treeview_with_scrollbars(
            table_frame,
            columns=columns,
            show="headings",
            height=15,
            selectmode="extended",
        )
        headings = {
            "date": 100,
            "raw_description": 280,
            "canonical_merchant": 160,
            "payment_type": 120,
            "signed_amount": 100,
            "category": 120,
            "subcategory": 120,
            "confidence": 90,
            "source": 120,
            "source_detail": 240,
            "rule_name": 150,
            "enrichment_status": 120,
            "enrichment_confidence": 120,
            "needs_review": 100,
            "transaction_key": 0,
        }
        for column, width in headings.items():
            self.categorization_tree.heading(
                column,
                text=column_label(column),
                command=(lambda selected_column=column: self._sort_categorization_by(selected_column))
                if column in self._CATEGORIZATION_SORTABLE_COLUMNS
                else "",
            )
            self.categorization_tree.column(
                column,
                width=width,
                stretch=column != "transaction_key",
                anchor="w",
            )
        self.categorization_tree.tag_configure("needs_review", background="#ffe6e6")
        self.categorization_tree.tag_configure("manual", background="#e8f5e9")
        self.categorization_tree.bind("<<TreeviewSelect>>", lambda _: self._on_categorization_selection())
        self.categorization_tree.bind("<Double-1>", self._begin_inline_edit, add="+")

        lower = ttk.Frame(frame)
        lower.pack(fill="both", expand=True)

        bulk_actions = ttk.LabelFrame(lower, text="Bulk Actions", padding=8)
        bulk_actions.pack(side="left", fill="y")
        ttk.Label(bulk_actions, text="Category").grid(row=0, column=0, sticky="w")
        self.bulk_category_combo = ttk.Combobox(bulk_actions, textvariable=self.bulk_category_var, width=20)
        self.bulk_category_combo.grid(row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Label(bulk_actions, text="Subcategory").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(bulk_actions, textvariable=self.bulk_subcategory_var, width=23).grid(
            row=1, column=1, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Button(bulk_actions, text="Apply to selected rows", command=self._apply_bulk_category).grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0)
        )
        ttk.Button(bulk_actions, text="Clear selection", command=self._clear_categorization_selection).grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )

        actions = ttk.LabelFrame(lower, text="Manual Actions", padding=8)
        actions.pack(side="left", fill="y", padx=(8, 0))
        ttk.Label(actions, text="Category").grid(row=0, column=0, sticky="w")
        self.manual_category_combo = ttk.Combobox(actions, textvariable=self.manual_category_var, width=20)
        self.manual_category_combo.grid(row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Label(actions, text="Subcategory").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(actions, textvariable=self.manual_subcategory_var, width=23).grid(
            row=1, column=1, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Label(actions, text="Alias Merchant").grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(actions, textvariable=self.alias_merchant_var, width=23).grid(
            row=2, column=1, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Label(actions, text="Alias Payment").grid(row=3, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(actions, textvariable=self.alias_payment_type_var, width=23).grid(
            row=3, column=1, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Checkbutton(actions, text="Exclude from categorization", variable=self.exclude_var).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )
        ttk.Button(actions, text="Assign Selected", command=self._assign_selected_category).grid(
            row=5, column=0, columnspan=2, sticky="ew", pady=(12, 0)
        )
        ttk.Button(actions, text="Apply To Similar", command=self._apply_to_similar).grid(
            row=6, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )
        ttk.Button(actions, text="Create Rule", command=self._create_rule).grid(
            row=7, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )
        ttk.Button(actions, text="Update Alias", command=self._update_alias).grid(
            row=8, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )
        ttk.Button(actions, text="Apply Exclusion", command=self._toggle_exclusion).grid(
            row=9, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )
        ttk.Button(actions, text="Run Web Enrichment", command=self._run_web_enrichment).grid(
            row=10, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )
        ttk.Button(actions, text="Debug Enrichment", command=self._debug_enrichment).grid(
            row=11, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )

        trace = ttk.LabelFrame(lower, text="Traceability", padding=8)
        trace.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.categorization_trace = self._build_text_widget(trace, wrap="none", height=12)

        self._refresh_category_choices()

    def _build_merchant_mapping_tab(self, notebook: ttk.Notebook) -> None:
        frame = self._create_scrollable_tab(notebook, tr("Merchant Mapping"))

        filters = ttk.LabelFrame(frame, text="Search", padding=8)
        filters.pack(fill="x")
        ttk.Label(filters, text="Merchant").grid(row=0, column=0, sticky="w")
        ttk.Entry(filters, textvariable=self.merchant_mapping_search_var, width=32).grid(
            row=0, column=1, sticky="w", padx=(8, 0)
        )
        ttk.Label(filters, text="Category").grid(row=0, column=2, sticky="w", padx=(12, 0))
        ttk.Entry(filters, textvariable=self.merchant_mapping_category_var, width=24).grid(
            row=0, column=3, sticky="w", padx=(8, 0)
        )
        ttk.Button(filters, text="Apply", command=self._populate_merchant_mappings).grid(
            row=0, column=4, sticky="w", padx=(12, 0)
        )
        ttk.Button(filters, text="Reset", command=self._reset_merchant_mapping_filters).grid(
            row=0, column=5, sticky="w", padx=(8, 0)
        )

        table_frame = ttk.Frame(frame)
        table_frame.pack(fill="both", expand=True, pady=(8, 8))
        self.merchant_mapping_tree = self._build_treeview_with_scrollbars(
            table_frame,
            columns=self._MERCHANT_MAPPING_COLUMNS,
            show="headings",
            height=14,
        )
        widths = {
            "canonical_merchant": 190,
            "default_category": 150,
            "default_subcategory": 150,
            "mapping_source": 120,
            "linked_rule_count": 110,
            "last_used": 150,
            "last_updated": 150,
            "enabled": 80,
        }
        for column, width in widths.items():
            self.merchant_mapping_tree.heading(
                column,
                text=column,
                command=(lambda selected_column=column: self._sort_merchant_mappings_by(selected_column)),
            )
            self.merchant_mapping_tree.column(column, width=width, stretch=True, anchor="w")
        self.merchant_mapping_tree.bind("<<TreeviewSelect>>", lambda _: self._on_merchant_mapping_selection())

        editor = ttk.LabelFrame(frame, text="Mapping Editor", padding=8)
        editor.pack(fill="x")
        ttk.Label(editor, text="Canonical Merchant").grid(row=0, column=0, sticky="w")
        ttk.Entry(editor, textvariable=self.mapping_merchant_var, width=26).grid(row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Label(editor, text="Category").grid(row=0, column=2, sticky="w", padx=(12, 0))
        ttk.Entry(editor, textvariable=self.mapping_category_var, width=20).grid(row=0, column=3, sticky="w", padx=(8, 0))
        ttk.Label(editor, text="Subcategory").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(editor, textvariable=self.mapping_subcategory_var, width=26).grid(
            row=1, column=1, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Label(editor, text="Source").grid(row=1, column=2, sticky="w", padx=(12, 0), pady=(8, 0))
        ttk.Entry(editor, textvariable=self.mapping_source_var, width=20).grid(
            row=1, column=3, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Checkbutton(editor, text="Enabled", variable=self.mapping_enabled_var).grid(
            row=2, column=0, sticky="w", pady=(8, 0)
        )
        ttk.Button(editor, text="Save Mapping", command=self._save_merchant_mapping).grid(
            row=2, column=1, sticky="ew", padx=(8, 0), pady=(8, 0)
        )
        ttk.Button(editor, text="Disable/Enable", command=self._toggle_selected_merchant_mapping).grid(
            row=2, column=2, sticky="ew", padx=(8, 0), pady=(8, 0)
        )
        ttk.Button(editor, text="Delete Mapping", command=self._delete_selected_merchant_mapping).grid(
            row=2, column=3, sticky="ew", padx=(8, 0), pady=(8, 0)
        )

    def _build_rules_tab(self, notebook: ttk.Notebook) -> None:
        frame = self._create_scrollable_tab(notebook, tr("Rules"))

        table_frame = ttk.Frame(frame)
        table_frame.pack(fill="both", expand=True)
        self.rules_tree = self._build_treeview_with_scrollbars(
            table_frame,
            columns=("rule_id", "name", "priority", "enabled", "source", "category", "subcategory", "confidence", "conditions"),
            show="headings",
            height=12,
        )
        for column, width in {
            "rule_id": 70,
            "name": 180,
            "priority": 70,
            "enabled": 70,
            "source": 120,
            "category": 120,
            "subcategory": 140,
            "confidence": 90,
            "conditions": 620,
        }.items():
            self.rules_tree.heading(column, text=column)
            self.rules_tree.column(column, width=width, stretch=True)
        self.rules_tree.bind("<<TreeviewSelect>>", lambda _: self._on_rule_selection())

        editor = ttk.LabelFrame(frame, text="Rule Editor", padding=8)
        editor.pack(fill="x", pady=(8, 0))
        ttk.Label(editor, text="Rule Name").grid(row=0, column=0, sticky="w")
        ttk.Entry(editor, textvariable=self.rule_name_var, width=28).grid(row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Label(editor, text="Priority").grid(row=0, column=2, sticky="w", padx=(12, 0))
        ttk.Entry(editor, textvariable=self.rule_priority_var, width=10).grid(row=0, column=3, sticky="w", padx=(8, 0))
        ttk.Checkbutton(editor, text="Enabled", variable=self.rule_enabled_var).grid(row=0, column=4, sticky="w", padx=(12, 0))
        ttk.Label(editor, text="Source").grid(row=0, column=5, sticky="w", padx=(12, 0))
        ttk.Entry(editor, textvariable=self.rule_source_var, width=18).grid(row=0, column=6, sticky="w", padx=(8, 0))

        ttk.Label(editor, text="Category").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.rule_category_combo = ttk.Combobox(editor, textvariable=self.rule_category_var, width=22)
        self.rule_category_combo.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(editor, text="Subcategory").grid(row=1, column=2, sticky="w", pady=(8, 0), padx=(12, 0))
        ttk.Entry(editor, textvariable=self.rule_subcategory_var, width=24).grid(
            row=1, column=3, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Label(editor, text="Confidence").grid(row=1, column=4, sticky="w", pady=(8, 0), padx=(12, 0))
        ttk.Entry(editor, textvariable=self.rule_confidence_var, width=10).grid(row=1, column=5, sticky="w", padx=(8, 0), pady=(8, 0))

        conditions = ttk.LabelFrame(editor, text="Conditions (ALL)", padding=8)
        conditions.grid(row=2, column=0, columnspan=7, sticky="ew", pady=(10, 0))
        for column, header in enumerate(("Field", "Operator", "Value", "Min", "Max", "")):
            ttk.Label(conditions, text=header).grid(row=0, column=column, sticky="w", padx=(0, 6))
        self.rule_conditions_container = ttk.Frame(conditions)
        self.rule_conditions_container.grid(row=1, column=0, columnspan=6, sticky="ew")
        ttk.Button(conditions, text="Add Condition", command=self._add_rule_condition_row).grid(
            row=2, column=0, sticky="w", pady=(8, 0)
        )

        preview = ttk.LabelFrame(editor, text="Preview", padding=8)
        preview.grid(row=3, column=0, columnspan=7, sticky="ew", pady=(10, 0))
        ttk.Label(preview, textvariable=self.rule_preview_var, wraplength=1150, justify="left").pack(fill="x")

        testing = ttk.LabelFrame(editor, text="Test Rule", padding=8)
        testing.grid(row=4, column=0, columnspan=7, sticky="ew", pady=(10, 0))
        ttk.Label(testing, textvariable=self.rule_test_var, wraplength=1150, justify="left").pack(fill="x")
        ttk.Button(testing, text="Run Test Rule", command=self._test_rule).pack(anchor="w", pady=(8, 0))

        actions = ttk.Frame(editor)
        actions.grid(row=5, column=0, columnspan=7, sticky="w", pady=(10, 0))
        ttk.Button(actions, text="New Rule", command=self._clear_rule_editor).pack(side="left")
        ttk.Button(actions, text="Save Rule", command=self._save_rule).pack(side="left", padx=(8, 0))

        editor.columnconfigure(6, weight=1)
        conditions.columnconfigure(2, weight=1)
        conditions.columnconfigure(3, weight=1)
        conditions.columnconfigure(4, weight=1)
        self._add_rule_condition_row()
        self._refresh_rules_tab()

    def _default_batch_date(self) -> str:
        latest_valid = self.batch_discovery_snapshot.latest_valid_batch
        if latest_valid is not None:
            return latest_valid.batch_date
        return self.batches[0].batch_date if self.batches else ""

    def _reload_batch_discovery(self, *, select_latest: bool) -> None:
        self.batch_discovery_snapshot = get_discovery_snapshot(self.bank_root)
        self.batches = self.batch_discovery_snapshot.batches
        self.batch_lookup = {batch.batch_date: batch for batch in self.batches if batch.batch_date}
        if hasattr(self, "batch_combo"):
            self.batch_combo.configure(values=[batch.batch_date for batch in self.batches if batch.batch_date])
        if select_latest or self.selected_batch.get() not in self.batch_lookup:
            self.selected_batch.set(self._default_batch_date())
        self._refresh_batch_diagnostics()

    def _refresh_batches(self) -> None:
        previous_selection = self.selected_batch.get()
        self._reload_batch_discovery(select_latest=True)
        latest_valid = self.batch_discovery_snapshot.latest_valid_batch
        latest_text = latest_valid.batch_date if latest_valid is not None else "Nenhum"
        self.summary_var.set(
            f"Deteção de lotes atualizada. Último lote válido: {latest_text}. Seleção anterior: {previous_selection or 'Nenhum'}."
        )
        self._refresh_batch_details()

    def _refresh_batch_details(self) -> None:
        batch = self.batch_lookup.get(self.selected_batch.get())
        if batch is None:
            self._set_text(
                self.details_text,
                (
                    "Nenhum lote selecionado.\n"
                    f"Diretório bank resolvido: {self.batch_discovery_snapshot.resolved_bank_root}\n"
                    f"Relatório de diagnóstico: {self.batch_discovery_report_path}"
                ),
            )
            return
        issues = "\n".join(batch.issues) if batch.issues else "Nenhum"
        details = (
            f"Data do lote: {batch.batch_date}\n"
            f"CSV: {batch.csv_path}\n"
            f"PDF: {batch.pdf_path}\n"
            f"Problemas: {issues}\n"
            f"Diretório bank resolvido: {self.batch_discovery_snapshot.resolved_bank_root}\n"
            f"Relatório de diagnóstico: {self.batch_discovery_report_path}"
        )
        self._set_text(self.details_text, details)

    def _refresh_batch_diagnostics(self) -> None:
        if not hasattr(self, "batch_diagnostics_text"):
            return
        snapshot = self.batch_discovery_snapshot
        lines = [
            f"Diretório bank resolvido: {snapshot.resolved_bank_root}",
            f"Relatório de diagnóstico: {self.batch_discovery_report_path}",
            f"Último lote válido: {snapshot.latest_valid_batch.batch_date if snapshot.latest_valid_batch else 'Nenhum'}",
            "",
            "Todas as entradas encontradas em bank/:",
        ]
        if snapshot.entries:
            for entry in snapshot.entries:
                lines.append(f"- {entry.name}: {entry.reason}")
        else:
            lines.append("- Nenhuma entrada encontrada.")
        lines.extend(["", "Lotes válidos:"])
        if snapshot.valid_batches:
            for batch in snapshot.valid_batches:
                lines.append(f"- {batch.batch_date}: csv={batch.csv_path} pdf={batch.pdf_path}")
        else:
            lines.append("- Nenhum lote válido encontrado.")
        lines.extend(["", "Entradas ignoradas:"])
        if snapshot.ignored_entries:
            for entry in snapshot.ignored_entries:
                lines.append(f"- {entry.name}: {entry.reason}")
        else:
            lines.append("- Nenhuma entrada ignorada.")
        self._set_text(self.batch_diagnostics_text, "\n".join(lines))

    def _refresh_import_history(self) -> None:
        if not hasattr(self, "import_history_text"):
            return
        history = list_import_history(self.bank_root)
        if not history:
            self._set_text(self.import_history_text, tr("No historical imports registered yet."))
            return
        lines: list[str] = []
        for item in history:
            lines.extend(
                [
                    f"Lote {item['batch_date']} | Conta {item['account_display']}",
                    f"  Período: {item['period_start'] or 'N/D'} até {item['period_end'] or 'N/D'}",
                    f"  Estado: {item['processing_status']} | Inseridas: {item['inserted_transaction_count']} | Duplicadas: {item['duplicate_transaction_count']}",
                    f"  Sobreposição: {item['overlap_status']} | Importado em: {item['imported_at'] or 'N/D'}",
                    "",
                ]
            )
        self._set_text(self.import_history_text, "\n".join(lines).rstrip())

    def _refresh_monthly_summary(self) -> None:
        if not hasattr(self, "monthly_summary_text"):
            return
        if self.current_result is None or self.current_result.historical_import_result is None:
            summaries = list_monthly_account_summaries(self.bank_root)
        else:
            summaries = list_monthly_account_summaries(
                self.bank_root,
                account_id=self.current_result.historical_import_result.account.account_id,
            )
        if not summaries:
            self._set_text(self.monthly_summary_text, tr("No monthly summaries available yet."))
            return
        lines: list[str] = []
        for item in summaries:
            lines.extend(
                [
                    f"{item['month']} | Conta {item['account_display']}",
                    f"  Receitas: {item['total_income']} | Despesas: {item['total_expense']} | Transferências: {item['total_transfers']}",
                    f"  Pagamentos de cartão: {item['total_credit_card_payments']} | Investimentos: {item['total_investments']} | Tarifas: {item['total_fees']}",
                    f"  Impostos: {item['total_taxes']} | Levantamentos: {item['total_cash_withdrawals']} | Líquido: {item['net_operating_cashflow']}",
                    "",
                ]
            )
        self._set_text(self.monthly_summary_text, "\n".join(lines).rstrip())

    def _refresh_historical_transactions(self) -> None:
        if not hasattr(self, "historical_transactions_tree"):
            return
        self.historical_transactions_tree.delete(*self.historical_transactions_tree.get_children())
        account_id = None
        if self.current_result is not None and self.current_result.historical_import_result is not None:
            account_id = self.current_result.historical_import_result.account.account_id
        else:
            history = list_import_history(self.bank_root)
            if history:
                account_id = int(history[0]["account_id"])
        if account_id is None:
            self.historical_semantics_rows = ()
            return
        self.historical_semantics_rows = list_financial_semantics(self.bank_root, account_id=account_id)
        for row in self.historical_semantics_rows:
            tags = ("manual_override",) if row["semantic_source"] == "manual_override" else ()
            self.historical_transactions_tree.insert(
                "",
                "end",
                values=(
                    row["historical_transaction_id"],
                    row["batch_date"] or "",
                    row["source_row_number"],
                    row["booking_date"] or "",
                    row["raw_description"],
                    row["signed_amount"],
                    financial_role_label(row["financial_role"]),
                    planning_role_label(row["planning_role"]),
                    semantic_source_label(row["semantic_source"]),
                    row["semantic_reason"] or "",
                    row["updated_at"] or "",
                ),
                tags=tags,
            )

    def _on_historical_transaction_selection(self) -> None:
        selection = self.historical_transactions_tree.selection()
        if not selection:
            return
        values = self.historical_transactions_tree.item(selection[0], "values")
        if len(values) >= 7:
            self.manual_financial_role_var.set(values[6])

    def _save_financial_role_override(self) -> None:
        selection = self.historical_transactions_tree.selection()
        if not selection:
            messagebox.showerror(tr("Missing selection"), tr("Select one row first."))
            return
        values = self.historical_transactions_tree.item(selection[0], "values")
        historical_transaction_id = int(values[0])
        selected_label = self.manual_financial_role_var.get().strip()
        role_lookup = {financial_role_label(role): role for role in FINANCIAL_ROLES}
        selected_role = role_lookup.get(selected_label)
        if selected_role is None:
            raise ValueError(f"Unsupported localized financial role label: {selected_label}")
        set_financial_role_override(
            self.bank_root,
            historical_transaction_id=historical_transaction_id,
            financial_role=selected_role,
        )
        self._refresh_historical_transactions()
        self._refresh_monthly_summary()
        self.summary_var.set(
            tr_format(
                "Saved financial role override for transaction {transaction_id}.",
                transaction_id=historical_transaction_id,
            )
        )

    def _run_selected_batch(self) -> None:
        batch = self.batch_lookup.get(self.selected_batch.get())
        if batch is None:
            messagebox.showerror(tr("Missing batch"), tr("Please select a valid batch."))
            return
        try:
            self.current_result = process_batch(batch, self.bank_root)
        except Exception as exc:  # pragma: no cover
            messagebox.showerror(tr("Processing failed"), str(exc))
            return

        self.web_enrichment_summary_var.set(tr("Web enrichment is optional and only runs when triggered manually."))
        self._refresh_processed_result(
            self.current_result,
            status_message=tr_format(
                "Processed {batch_date} into {output_directory}",
                batch_date=self.current_result.batch.batch_date,
                output_directory=self.current_result.output_directory,
            ),
        )

    def _export_validation_workbook(self) -> None:
        if self.current_result is not None:
            account_id = self.current_result.historical_import_result.account.account_id
            batch_date = self.current_result.batch.batch_date
        else:
            selected_batch = self.batch_lookup.get(self.selected_batch.get())
            if selected_batch is None:
                messagebox.showerror(tr("Missing batch"), tr("Please select a valid batch first."))
                return
            account_id = None
            batch_date = selected_batch.batch_date
        target_path = get_financial_validation_report_path(self.bank_root, batch_date=batch_date)
        try:
            generated_path = generate_financial_validation_report(
                self.bank_root,
                target_path,
                account_id=account_id,
            )
        except Exception as exc:  # pragma: no cover
            messagebox.showerror(tr("Export failed"), str(exc))
            return
        self.summary_var.set(tr_format("Validation workbook exported to {path}", path=generated_path))

    def _populate_transactions(self, result) -> None:
        self.transaction_tree.delete(*self.transaction_tree.get_children())
        anomaly_rows = {anomaly.source_row_number for anomaly in result.anomalies if anomaly.source_row_number is not None}
        for row in result.reconciliation_rows:
            values = row.to_dict()
            tags: list[str] = []
            if row.transaction.source_row_number in anomaly_rows or row.reconciliation_status == "mismatch":
                tags.append("anomaly")
            if row.transaction.row_type == "opening_balance":
                tags.append("opening")
            self.transaction_tree.insert(
                "",
                "end",
                values=(
                    values["source_row_number"],
                    values["booking_date"],
                    values["value_date"],
                    values["raw_description"],
                    values["counterparty_guess"],
                    values["debit"],
                    values["credit"],
                    values["signed_amount"],
                    values["running_balance"],
                    values["row_type"],
                    values["reconciliation_status"],
                    values["reconciliation_difference"],
                ),
                tags=tuple(tags),
            )

    def _populate_anomalies(self, result) -> None:
        self.anomaly_tree.delete(*self.anomaly_tree.get_children())
        for anomaly in result.anomalies:
            self.anomaly_tree.insert(
                "",
                "end",
                values=(
                    anomaly.category,
                    anomaly.severity,
                    anomaly.source_row_number or "",
                    anomaly.transaction_number or "",
                    anomaly.message,
                ),
            )

    def _populate_categorization(self) -> None:
        self._destroy_inline_editor()
        selected_keys = self._selected_transaction_keys()
        self.categorization_tree.delete(*self.categorization_tree.get_children())
        if self.current_result is None or self.current_result.categorization_result is None:
            self.categorization_summary_var.set("Categorization source summary will appear after processing.")
            self.web_enrichment_summary_var.set("Web enrichment is optional and only runs when triggered manually.")
            self._set_text(self.categorization_trace, "Run reconciliation to populate categorization.")
            return

        categorization = self.current_result.categorization_result
        if categorization.skipped:
            self.categorization_summary_var.set("Categorization skipped.")
            self._set_text(self.categorization_trace, categorization.skip_reason or "Categorization skipped.")
            return

        search_text = self.categorization_search_var.get().strip().lower()
        merchant_filter = self.categorization_merchant_var.get().strip().lower()
        category_filter = self.categorization_category_var.get()
        source_filter = self.categorization_source_var.get()
        payment_filter = self.categorization_payment_type_var.get()
        transaction_lookup = {
            transaction.source_row_number: transaction for transaction in self.current_result.transactions
        }
        assignments = self._sorted_categorization_assignments(categorization.assignments, transaction_lookup)
        self.categorization_summary_var.set(self._build_categorization_source_summary(categorization.assignments))
        selected_item_ids: list[str] = []

        for assignment in assignments:
            display_date = self._format_display_date(
                self._resolve_display_date(
                    booking_date=assignment.booking_date,
                    trade_date=getattr(transaction_lookup.get(assignment.source_row_number), "trade_date", None),
                    value_date=assignment.value_date,
                )
            )
            if self.filter_uncategorized_var.get() and assignment.category_source != "uncategorized":
                continue
            if self.filter_low_confidence_var.get() and assignment.category_confidence >= Decimal("0.70"):
                continue
            if self.filter_needs_review_var.get() and not assignment.needs_review:
                continue
            if self.filter_recurring_var.get() and not assignment.is_recurring_candidate:
                continue
            if category_filter not in {"", "All"} and assignment.category != category_filter:
                continue
            if source_filter not in {"", "All"} and assignment.category_source != source_filter:
                continue
            if payment_filter not in {"", "All"} and assignment.payment_type != payment_filter:
                continue
            if merchant_filter and merchant_filter not in assignment.canonical_merchant.lower():
                continue
            if search_text and search_text not in " ".join(
                [
                    display_date.lower(),
                    assignment.raw_description.lower(),
                    assignment.canonical_merchant.lower(),
                    (assignment.transaction_number or "").lower(),
                ]
            ):
                continue

            tags: list[str] = []
            if assignment.needs_review:
                tags.append("needs_review")
            if assignment.user_override:
                tags.append("manual")
            item_id = self.categorization_tree.insert(
                "",
                "end",
                values=(
                    display_date,
                    assignment.raw_description,
                    assignment.canonical_merchant,
                    assignment.payment_type,
                    f"{assignment.signed_amount:.2f}",
                    assignment.category,
                    assignment.subcategory,
                    f"{assignment.category_confidence:.2f}",
                    assignment.category_source,
                    assignment.source_detail,
                    assignment.rule_name,
                    assignment.enrichment_status,
                    "" if assignment.enrichment_confidence is None else f"{assignment.enrichment_confidence:.2f}",
                    "yes" if assignment.needs_review else "",
                    assignment.transaction_key,
                ),
                tags=tuple(tags),
            )
            if assignment.transaction_key in selected_keys:
                selected_item_ids.append(item_id)

        if selected_item_ids:
            self.categorization_tree.selection_set(tuple(selected_item_ids))
            self.categorization_tree.focus(selected_item_ids[0])
        else:
            self._set_text(self.categorization_trace, "Select one or more rows to inspect traceability or apply actions.")

    def _refresh_category_choices(self) -> None:
        repository = CategorizationRepository(self.bank_root / "categorization.sqlite3")
        categories = repository.fetch_categories()
        unique_categories = ["All"] + sorted({item.category for item in categories})
        source_values = ["All"]
        self.category_filter_combo["values"] = unique_categories
        self.manual_category_combo["values"] = sorted({item.category for item in categories})
        self.bulk_category_combo["values"] = sorted({item.category for item in categories})
        if hasattr(self, "rule_category_combo"):
            self.rule_category_combo["values"] = sorted({item.category for item in categories})

        payment_types = ["All"]
        if self.current_result and self.current_result.categorization_result and not self.current_result.categorization_result.skipped:
            source_values.extend(
                sorted({item.category_source for item in self.current_result.categorization_result.assignments if item.category_source})
            )
            payment_types.extend(
                sorted({item.payment_type for item in self.current_result.categorization_result.assignments if item.payment_type})
            )
        self.payment_filter_combo["values"] = payment_types
        self.source_filter_combo["values"] = source_values
        if self.categorization_category_var.get() not in unique_categories:
            self.categorization_category_var.set("All")
        if self.categorization_source_var.get() not in source_values:
            self.categorization_source_var.set("All")
        if self.categorization_payment_type_var.get() not in payment_types:
            self.categorization_payment_type_var.set("All")

    def _reset_categorization_filters(self) -> None:
        self.filter_uncategorized_var.set(False)
        self.filter_low_confidence_var.set(False)
        self.filter_needs_review_var.set(False)
        self.filter_recurring_var.set(False)
        self.categorization_category_var.set("All")
        self.categorization_merchant_var.set("")
        self.categorization_source_var.set("All")
        self.categorization_payment_type_var.set("All")
        self.categorization_search_var.set("")
        self._populate_categorization()

    def _refresh_enrichment_diagnostics_summary(self) -> None:
        diagnostics = collect_categorization_diagnostics(self.bank_root)
        provider_details = diagnostics.get("provider_configuration", {})
        provider_configured = "yes" if build_default_web_enricher().lookup_client is not None else "no"
        failed_count = diagnostics.get("enrichment_status_counts", {}).get("failed", 0)
        self.enrichment_diagnostics_var.set(
            f"Enrichment diagnostics: provider configured {provider_configured} | "
            f"active {provider_details.get('provider_class_name', 'N/A') or 'N/A'} | "
            f"endpoint {provider_details.get('provider_configuration', {}).get('host', 'N/A') or 'N/A'} | "
            f"proxy mode {provider_details.get('provider_configuration', {}).get('proxy_mode', 'N/A') or 'N/A'} | "
            f"cache rows {diagnostics.get('web_enrichment_cache_row_count', 0)} | "
            f"failed rows {failed_count}"
        )

    def _on_categorization_selection(self) -> None:
        assignment = self._selected_assignment()
        if assignment is None:
            self._set_text(self.categorization_trace, "Select one or more rows to inspect traceability or apply actions.")
            return
        self.manual_category_var.set(assignment.category)
        self.manual_subcategory_var.set(assignment.subcategory)
        self.bulk_category_var.set(assignment.category)
        self.bulk_subcategory_var.set(assignment.subcategory)
        self.alias_merchant_var.set(assignment.canonical_merchant)
        self.alias_payment_type_var.set(assignment.payment_type)
        self.exclude_var.set(assignment.excluded_from_categorization)
        details = (
            f"Transaction key: {assignment.transaction_key}\n"
            f"Description: {assignment.raw_description}\n"
            f"Merchant: {assignment.canonical_merchant}\n"
            f"Payment type: {assignment.payment_type}\n"
            f"Category: {assignment.category} / {assignment.subcategory or '-'}\n"
            f"Confidence: {assignment.category_confidence:.2f}\n"
            f"Source: {assignment.category_source}\n"
            f"Source detail: {assignment.source_detail or 'N/A'}\n"
            f"Rule ID: {assignment.rule_id or 'N/A'}\n"
            f"Rule name: {assignment.rule_name or 'N/A'}\n"
            f"Manual override: {assignment.user_override}\n"
            f"Needs review: {assignment.needs_review}\n"
            f"Recurring candidate: {assignment.is_recurring_candidate}\n"
            f"Excluded from categorization: {assignment.excluded_from_categorization}\n"
            f"Enrichment status: {assignment.enrichment_status}\n"
            f"Enrichment source: {assignment.enrichment_source or 'N/A'}\n"
            f"Enrichment confidence: "
            f"{'' if assignment.enrichment_confidence is None else f'{assignment.enrichment_confidence:.2f}'}\n"
            f"Inferred website: {assignment.inferred_website or 'N/A'}\n"
            f"Inferred business type: {assignment.inferred_business_type or 'N/A'}"
        )
        self._set_text(self.categorization_trace, details)

    @staticmethod
    def _build_categorization_source_summary(assignments) -> str:
        counts = {
            "manual_override": 0,
            "local_rule": 0,
            "merchant_mapping": 0,
            "web_enrichment": 0,
            "heuristic": 0,
            "uncategorized": 0,
        }
        for assignment in assignments:
            if assignment.category_source in counts:
                counts[assignment.category_source] += 1
        return (
            "Manual override: {manual_override} | Local rule: {local_rule} | Merchant mapping: {merchant_mapping} | "
            "Web enrichment: {web_enrichment} | Heuristic: {heuristic} | Uncategorized: {uncategorized}"
        ).format(**counts)

    @staticmethod
    def _build_web_enrichment_run_summary(previous_assignments, refreshed_result) -> str:
        categorization = refreshed_result.categorization_result
        if categorization is None:
            return "Web enrichment did not run."
        run_summary = categorization.enrichment_run_summary
        newly_categorized = 0
        for assignment in categorization.assignments:
            previous = previous_assignments.get(assignment.transaction_key)
            if (
                previous is not None
                and previous.category_source != "web_enrichment"
                and assignment.category_source == "web_enrichment"
            ):
                newly_categorized += 1
        return (
            "Web enrichment run: "
            f"rows checked {run_summary.rows_checked} | "
            f"cached hits {run_summary.cached_hits} | "
            f"fresh lookups attempted {run_summary.fresh_lookups_attempted} | "
            f"successful enrichments {run_summary.successful_enrichments} | "
            f"failed lookups {run_summary.failed_lookups} | "
            f"rows newly categorized by web_enrichment {newly_categorized}"
        )

    def _populate_merchant_mappings(self) -> None:
        if not hasattr(self, "merchant_mapping_tree"):
            return
        self.merchant_mapping_tree.delete(*self.merchant_mapping_tree.get_children())
        mappings = self._sorted_merchant_mappings(list_merchant_mappings(self.bank_root))
        merchant_filter = self.merchant_mapping_search_var.get().strip().lower()
        category_filter = self.merchant_mapping_category_var.get().strip().lower()
        for mapping in mappings:
            if merchant_filter and merchant_filter not in mapping.canonical_merchant.lower():
                continue
            if category_filter and category_filter not in mapping.default_category.lower():
                continue
            self.merchant_mapping_tree.insert(
                "",
                "end",
                values=(
                    mapping.canonical_merchant,
                    mapping.default_category,
                    mapping.default_subcategory,
                    mapping.mapping_source,
                    mapping.linked_rule_count,
                    mapping.last_used or "",
                    mapping.last_updated or "",
                    "yes" if mapping.enabled else "no",
                ),
            )

    def _reset_merchant_mapping_filters(self) -> None:
        self.merchant_mapping_search_var.set("")
        self.merchant_mapping_category_var.set("")
        self._populate_merchant_mappings()

    def _on_merchant_mapping_selection(self) -> None:
        if not hasattr(self, "merchant_mapping_tree"):
            return
        selection = self.merchant_mapping_tree.selection()
        if not selection:
            return
        values = self.merchant_mapping_tree.item(selection[0], "values")
        self.mapping_merchant_var.set(values[0])
        self.mapping_category_var.set(values[1])
        self.mapping_subcategory_var.set(values[2])
        self.mapping_source_var.set(values[3] or "local")
        self.mapping_enabled_var.set(values[7] == "yes")

    def _save_merchant_mapping(self) -> None:
        canonical_merchant = self.mapping_merchant_var.get().strip()
        category = self.mapping_category_var.get().strip()
        if not canonical_merchant or not category:
            messagebox.showerror("Missing mapping", "Canonical merchant and category are required.")
            return
        save_merchant_mapping(
            self.bank_root,
            MerchantCategoryMapping(
                canonical_merchant=canonical_merchant,
                default_category=category,
                default_subcategory=self.mapping_subcategory_var.get().strip(),
                mapping_source=self.mapping_source_var.get().strip() or "local",
                enabled=self.mapping_enabled_var.get(),
            ),
        )
        self._populate_merchant_mappings()
        if self.current_result is not None:
            self._reprocess_after_categorization_change(f"Saved merchant mapping for {canonical_merchant}.")

    def _toggle_selected_merchant_mapping(self) -> None:
        selection = getattr(self, "merchant_mapping_tree", None)
        if selection is None or not self.merchant_mapping_tree.selection():
            messagebox.showerror("Missing selection", "Select a merchant mapping first.")
            return
        item = self.merchant_mapping_tree.item(self.merchant_mapping_tree.selection()[0], "values")
        enabled = item[7] != "yes"
        set_merchant_mapping_enabled(self.bank_root, item[0], enabled)
        self.mapping_enabled_var.set(enabled)
        self._populate_merchant_mappings()
        if self.current_result is not None:
            state = "enabled" if enabled else "disabled"
            self._reprocess_after_categorization_change(f"{state.title()} merchant mapping for {item[0]}.")

    def _delete_selected_merchant_mapping(self) -> None:
        selection = getattr(self, "merchant_mapping_tree", None)
        if selection is None or not self.merchant_mapping_tree.selection():
            messagebox.showerror("Missing selection", "Select a merchant mapping first.")
            return
        item = self.merchant_mapping_tree.item(self.merchant_mapping_tree.selection()[0], "values")
        delete_merchant_mapping(self.bank_root, item[0])
        self._populate_merchant_mappings()
        if self.current_result is not None:
            self._reprocess_after_categorization_change(f"Deleted merchant mapping for {item[0]}.")

    def _assign_selected_category(self) -> None:
        assignment = self._selected_assignment(error_message="Select one or more rows first.")
        if assignment is None:
            return
        category = self.manual_category_var.get().strip()
        if not category:
            messagebox.showerror("Missing category", "Enter a category for the selected transaction.")
            return
        set_transaction_category_override(
            self.bank_root, self.current_result, assignment.transaction_key, category, self.manual_subcategory_var.get().strip()
        )
        self._reprocess_after_categorization_change("Saved manual override.")

    def _apply_bulk_category(self) -> None:
        if self.current_result is None or self.current_result.categorization_result is None:
            return
        transaction_keys = tuple(sorted(self._selected_transaction_keys()))
        if not transaction_keys:
            messagebox.showerror("Missing selection", "Select one or more rows first.")
            return
        category = self.bulk_category_var.get().strip()
        if not category:
            messagebox.showerror("Missing category", "Enter a category before applying the bulk change.")
            return
        updated = set_transaction_category_overrides(
            self.bank_root,
            self.current_result,
            transaction_keys,
            category,
            self.bulk_subcategory_var.get().strip(),
        )
        self._reprocess_after_categorization_change(f"Applied bulk category update to {updated} selected row(s).")

    def _clear_categorization_selection(self) -> None:
        self.categorization_tree.selection_remove(*self.categorization_tree.selection())
        self._set_text(self.categorization_trace, "Select one or more rows to inspect traceability or apply actions.")

    def _apply_to_similar(self) -> None:
        assignment = self._selected_assignment(error_message="Select one or more rows first.")
        if assignment is None:
            return
        category = self.manual_category_var.get().strip()
        if not category:
            messagebox.showerror("Missing category", "Enter a category before applying to similar transactions.")
            return
        count = apply_category_to_similar_transactions(
            self.bank_root, self.current_result, assignment.transaction_key, category, self.manual_subcategory_var.get().strip()
        )
        self._reprocess_after_categorization_change(f"Applied category to {count} similar transaction(s).")

    def _create_rule(self) -> None:
        assignment = self._selected_assignment(error_message="Select one or more rows first.")
        if assignment is None:
            return
        category = self.manual_category_var.get().strip()
        if not category:
            messagebox.showerror("Missing category", "Enter a category before creating a rule.")
            return
        rule_id = create_rule_from_manual_correction(
            self.bank_root, self.current_result, assignment.transaction_key, category, self.manual_subcategory_var.get().strip()
        )
        self._reprocess_after_categorization_change(f"Created deterministic rule {rule_id}.")

    def _update_alias(self) -> None:
        assignment = self._selected_assignment(error_message="Select one or more rows first.")
        if assignment is None:
            return
        canonical_merchant = self.alias_merchant_var.get().strip()
        if not canonical_merchant:
            messagebox.showerror("Missing alias", "Enter a canonical merchant name before saving the alias.")
            return
        update_merchant_alias(
            self.bank_root,
            assignment.raw_description,
            canonical_merchant,
            self.alias_payment_type_var.get().strip(),
        )
        self._reprocess_after_categorization_change("Updated merchant alias.")

    def _toggle_exclusion(self) -> None:
        assignment = self._selected_assignment(error_message="Select one or more rows first.")
        if assignment is None:
            return
        set_transaction_excluded_from_categorization(
            self.bank_root, self.current_result, assignment.transaction_key, self.exclude_var.get()
        )
        self._reprocess_after_categorization_change("Updated categorization exclusion.")

    def _run_web_enrichment(self) -> None:
        if self.current_result is None or self.current_result.categorization_result is None:
            messagebox.showerror("Missing batch", "Run reconciliation before requesting web enrichment.")
            return
        if self.current_result.categorization_result.skipped:
            messagebox.showerror("Categorization skipped", "Web enrichment is unavailable when categorization is skipped.")
            return
        batch = self.batch_lookup.get(self.selected_batch.get())
        if batch is None:
            messagebox.showerror("Missing batch", "Please select a valid batch.")
            return

        previous_assignments = {
            assignment.transaction_key: assignment for assignment in self.current_result.categorization_result.assignments
        }
        try:
            refreshed_result = process_batch(batch, self.bank_root, allow_live_web_enrichment=True)
        except Exception as exc:  # pragma: no cover
            messagebox.showerror("Web enrichment failed", str(exc))
            return

        self.web_enrichment_summary_var.set(
            self._build_web_enrichment_run_summary(previous_assignments, refreshed_result)
        )
        self._refresh_processed_result(refreshed_result, status_message="Completed manual web enrichment run.")

    def _debug_enrichment(self) -> None:
        assignment = self._selected_assignment()
        if assignment is None:
            messagebox.showerror("Missing selection", "Select one row first.")
            return
        if self.current_result is None:
            messagebox.showerror("Missing batch", "Run reconciliation before requesting enrichment diagnostics.")
            return
        report = generate_enrichment_debug_report(self.bank_root, self.current_result, assignment.transaction_key)
        self.enrichment_debug_report_var.set(f"Last debug report: {report['report_paths']['markdown']}")
        self._set_text(self.categorization_trace, self._format_debug_report_trace(report))
        self._refresh_enrichment_diagnostics_summary()

    @staticmethod
    def _format_debug_report_trace(report: dict[str, object]) -> str:
        transaction = report["transaction"]
        final_decision = report["final_decision"]
        provider_execution = report["provider_execution"]
        lookup_input = report["lookup_input"]
        return (
            f"Transaction key: {transaction['transaction_identifier']}\n"
            f"Merchant: {transaction['canonical_merchant']}\n"
            f"Current enrichment status: {transaction['current_enrichment_status']}\n"
            f"Eligibility: {report['eligibility_check']['eligible']} ({report['eligibility_check']['reason']})\n"
            f"Legacy query: {lookup_input['normalization'].get('legacy_query', '') or 'N/A'}\n"
            f"Query: {lookup_input['query_text'] or 'N/A'}\n"
            f"Provider configured: {provider_execution['provider_configured']}\n"
            f"Provider endpoint: {provider_execution['provider_configuration'].get('api_url', 'N/A')}\n"
            f"Provider proxy mode: {provider_execution['provider_configuration'].get('proxy_mode', 'N/A')}\n"
            f"Network attempted: {provider_execution['network_lookup_attempted']}\n"
            f"Response status: {provider_execution['response_status'] or 'N/A'}\n"
            f"Exception: {provider_execution['exception_type'] or 'N/A'} {provider_execution['exception_message'] or ''}\n"
            f"Failure category: {provider_execution['failure_category'] or 'N/A'}\n"
            f"Decision: {final_decision['decision']}\n"
            f"Reason: {final_decision['reason']}\n"
            f"Report path: {report['report_paths']['markdown']}"
        ).strip()

    def _reprocess_after_categorization_change(self, status_message: str) -> None:
        batch = self.batch_lookup.get(self.selected_batch.get())
        if batch is None:
            return
        self.web_enrichment_summary_var.set("Web enrichment is optional and only runs when triggered manually.")
        self._refresh_processed_result(process_batch(batch, self.bank_root), status_message=status_message)

    def _refresh_processed_result(self, result, *, status_message: str) -> None:
        selected_keys = self._selected_transaction_keys()
        self.current_result = result
        current_keys = {
            assignment.transaction_key
            for assignment in self.current_result.categorization_result.assignments
        } if self.current_result.categorization_result and not self.current_result.categorization_result.skipped else set()
        selected_keys &= current_keys
        self.summary_var.set(status_message)
        self._populate_transactions(self.current_result)
        self._populate_anomalies(self.current_result)
        summary_lines = list(self.current_result.audit_summary.to_lines())
        if self.current_result.categorization_result is not None:
            summary_lines.extend([""] + self.current_result.categorization_result.summary_lines())
        if self.current_result.historical_import_result is not None:
            summary_lines.extend([""] + self.current_result.historical_import_result.summary_lines())
        self._set_text(self.summary_text, "\n".join(summary_lines))
        self._set_text(self.comparison_text, json.dumps(self.current_result.document_comparison.to_dict(), indent=2))
        self._refresh_import_history()
        self._refresh_monthly_summary()
        self._refresh_historical_transactions()
        self._refresh_category_choices()
        self._populate_categorization()
        self._populate_merchant_mappings()
        self._refresh_enrichment_diagnostics_summary()
        self._refresh_rules_tab()

    def _selected_assignment(self, error_message: str | None = None):
        if self.current_result is None or self.current_result.categorization_result is None:
            return None
        selection = self.categorization_tree.selection()
        if not selection:
            if error_message:
                messagebox.showerror("Missing selection", error_message)
            return None
        transaction_key = self._item_transaction_key(selection[0])
        if transaction_key is None:
            return None
        for assignment in self.current_result.categorization_result.assignments:
            if assignment.transaction_key == transaction_key:
                return assignment
        return None

    def _begin_inline_edit(self, event) -> str | None:
        item_id = self.categorization_tree.identify_row(event.y)
        column_id = self.categorization_tree.identify_column(event.x)
        editable_columns = {
            self._tree_column_id("category"),
            self._tree_column_id("subcategory"),
        }
        if not item_id or column_id not in editable_columns:
            return None
        self._destroy_inline_editor()
        bbox = self.categorization_tree.bbox(item_id, column_id)
        if not bbox:
            return None
        values = list(self.categorization_tree.item(item_id, "values"))
        value_index = int(column_id[1:]) - 1
        entry = ttk.Entry(self.categorization_tree)
        entry.insert(0, values[value_index])
        entry.select_range(0, "end")
        entry.focus_set()
        entry.place(x=bbox[0], y=bbox[1], width=bbox[2], height=bbox[3])
        entry.bind("<Return>", lambda _: self._commit_inline_edit(item_id, column_id))
        entry.bind("<Escape>", lambda _: self._destroy_inline_editor())
        entry.bind("<FocusOut>", lambda _: self._commit_inline_edit(item_id, column_id))
        self._inline_editor = entry
        self._inline_editor_item = item_id
        self._inline_editor_column = column_id
        return "break"

    def _commit_inline_edit(self, item_id: str, column_id: str) -> None:
        if self._inline_editor is None or self.current_result is None:
            return
        new_value = self._inline_editor.get().strip()
        values = list(self.categorization_tree.item(item_id, "values"))
        transaction_key = values[self._CATEGORIZATION_VALUE_INDEX["transaction_key"]]
        assignment = self._find_assignment_by_key(transaction_key)
        if assignment is None:
            self._destroy_inline_editor()
            return

        category = assignment.category
        subcategory = assignment.subcategory
        if column_id == self._tree_column_id("category"):
            if not new_value:
                messagebox.showerror("Missing category", "Category cannot be blank.")
                self._inline_editor.focus_set()
                return
            category = new_value
        elif column_id == self._tree_column_id("subcategory"):
            subcategory = new_value
        else:
            self._destroy_inline_editor()
            return

        if category == assignment.category and subcategory == assignment.subcategory:
            self._destroy_inline_editor()
            return

        self._destroy_inline_editor()
        set_transaction_category_override(
            self.bank_root,
            self.current_result,
            transaction_key,
            category,
            subcategory,
        )
        self._reprocess_after_categorization_change("Saved manual override from categorization grid.")

    def _destroy_inline_editor(self) -> None:
        if self._inline_editor is not None:
            self._inline_editor.destroy()
        self._inline_editor = None
        self._inline_editor_item = None
        self._inline_editor_column = None

    def _find_assignment_by_key(self, transaction_key: str):
        if self.current_result is None or self.current_result.categorization_result is None:
            return None
        for assignment in self.current_result.categorization_result.assignments:
            if assignment.transaction_key == transaction_key:
                return assignment
        return None

    def _selected_transaction_keys(self) -> set[str]:
        keys: set[str] = set()
        for item_id in self.categorization_tree.selection():
            transaction_key = self._item_transaction_key(item_id)
            if transaction_key:
                keys.add(transaction_key)
        return keys

    def _item_transaction_key(self, item_id: str) -> str | None:
        values = self.categorization_tree.item(item_id, "values")
        if len(values) <= self._CATEGORIZATION_VALUE_INDEX["transaction_key"]:
            return None
        return values[self._CATEGORIZATION_VALUE_INDEX["transaction_key"]]

    def _tree_column_id(self, column_name: str) -> str:
        return f"#{self._CATEGORIZATION_VALUE_INDEX[column_name] + 1}"

    def _sort_categorization_by(self, column_name: str) -> None:
        if column_name not in self._CATEGORIZATION_SORTABLE_COLUMNS:
            return
        if self._categorization_sort_column == column_name:
            self._categorization_sort_descending = not self._categorization_sort_descending
        else:
            self._categorization_sort_column = column_name
            self._categorization_sort_descending = False
        self._populate_categorization()

    def _sorted_categorization_assignments(self, assignments, transaction_lookup):
        if self._categorization_sort_column not in self._CATEGORIZATION_SORTABLE_COLUMNS:
            return tuple(assignments)

        def build_value(assignment):
            display_date = self._resolve_display_date(
                booking_date=assignment.booking_date,
                trade_date=getattr(transaction_lookup.get(assignment.source_row_number), "trade_date", None),
                value_date=assignment.value_date,
            )
            sort_column = self._categorization_sort_column
            if sort_column == "date":
                return display_date
            if sort_column == "signed_amount":
                return assignment.signed_amount
            if sort_column == "confidence":
                return assignment.category_confidence
            if sort_column == "raw_description":
                return assignment.raw_description.casefold()
            if sort_column == "canonical_merchant":
                return assignment.canonical_merchant.casefold()
            if sort_column == "category":
                return assignment.category.casefold()
            if sort_column == "subcategory":
                return assignment.subcategory.casefold()
            if sort_column == "source":
                return assignment.category_source.casefold()
            return None

        non_empty: list[object] = []
        empty: list[object] = []
        for assignment in assignments:
            sort_value = build_value(assignment)
            if sort_value in {None, ""}:
                empty.append(assignment)
            else:
                non_empty.append(assignment)

        non_empty.sort(key=build_value, reverse=self._categorization_sort_descending)
        return tuple(non_empty + empty)

    def _sort_merchant_mappings_by(self, column_name: str) -> None:
        if self._merchant_mapping_sort_column == column_name:
            self._merchant_mapping_sort_descending = not self._merchant_mapping_sort_descending
        else:
            self._merchant_mapping_sort_column = column_name
            self._merchant_mapping_sort_descending = False
        self._populate_merchant_mappings()

    def _sorted_merchant_mappings(self, mappings):
        sort_column = self._merchant_mapping_sort_column

        def build_value(mapping: MerchantCategoryMapping):
            if sort_column == "linked_rule_count":
                return mapping.linked_rule_count
            if sort_column == "enabled":
                return mapping.enabled
            return getattr(mapping, sort_column).casefold() if getattr(mapping, sort_column) else ""

        return tuple(sorted(mappings, key=build_value, reverse=self._merchant_mapping_sort_descending))

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    @staticmethod
    def _resolve_display_date(*, booking_date, trade_date, value_date):
        return booking_date or trade_date or value_date

    @staticmethod
    def _format_display_date(display_date) -> str:
        return display_date.isoformat() if display_date else ""

    def _refresh_rules_tab(self) -> None:
        if not hasattr(self, "rules_tree"):
            return
        selected_rule_id = self.selected_rule_id
        self.rules_tree.delete(*self.rules_tree.get_children())
        selected_item_id = None
        for rule in list_category_rules(self.bank_root):
            conditions_text = "; ".join(self._format_condition(condition) for condition in rule.conditions)
            item_id = self.rules_tree.insert(
                "",
                "end",
                values=(
                    rule.rule_id,
                    rule.name,
                    rule.priority,
                    "yes" if rule.is_active else "no",
                    rule.source,
                    rule.category,
                    rule.subcategory,
                    f"{rule.confidence:.2f}",
                    conditions_text,
                ),
            )
            if selected_rule_id is not None and rule.rule_id == selected_rule_id:
                selected_item_id = item_id
        if selected_item_id is not None:
            self.rules_tree.selection_set((selected_item_id,))
            self.rules_tree.focus(selected_item_id)

    def _on_rule_selection(self) -> None:
        selection = self.rules_tree.selection()
        if not selection:
            return
        values = self.rules_tree.item(selection[0], "values")
        rule_id = int(values[0])
        rule = next((item for item in list_category_rules(self.bank_root) if item.rule_id == rule_id), None)
        if rule is None:
            return
        self.selected_rule_id = rule.rule_id
        self.rule_name_var.set(rule.name)
        self.rule_priority_var.set(str(rule.priority))
        self.rule_enabled_var.set(rule.is_active)
        self.rule_source_var.set(rule.source)
        self.rule_category_var.set(rule.category)
        self.rule_subcategory_var.set(rule.subcategory)
        self.rule_confidence_var.set(f"{rule.confidence:.2f}")
        self._load_rule_conditions(rule.conditions)
        self.rule_test_var.set("Draft loaded. Run Test Rule to check current transaction matches.")
        self._update_rule_preview()

    def _clear_rule_editor(self) -> None:
        self.selected_rule_id = None
        self.rule_name_var.set("")
        self.rule_priority_var.set("100")
        self.rule_enabled_var.set(True)
        self.rule_source_var.set("local")
        self.rule_category_var.set("")
        self.rule_subcategory_var.set("")
        self.rule_confidence_var.set("0.80")
        self._load_rule_conditions(())
        self.rule_test_var.set("Test Rule will show draft matches without saving.")
        if hasattr(self, "rules_tree"):
            self.rules_tree.selection_remove(*self.rules_tree.selection())
        self._update_rule_preview()

    def _save_rule(self) -> None:
        category = self.rule_category_var.get().strip()
        if not category:
            messagebox.showerror("Missing category", "Enter a category before saving the rule.")
            return
        try:
            priority = int(self.rule_priority_var.get().strip())
        except ValueError:
            messagebox.showerror("Invalid priority", "Priority must be an integer.")
            return
        try:
            confidence = Decimal(self.rule_confidence_var.get().strip())
        except Exception:
            messagebox.showerror("Invalid confidence", "Confidence must be a decimal value.")
            return
        try:
            conditions = self._collect_rule_conditions()
        except ValueError as exc:
            messagebox.showerror("Invalid conditions", str(exc))
            return
        if not conditions:
            messagebox.showerror("Missing conditions", "Add at least one condition before saving the rule.")
            return
        match_type, pattern, payment_type, amount_min, amount_max = self._build_legacy_rule_fields(conditions)

        rule = CategoryRule(
            rule_id=self.selected_rule_id,
            priority=priority,
            category=category,
            subcategory=self.rule_subcategory_var.get().strip(),
            match_type=match_type,
            pattern=pattern,
            payment_type=payment_type,
            amount_min=amount_min,
            amount_max=amount_max,
            confidence=confidence,
            is_active=self.rule_enabled_var.get(),
            source=self.rule_source_var.get().strip() or "local",
            conditions=conditions,
            name=self.rule_name_var.get().strip(),
        )
        rule_id = save_category_rule(self.bank_root, rule)
        self.selected_rule_id = rule_id
        self._refresh_rules_tab()
        if self.current_result is not None:
            self._reprocess_after_categorization_change(f"Saved rule {rule_id}.")
        else:
            self.summary_var.set(f"Saved rule {rule_id}.")

    @staticmethod
    def _format_condition(condition: RuleCondition) -> str:
        return f"{condition.field_name}:{condition.operator}"

    @staticmethod
    def _format_condition_line(condition: RuleCondition) -> str:
        return "|".join(
            [
                condition.field_name,
                condition.operator,
                condition.value,
                "" if condition.value_min is None else f"{condition.value_min}",
                "" if condition.value_max is None else f"{condition.value_max}",
            ]
        )

    def _add_rule_condition_row(self, condition: RuleCondition | None = None) -> None:
        if not hasattr(self, "rule_conditions_container"):
            return
        row_frame = ttk.Frame(self.rule_conditions_container)
        row_frame.grid(row=len(self.rule_condition_rows), column=0, sticky="ew", pady=(0, 4))
        row_frame.columnconfigure(2, weight=1)
        row_frame.columnconfigure(3, weight=1)
        row_frame.columnconfigure(4, weight=1)

        field_name, operator, value, value_min, value_max = self._condition_to_editor_state(condition)
        field_var = tk.StringVar(value=field_name)
        operator_var = tk.StringVar(value=operator)
        value_var = tk.StringVar(value=value)
        min_var = tk.StringVar(value=value_min)
        max_var = tk.StringVar(value=value_max)

        field_combo = ttk.Combobox(
            row_frame,
            textvariable=field_var,
            state="readonly",
            width=22,
            values=tuple(self._RULE_FIELD_SPECS),
        )
        operator_combo = ttk.Combobox(row_frame, textvariable=operator_var, state="readonly", width=18)
        value_entry = ttk.Entry(row_frame, textvariable=value_var, width=34)
        min_entry = ttk.Entry(row_frame, textvariable=min_var, width=16)
        max_entry = ttk.Entry(row_frame, textvariable=max_var, width=16)
        remove_button = ttk.Button(row_frame, text="Remove")

        field_combo.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        operator_combo.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        value_entry.grid(row=0, column=2, sticky="ew", padx=(0, 6))
        min_entry.grid(row=0, column=3, sticky="ew", padx=(0, 6))
        max_entry.grid(row=0, column=4, sticky="ew", padx=(0, 6))
        remove_button.grid(row=0, column=5, sticky="w")

        row = {
            "frame": row_frame,
            "field_var": field_var,
            "operator_var": operator_var,
            "value_var": value_var,
            "min_var": min_var,
            "max_var": max_var,
            "field_combo": field_combo,
            "operator_combo": operator_combo,
            "value_entry": value_entry,
            "min_entry": min_entry,
            "max_entry": max_entry,
        }
        self.rule_condition_rows.append(row)

        def refresh(*_args) -> None:
            self._refresh_condition_row(row)
            self._update_rule_preview()

        field_combo.bind("<<ComboboxSelected>>", lambda _event: refresh())
        operator_combo.bind("<<ComboboxSelected>>", lambda _event: refresh())
        for variable in (value_var, min_var, max_var):
            variable.trace_add("write", refresh)
        remove_button.configure(command=lambda current_row=row: self._remove_rule_condition_row(current_row))
        self._refresh_condition_row(row)
        self._update_rule_preview()

    def _remove_rule_condition_row(self, row: dict[str, object]) -> None:
        if len(self.rule_condition_rows) == 1:
            self.rule_condition_rows[0]["field_var"].set("canonical_merchant")
            self.rule_condition_rows[0]["operator_var"].set("equals")
            self.rule_condition_rows[0]["value_var"].set("")
            self.rule_condition_rows[0]["min_var"].set("")
            self.rule_condition_rows[0]["max_var"].set("")
            self._refresh_condition_row(self.rule_condition_rows[0])
            self._update_rule_preview()
            return
        frame = row["frame"]
        if row in self.rule_condition_rows:
            self.rule_condition_rows.remove(row)
        frame.destroy()
        self._regrid_rule_condition_rows()
        self._update_rule_preview()

    def _regrid_rule_condition_rows(self) -> None:
        for index, row in enumerate(self.rule_condition_rows):
            row["frame"].grid_configure(row=index, column=0)

    def _load_rule_conditions(self, conditions: tuple[RuleCondition, ...]) -> None:
        if not hasattr(self, "rule_conditions_container"):
            return
        for row in self.rule_condition_rows:
            row["frame"].destroy()
        self.rule_condition_rows = []
        for condition in (conditions or (None,)):
            self._add_rule_condition_row(condition)
        self._update_rule_preview()

    def _refresh_condition_row(self, row: dict[str, object]) -> None:
        field_name = row["field_var"].get() or "canonical_merchant"
        allowed_operators = self._rule_operators_for_field(field_name)
        operator_combo = row["operator_combo"]
        operator_combo.configure(values=allowed_operators)
        if row["operator_var"].get() not in allowed_operators:
            row["operator_var"].set(allowed_operators[0])
        operator = row["operator_var"].get()
        value_entry = row["value_entry"]
        min_entry = row["min_entry"]
        max_entry = row["max_entry"]
        if operator == "between":
            value_entry.grid_remove()
            min_entry.grid()
            max_entry.grid()
        else:
            value_entry.grid()
            min_entry.grid_remove()
            max_entry.grid_remove()

    @classmethod
    def _rule_operators_for_field(cls, field_name: str) -> tuple[str, ...]:
        spec = cls._RULE_FIELD_SPECS.get(field_name, cls._RULE_FIELD_SPECS["canonical_merchant"])
        if spec["kind"] == "numeric":
            return cls._RULE_NUMERIC_OPERATORS
        return cls._RULE_TEXT_OPERATORS

    @classmethod
    def _condition_to_editor_state(cls, condition: RuleCondition | None) -> tuple[str, str, str, str, str]:
        if condition is None:
            return ("canonical_merchant", "equals", "", "", "")
        operator = condition.operator
        value = condition.value
        value_min = "" if condition.value_min is None else f"{condition.value_min}"
        value_max = "" if condition.value_max is None else f"{condition.value_max}"

        if condition.field_name in {"canonical_merchant", "raw_description", "payment_type"} and condition.operator == "regex":
            mapped_operator, mapped_value = cls._regex_to_editor_operator(condition.value)
            operator = mapped_operator
            value = mapped_value
        elif condition.field_name == "signed_amount":
            if condition.operator == "between" and condition.value_min is not None and condition.value_min == condition.value_max:
                operator = "equals"
                value = f"{condition.value_min}"
                value_min = ""
                value_max = ""
            elif condition.operator == "greater_or_equal":
                value = f"{condition.value_min}" if condition.value_min is not None else condition.value
            elif condition.operator == "less_or_equal":
                value = f"{condition.value_max}" if condition.value_max is not None else condition.value

        return (condition.field_name, operator, value, value_min, value_max)

    @staticmethod
    def _regex_to_editor_operator(pattern: str) -> tuple[str, str]:
        starts_with = re.fullmatch(r"^\^([^\[\]\(\)\?\+\*\|\{\}\\]+)\.\*$", pattern)
        if starts_with is not None:
            return ("starts_with", starts_with.group(1))
        ends_with = re.fullmatch(r"^([^\[\]\(\)\?\+\*\|\{\}\\]+)\$$", pattern)
        if ends_with is not None:
            return ("ends_with", ends_with.group(1))
        return ("regex", pattern)

    def _collect_rule_conditions(self) -> tuple[RuleCondition, ...]:
        conditions: list[RuleCondition] = []
        for index, row in enumerate(self.rule_condition_rows, start=1):
            field_name = row["field_var"].get().strip()
            operator = row["operator_var"].get().strip()
            if not field_name or not operator:
                raise ValueError(f"Condition {index} is missing a field or operator.")
            if field_name not in self._RULE_FIELD_SPECS:
                raise ValueError(f"Condition {index} has an unsupported field.")
            spec = self._RULE_FIELD_SPECS[field_name]
            value = row["value_var"].get().strip()
            min_text = row["min_var"].get().strip()
            max_text = row["max_var"].get().strip()
            if spec["kind"] == "numeric":
                conditions.extend(self._build_numeric_conditions(index, field_name, operator, value, min_text, max_text))
            else:
                if not value:
                    raise ValueError(f"Condition {index} requires a value.")
                conditions.append(
                    RuleCondition(
                        field_name=field_name,
                        operator=self._map_text_operator_to_storage(operator),
                        value=self._map_text_value_to_storage(operator, value),
                    )
                )
        return tuple(conditions)

    @staticmethod
    def _build_numeric_conditions(
        index: int,
        field_name: str,
        operator: str,
        value: str,
        min_text: str,
        max_text: str,
    ) -> list[RuleCondition]:
        try:
            if operator == "between":
                if not min_text or not max_text:
                    raise ValueError(f"Condition {index} requires both Min and Max.")
                value_min = Decimal(min_text)
                value_max = Decimal(max_text)
                return [RuleCondition(field_name=field_name, operator="between", value_min=value_min, value_max=value_max)]
            if not value:
                raise ValueError(f"Condition {index} requires a value.")
            parsed_value = Decimal(value)
        except Exception as exc:
            if isinstance(exc, ValueError):
                raise
            raise ValueError(f"Condition {index} has an invalid numeric value.") from exc

        if operator == "equals":
            return [RuleCondition(field_name=field_name, operator="between", value_min=parsed_value, value_max=parsed_value)]
        if operator == "greater_or_equal":
            return [RuleCondition(field_name=field_name, operator="greater_or_equal", value_min=parsed_value)]
        if operator == "less_or_equal":
            return [RuleCondition(field_name=field_name, operator="less_or_equal", value_max=parsed_value)]
        raise ValueError(f"Condition {index} has an unsupported numeric operator.")

    @staticmethod
    def _map_text_operator_to_storage(operator: str) -> str:
        if operator in {"starts_with", "ends_with"}:
            return "regex"
        return operator

    @staticmethod
    def _map_text_value_to_storage(operator: str, value: str) -> str:
        if operator == "starts_with":
            return f"^{re.escape(value)}.*"
        if operator == "ends_with":
            return f"{re.escape(value)}$"
        return value

    @classmethod
    def _build_legacy_rule_fields(
        cls, conditions: tuple[RuleCondition, ...]
    ) -> tuple[str, str, str | None, Decimal | None, Decimal | None]:
        match_type = conditions[0].operator if conditions else ""
        pattern = conditions[0].value if conditions else ""
        payment_type = None
        amount_min = None
        amount_max = None

        for condition in conditions:
            if condition.field_name == "canonical_merchant" and condition.operator == "equals":
                match_type = "exact"
                pattern = condition.value
            elif condition.field_name == "raw_description" and condition.operator == "contains":
                match_type = "contains"
                pattern = condition.value
            elif condition.field_name == "raw_description" and condition.operator == "regex":
                match_type = "regex"
                pattern = condition.value
            elif condition.field_name == "payment_type" and condition.operator == "equals":
                if match_type in {"", "equals"} and not pattern:
                    match_type = "payment_type"
                    pattern = condition.value
                else:
                    payment_type = condition.value
            elif condition.field_name == "signed_amount":
                if condition.operator == "between":
                    amount_min = condition.value_min
                    amount_max = condition.value_max
                elif condition.operator == "greater_or_equal":
                    amount_min = condition.value_min
                elif condition.operator == "less_or_equal":
                    amount_max = condition.value_max
        return (match_type, pattern, payment_type, amount_min, amount_max)

    def _update_rule_preview(self) -> None:
        if not hasattr(self, "rule_preview_var"):
            return
        conditions = self._safe_collect_rule_conditions()
        self.rule_preview_var.set(
            self._build_rule_preview_text(
                rule_name=self.rule_name_var.get().strip(),
                category=self.rule_category_var.get().strip(),
                subcategory=self.rule_subcategory_var.get().strip(),
                conditions=conditions,
            )
        )

    def _safe_collect_rule_conditions(self) -> tuple[RuleCondition, ...]:
        try:
            return self._collect_rule_conditions()
        except ValueError:
            return ()

    @classmethod
    def _build_rule_preview_text(
        cls,
        *,
        rule_name: str,
        category: str,
        subcategory: str,
        conditions: tuple[RuleCondition, ...],
    ) -> str:
        fragments = [cls._condition_preview(condition) for condition in conditions]
        if not fragments:
            condition_text = "no conditions yet"
        elif len(fragments) == 1:
            condition_text = fragments[0]
        else:
            condition_text = "; and ".join(fragments)
        target = category or "[category]"
        if subcategory:
            target = f"{target} / {subcategory}"
        if rule_name:
            return f"{rule_name}: If {condition_text}, assign {target}."
        return f"If {condition_text}, assign {target}."

    @classmethod
    def _condition_preview(cls, condition: RuleCondition) -> str:
        field_label = cls._RULE_FIELD_SPECS.get(condition.field_name, {}).get("label", condition.field_name).lower()
        if condition.field_name == "signed_amount":
            if condition.operator == "between":
                return f"{field_label} is between {condition.value_min} and {condition.value_max}"
            if condition.operator == "greater_or_equal":
                return f"{field_label} is at least {condition.value_min}"
            if condition.operator == "less_or_equal":
                return f"{field_label} is at most {condition.value_max}"
        if condition.operator == "regex":
            operator, value = cls._regex_to_editor_operator(condition.value)
            if operator == "starts_with":
                return f"{field_label} starts with '{value}'"
            if operator == "ends_with":
                return f"{field_label} ends with '{value}'"
        operator_text = condition.operator.replace("_", " ")
        return f"{field_label} {operator_text} '{condition.value}'"

    def _test_rule(self) -> None:
        if self.current_result is None or self.current_result.categorization_result is None:
            self.rule_test_var.set("Run reconciliation first to test a rule against current transactions.")
            return
        try:
            conditions = self._collect_rule_conditions()
            priority = int(self.rule_priority_var.get().strip() or "100")
            confidence = Decimal(self.rule_confidence_var.get().strip() or "0.80")
        except ValueError as exc:
            self.rule_test_var.set(f"Cannot test rule: {exc}")
            return
        except Exception:
            self.rule_test_var.set("Cannot test rule: confidence must be a decimal value.")
            return

        match_type, pattern, payment_type, amount_min, amount_max = self._build_legacy_rule_fields(conditions)
        draft_rule = CategoryRule(
            rule_id=self.selected_rule_id,
            priority=priority,
            category=self.rule_category_var.get().strip() or "Other",
            subcategory=self.rule_subcategory_var.get().strip(),
            match_type=match_type,
            pattern=pattern,
            payment_type=payment_type,
            amount_min=amount_min,
            amount_max=amount_max,
            confidence=confidence,
            is_active=self.rule_enabled_var.get(),
            source=self.rule_source_var.get().strip() or "local",
            conditions=conditions,
            name=self.rule_name_var.get().strip(),
        )
        assignment_by_row = {}
        if self.current_result.categorization_result is not None:
            assignment_by_row = {
                item.source_row_number: item
                for item in self.current_result.categorization_result.assignments
            }
        matched_samples: list[str] = []
        match_count = 0
        for transaction in self.current_result.transactions:
            assignment = assignment_by_row.get(transaction.source_row_number)
            if assignment is None:
                continue
            matched_rule = match_rule(
                transaction=transaction,
                canonical_merchant=assignment.canonical_merchant,
                payment_type=assignment.payment_type,
                rules=(draft_rule,),
                is_recurring_candidate=assignment.is_recurring_candidate,
            )
            if matched_rule is None:
                continue
            match_count += 1
            if len(matched_samples) < 3:
                matched_samples.append(
                    f"row {transaction.source_row_number}: {assignment.canonical_merchant or transaction.raw_description}"
                )
        sample_text = "; ".join(matched_samples) if matched_samples else "no sample matches"
        self.rule_test_var.set(f"Matches {match_count} current transaction(s); samples: {sample_text}.")


def launch_app(bank_root: Path) -> None:
    root = tk.Tk()
    FinanceApp(root, bank_root)
    root.mainloop()
