from __future__ import annotations

import tkinter as tk
from decimal import Decimal
from pathlib import Path
from tkinter import messagebox, ttk

from finance_mvp.ui.audit_data import (
    AuditDataService,
    DuplicateAuditRow,
    SuggestionAuditRow,
    TransactionAuditRow,
)


class AuditReviewApp:
    def __init__(self, root: tk.Tk, project_root: Path) -> None:
        self.root = root
        self.project_root = Path(project_root)
        self.service = AuditDataService(self.project_root)
        self.root.title("FinanceAgent Audit Review")
        self.root.geometry("1680x980")

        self.search_var = tk.StringVar()
        self.origin_var = tk.StringVar(value="All")
        self.category_var = tk.StringVar(value="All")
        self.validation_var = tk.StringVar(value="All")
        self.method_var = tk.StringVar(value="All")
        self.issuer_var = tk.StringVar(value="All")
        self.cardholder_var = tk.StringVar(value="All")
        self.only_suspicious_var = tk.BooleanVar(value=False)
        self.note_var = tk.StringVar()
        self.category_edit_var = tk.StringVar()
        self.group_edit_var = tk.StringVar()

        self._transaction_rows: tuple[TransactionAuditRow, ...] = ()
        self._suggestion_rows: tuple[SuggestionAuditRow, ...] = ()
        self._duplicate_rows: tuple[DuplicateAuditRow, ...] = ()
        self._group_rows: tuple[dict[str, object], ...] = ()
        self._sort_state: dict[str, tuple[str, bool]] = {}

        self._build_layout()
        self.refresh_all()

    def _build_layout(self) -> None:
        controls = ttk.Frame(self.root, padding=10)
        controls.pack(fill="x")

        ttk.Label(controls, text="Search").grid(row=0, column=0, sticky="w")
        ttk.Entry(controls, textvariable=self.search_var, width=32).grid(row=0, column=1, sticky="w", padx=(6, 12))
        ttk.Label(controls, text="Origin").grid(row=0, column=2, sticky="w")
        ttk.Combobox(controls, textvariable=self.origin_var, state="readonly", width=12, values=("All", "bank", "card")).grid(
            row=0, column=3, sticky="w", padx=(6, 12)
        )
        ttk.Label(controls, text="Category").grid(row=0, column=4, sticky="w")
        self.category_combo = ttk.Combobox(controls, textvariable=self.category_var, state="readonly", width=28)
        self.category_combo.grid(row=0, column=5, sticky="w", padx=(6, 12))
        ttk.Label(controls, text="Validation").grid(row=0, column=6, sticky="w")
        ttk.Combobox(
            controls,
            textvariable=self.validation_var,
            state="readonly",
            width=16,
            values=("All", "validated", "pending", "rejected"),
        ).grid(row=0, column=7, sticky="w", padx=(6, 12))

        ttk.Label(controls, text="Method").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.method_combo = ttk.Combobox(controls, textvariable=self.method_var, state="readonly", width=18)
        self.method_combo.grid(row=1, column=1, sticky="w", padx=(6, 12), pady=(8, 0))
        ttk.Label(controls, text="Issuer").grid(row=1, column=2, sticky="w", pady=(8, 0))
        self.issuer_combo = ttk.Combobox(controls, textvariable=self.issuer_var, state="readonly", width=18)
        self.issuer_combo.grid(row=1, column=3, sticky="w", padx=(6, 12), pady=(8, 0))
        ttk.Label(controls, text="Cardholder").grid(row=1, column=4, sticky="w", pady=(8, 0))
        self.cardholder_combo = ttk.Combobox(controls, textvariable=self.cardholder_var, state="readonly", width=18)
        self.cardholder_combo.grid(row=1, column=5, sticky="w", padx=(6, 12), pady=(8, 0))
        ttk.Checkbutton(controls, text="Suspicious only", variable=self.only_suspicious_var).grid(
            row=1, column=6, sticky="w", pady=(8, 0)
        )
        ttk.Button(controls, text="Apply Filters", command=self.populate_transactions).grid(
            row=1, column=7, sticky="w", pady=(8, 0)
        )
        ttk.Button(controls, text="Refresh", command=self.refresh_all).grid(row=1, column=8, sticky="w", padx=(8, 0), pady=(8, 0))

        actions = ttk.LabelFrame(self.root, text="Review Actions", padding=10)
        actions.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Label(actions, text="Category").grid(row=0, column=0, sticky="w")
        ttk.Entry(actions, textvariable=self.category_edit_var, width=28).grid(row=0, column=1, sticky="w", padx=(6, 12))
        ttk.Button(actions, text="Save Category", command=self.save_category_for_selection).grid(row=0, column=2, sticky="w")
        ttk.Label(actions, text="Group").grid(row=0, column=3, sticky="w", padx=(12, 0))
        ttk.Entry(actions, textvariable=self.group_edit_var, width=18).grid(row=0, column=4, sticky="w", padx=(6, 12))
        ttk.Button(actions, text="Save Group Override", command=self.save_group_for_selection).grid(row=0, column=5, sticky="w")
        ttk.Label(actions, text="Note").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(actions, textvariable=self.note_var, width=50).grid(row=1, column=1, columnspan=3, sticky="we", padx=(6, 12), pady=(8, 0))
        ttk.Button(actions, text="Mark Validated", command=lambda: self.set_validation_for_selection("validated")).grid(row=1, column=4, sticky="w", pady=(8, 0))
        ttk.Button(actions, text="Mark Pending", command=lambda: self.set_validation_for_selection("pending")).grid(row=1, column=5, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Button(actions, text="Mark Rejected", command=lambda: self.set_validation_for_selection("rejected")).grid(row=1, column=6, sticky="w", padx=(8, 0), pady=(8, 0))

        self.summary_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.summary_var, padding=(10, 0)).pack(fill="x")

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.transaction_tree = self._build_tree(
            notebook,
            "Transactions",
            (
                "date",
                "origin",
                "batch",
                "issuer",
                "cardholder",
                "merchant",
                "description",
                "amount",
                "row_type",
                "category",
                "method",
                "validation",
                "group",
            ),
        )
        self.suggestion_tree = self._build_tree(
            notebook,
            "Review Queue",
            ("origin", "status", "batch", "description", "current", "suggested", "confidence", "provider"),
        )
        self.group_tree = self._build_tree(
            notebook,
            "Groups",
            ("group_id", "account_id", "description", "category", "frequency", "occurrences", "confidence"),
        )
        self.duplicate_tree = self._build_tree(
            notebook,
            "Duplicates",
            ("origin", "severity", "batch", "description", "detail"),
        )
        summary_frame = ttk.Frame(notebook)
        notebook.add(summary_frame, text="Summary")
        self.summary_text = tk.Text(summary_frame, wrap="word")
        self.summary_text.pack(fill="both", expand=True)
        self.summary_text.configure(state="disabled")

    def _build_tree(self, notebook: ttk.Notebook, title: str, columns: tuple[str, ...]) -> ttk.Treeview:
        frame = ttk.Frame(notebook)
        notebook.add(frame, text=title)
        tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="extended")
        vertical = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        for column in columns:
            tree.heading(column, text=column.title().replace("_", " "), command=lambda c=column, t=tree: self.sort_tree(t, c))
            width = 120
            if column in {"description", "detail", "merchant", "current", "suggested"}:
                width = 260
            tree.column(column, width=width, stretch=True)
        tree.tag_configure("suspicious", background="#fff0f0")
        tree.tag_configure("validated", background="#eef7ee")
        tree.tag_configure("pending", background="#fff7d6")
        return tree

    def refresh_all(self) -> None:
        self._transaction_rows = self.service.load_transaction_rows()
        self._suggestion_rows = self.service.load_suggestion_rows()
        self._duplicate_rows = self.service.load_duplicate_rows()
        self._group_rows = self.service.load_group_rows()
        self._refresh_filter_choices()
        self.populate_transactions()
        self.populate_suggestions()
        self.populate_groups()
        self.populate_duplicates()
        self.populate_summary()

    def _refresh_filter_choices(self) -> None:
        categories = ["All"] + list(self.service.category_choices())
        methods = ["All"] + sorted({row.category_source for row in self._transaction_rows if row.category_source})
        issuers = ["All"] + sorted({row.issuer_name for row in self._transaction_rows if row.issuer_name})
        cardholders = ["All"] + sorted({row.cardholder_name for row in self._transaction_rows if row.cardholder_name})
        self.category_combo.configure(values=tuple(categories))
        self.category_var.set(self.category_var.get() if self.category_var.get() in categories else "All")
        self.method_combo.configure(values=tuple(methods))
        self.issuer_combo.configure(values=tuple(issuers))
        self.cardholder_combo.configure(values=tuple(cardholders))
        for variable, values in ((self.method_var, methods), (self.issuer_var, issuers), (self.cardholder_var, cardholders)):
            if variable.get() not in values:
                variable.set("All")

    def filtered_transactions(self) -> tuple[TransactionAuditRow, ...]:
        text = self.search_var.get().strip().lower()
        rows = []
        for row in self._transaction_rows:
            category_label = row.category if not row.subcategory else f"{row.category} / {row.subcategory}"
            validation = row.validation_status or "pending"
            if self.origin_var.get() != "All" and row.source_system != self.origin_var.get():
                continue
            if self.category_var.get() != "All" and category_label != self.category_var.get():
                continue
            if self.validation_var.get() != "All" and validation != self.validation_var.get():
                continue
            if self.method_var.get() != "All" and row.category_source != self.method_var.get():
                continue
            if self.issuer_var.get() != "All" and row.issuer_name != self.issuer_var.get():
                continue
            if self.cardholder_var.get() != "All" and row.cardholder_name != self.cardholder_var.get():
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
                ]
            ):
                continue
            rows.append(row)
        return tuple(rows)

    def populate_transactions(self) -> None:
        self.transaction_tree.delete(*self.transaction_tree.get_children())
        rows = self.filtered_transactions()
        for row in rows:
            validation = row.validation_status or "pending"
            group_value = row.group_override or row.group_label
            tags = []
            if row.suspicious:
                tags.append("suspicious")
            if validation == "validated":
                tags.append("validated")
            if validation == "pending":
                tags.append("pending")
            self.transaction_tree.insert(
                "",
                "end",
                iid=row.record_key,
                values=(
                    row.booking_date or row.value_date,
                    row.source_system,
                    row.batch_reference,
                    row.issuer_name,
                    row.cardholder_name,
                    row.canonical_merchant,
                    row.raw_description,
                    f"{row.amount:.2f}",
                    row.row_type,
                    row.category if not row.subcategory else f"{row.category} / {row.subcategory}",
                    row.category_source,
                    validation,
                    group_value,
                ),
                tags=tuple(tags),
            )
        self.summary_var.set(
            f"Transactions={len(self._transaction_rows)} | Filtered={len(rows)} | PendingSuggestions={sum(1 for row in self._suggestion_rows if row.review_status == 'pending')}"
        )

    def populate_suggestions(self) -> None:
        self.suggestion_tree.delete(*self.suggestion_tree.get_children())
        for row in self._suggestion_rows:
            self.suggestion_tree.insert(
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

    def populate_groups(self) -> None:
        self.group_tree.delete(*self.group_tree.get_children())
        for row in self._group_rows:
            self.group_tree.insert(
                "",
                "end",
                values=(
                    row["recurrence_group_id"],
                    row["account_id"],
                    row["description"],
                    f"{row['category']} / {row['subcategory']}".strip(" /"),
                    row["frequency"],
                    row["occurrence_count"],
                    row["confidence_score"],
                ),
            )

    def populate_duplicates(self) -> None:
        self.duplicate_tree.delete(*self.duplicate_tree.get_children())
        for row in self._duplicate_rows:
            self.duplicate_tree.insert(
                "",
                "end",
                values=(row.source_system, row.severity, row.batch_reference, row.description, row.detail),
                tags=("suspicious",),
            )

    def populate_summary(self) -> None:
        metrics = self.service.load_summary_metrics()
        lines = [
            f"Project root: {self.project_root}",
            f"Transactions loaded: {metrics['transaction_count']}",
            f"Bank transactions: {metrics['bank_transaction_count']}",
            f"Card transactions: {metrics['card_transaction_count']}",
            f"Needs review: {metrics['needs_review_count']}",
            f"Pending validation: {metrics['pending_validation_count']}",
            f"Pending suggestion queue rows: {metrics['pending_suggestion_count']}",
            f"Duplicate or overlap diagnostics: {metrics['duplicate_count']}",
            f"Monthly financial view rows: {metrics['monthly_row_count']}",
        ]
        self.summary_text.configure(state="normal")
        self.summary_text.delete("1.0", "end")
        self.summary_text.insert("1.0", "\n".join(lines))
        self.summary_text.configure(state="disabled")

    def selected_transaction_keys(self) -> tuple[str, ...]:
        selection = self.transaction_tree.selection()
        return tuple(str(item) for item in selection)

    def selected_suggestion_rows(self) -> tuple[SuggestionAuditRow, ...]:
        selected = {str(item) for item in self.suggestion_tree.selection()}
        return tuple(
            row for row in self._suggestion_rows if f"{row.source_system}:{row.suggestion_id}" in selected
        )

    def save_category_for_selection(self) -> None:
        record_keys = self.selected_transaction_keys()
        if not record_keys:
            messagebox.showinfo("Audit Review", "Select at least one transaction row.")
            return
        category_text = self.category_edit_var.get().strip()
        if not category_text:
            messagebox.showinfo("Audit Review", "Enter a category or category / subcategory value.")
            return
        if " / " in category_text:
            category, subcategory = [part.strip() for part in category_text.split(" / ", 1)]
        else:
            category, subcategory = category_text, ""
        updated = self.service.save_transaction_category(record_keys, category=category, subcategory=subcategory)
        self.refresh_all()
        messagebox.showinfo("Audit Review", f"Updated {updated} transaction row(s).")

    def save_group_for_selection(self) -> None:
        record_keys = self.selected_transaction_keys()
        if not record_keys:
            messagebox.showinfo("Audit Review", "Select at least one transaction row.")
            return
        updated = self.service.save_group_override(record_keys, group_label=self.group_edit_var.get())
        self.refresh_all()
        messagebox.showinfo("Audit Review", f"Updated group override for {updated} row(s).")

    def set_validation_for_selection(self, status: str) -> None:
        record_keys = self.selected_transaction_keys()
        if not record_keys:
            messagebox.showinfo("Audit Review", "Select at least one transaction row.")
            return
        updated = self.service.save_validation_state(record_keys, validation_status=status, note=self.note_var.get())
        self.refresh_all()
        messagebox.showinfo("Audit Review", f"Updated validation state for {updated} row(s).")

    def apply_suggestion_decision(self, decision: str) -> None:
        rows = self.selected_suggestion_rows()
        if not rows:
            messagebox.showinfo("Audit Review", "Select at least one suggestion row.")
            return
        summary = self.service.apply_suggestion_decision(rows, decision=decision, note=self.note_var.get())
        self.refresh_all()
        messagebox.showinfo("Audit Review", f"Applied {decision} to {len(rows)} suggestion row(s).\n{summary}")

    def sort_tree(self, tree: ttk.Treeview, column: str) -> None:
        reverse = self._sort_state.get(str(tree), ("", False))[0] == column and not self._sort_state.get(str(tree), ("", False))[1]
        values = [(tree.set(item, column), item) for item in tree.get_children("")]
        try:
            values.sort(key=lambda item: Decimal(item[0]), reverse=reverse)
        except Exception:
            values.sort(key=lambda item: item[0].lower(), reverse=reverse)
        for index, (_, item) in enumerate(values):
            tree.move(item, "", index)
        self._sort_state[str(tree)] = (column, reverse)


def launch_audit_review_app(project_root: Path) -> None:
    root = tk.Tk()
    app = AuditReviewApp(root, project_root)
    toolbar = ttk.Frame(root, padding=(10, 0, 10, 10))
    toolbar.pack(fill="x")
    ttk.Button(toolbar, text="Validate Suggestions", command=lambda: app.apply_suggestion_decision("validated")).pack(side="left")
    ttk.Button(toolbar, text="Reject Suggestions", command=lambda: app.apply_suggestion_decision("rejected")).pack(side="left", padx=(8, 0))
    ttk.Button(toolbar, text="Defer Suggestions", command=lambda: app.apply_suggestion_decision("deferred")).pack(side="left", padx=(8, 0))
    root.mainloop()
