from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class CardDiscoveryEntry:
    name: str
    path: Path
    matched: bool
    reason: str
    statement_key: str | None = None
    extension: str | None = None


@dataclass(frozen=True)
class CardStatementFileSet:
    statement_key: str
    period_key: str
    issuer_code: str
    issuer_name: str
    csv_path: Path | None = None
    pdf_path: Path | None = None
    issues: tuple[str, ...] = ()

    @property
    def is_valid(self) -> bool:
        return self.csv_path is not None and self.pdf_path is not None and not self.issues


@dataclass(frozen=True)
class CardDiscoverySnapshot:
    cards_root: Path
    resolved_cards_root: Path
    entries: tuple[CardDiscoveryEntry, ...]
    statements: tuple[CardStatementFileSet, ...]

    @property
    def matched_entries(self) -> tuple[CardDiscoveryEntry, ...]:
        return tuple(entry for entry in self.entries if entry.matched)

    @property
    def ignored_entries(self) -> tuple[CardDiscoveryEntry, ...]:
        return tuple(entry for entry in self.entries if not entry.matched)

    @property
    def valid_statements(self) -> tuple[CardStatementFileSet, ...]:
        return tuple(statement for statement in self.statements if statement.is_valid)


@dataclass(frozen=True)
class CardCsvRow:
    source_row_number: int
    issuer_name: str
    source_format: str
    account_number: str | None
    card_account_identifier: str | None
    card_product: str | None
    cardholder_name: str | None
    card_number_mask: str | None
    purchase_date: date | None
    booking_date: date | None
    description: str
    raw_description: str
    merchant: str | None
    amount: Decimal
    signed_amount: Decimal
    currency: str | None
    original_currency: str | None
    original_amount: Decimal | None
    exchange_rate: Decimal | None
    debit_credit_indicator: str | None
    status: str | None
    sector: str | None
    merchant_category: str | None
    registered_category: str | None
    row_type: str
    original_order_index: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_row_number": self.source_row_number,
            "issuer_name": self.issuer_name,
            "source_format": self.source_format,
            "account_number": self.account_number or "",
            "card_account_identifier": self.card_account_identifier or "",
            "card_product": self.card_product or "",
            "cardholder_name": self.cardholder_name or "",
            "card_number_mask": self.card_number_mask or "",
            "purchase_date": self.purchase_date.isoformat() if self.purchase_date else "",
            "booking_date": self.booking_date.isoformat() if self.booking_date else "",
            "description": self.description,
            "raw_description": self.raw_description,
            "merchant": self.merchant or "",
            "amount": f"{self.amount:.2f}",
            "signed_amount": f"{self.signed_amount:.2f}",
            "currency": self.currency or "",
            "original_currency": self.original_currency or "",
            "original_amount": "" if self.original_amount is None else f"{self.original_amount:.2f}",
            "exchange_rate": "" if self.exchange_rate is None else f"{self.exchange_rate:.8f}",
            "debit_credit_indicator": self.debit_credit_indicator or "",
            "status": self.status or "",
            "sector": self.sector or "",
            "merchant_category": self.merchant_category or "",
            "registered_category": self.registered_category or "",
            "row_type": self.row_type,
        }


@dataclass(frozen=True)
class CardStatementMetadata:
    statement_key: str
    period_key: str
    issuer_code: str
    issuer_name: str
    source_format: str
    statement_period_start: date | None
    statement_period_end: date | None
    statement_date: date | None
    due_date: date | None
    debit_date: date | None
    account_holder: str | None
    account_number: str | None
    card_account_identifier: str | None
    card_product: str | None
    currency: str | None
    previous_balance: Decimal | None
    payment_amount: Decimal | None
    new_transactions_total: Decimal | None
    statement_total_amount: Decimal | None
    spending_limit: Decimal | None = None
    minimum_payment: Decimal | None = None
    cardholder_totals: tuple[tuple[str, Decimal], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for key in ("statement_period_start", "statement_period_end", "statement_date", "due_date", "debit_date"):
            value = payload[key]
            payload[key] = value.isoformat() if value else None
        for key in (
            "previous_balance",
            "payment_amount",
            "new_transactions_total",
            "statement_total_amount",
            "spending_limit",
            "minimum_payment",
        ):
            value = payload[key]
            payload[key] = None if value is None else f"{value:.2f}"
        payload["cardholder_totals"] = [
            {"cardholder_name": name, "amount": f"{amount:.2f}"}
            for name, amount in self.cardholder_totals
        ]
        return payload


@dataclass(frozen=True)
class CardPdfAudit:
    issuer_name: str
    page_count: int
    extracted_text_characters: int
    statement_period_start: date | None
    statement_period_end: date | None
    statement_date: date | None
    due_date: date | None
    debit_date: date | None
    account_holder: str | None
    account_number: str | None
    card_account_identifier: str | None
    card_product: str | None
    currency: str | None
    previous_balance: Decimal | None
    payment_amount: Decimal | None
    new_transactions_total: Decimal | None
    statement_total_amount: Decimal | None
    minimum_payment: Decimal | None
    cardholder_totals: tuple[tuple[str, Decimal], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for key in ("statement_period_start", "statement_period_end", "statement_date", "due_date", "debit_date"):
            value = payload[key]
            payload[key] = value.isoformat() if value else None
        for key in (
            "previous_balance",
            "payment_amount",
            "new_transactions_total",
            "statement_total_amount",
            "minimum_payment",
        ):
            value = payload[key]
            payload[key] = None if value is None else f"{value:.2f}"
        payload["cardholder_totals"] = [
            {"cardholder_name": name, "amount": f"{amount:.2f}"}
            for name, amount in self.cardholder_totals
        ]
        return payload


@dataclass(frozen=True)
class CardDocumentComparison:
    issuer_name: str
    statement_key: str
    pdf_statement_total_amount: Decimal | None
    csv_statement_total_amount: Decimal | None
    pdf_previous_balance: Decimal | None
    csv_previous_balance: Decimal | None
    pdf_payment_amount: Decimal | None
    csv_payment_amount: Decimal | None
    pdf_new_transactions_total: Decimal | None
    csv_new_transactions_total: Decimal | None
    pdf_row_count_hint: int | None
    csv_row_count: int
    row_type_counts: dict[str, int]
    cardholder_counts: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for key in (
            "pdf_statement_total_amount",
            "csv_statement_total_amount",
            "pdf_previous_balance",
            "csv_previous_balance",
            "pdf_payment_amount",
            "csv_payment_amount",
            "pdf_new_transactions_total",
            "csv_new_transactions_total",
        ):
            value = payload[key]
            payload[key] = None if value is None else f"{value:.2f}"
        return payload


@dataclass(frozen=True)
class CardImportOverlapSummary:
    duplicate_statement_detected: bool
    overlap_type: str
    duplicate_rows_detected: int
    inserted_rows: int
    has_prior_history: bool
    statement_key: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CardImportResult:
    statement_id: int
    import_run_id: int
    processing_status: str
    duplicate_status: str
    total_rows: int
    inserted_transactions: int
    duplicate_transactions: int
    overlap_summary: CardImportOverlapSummary

    def to_dict(self) -> dict[str, Any]:
        return {
            "statement_id": self.statement_id,
            "import_run_id": self.import_run_id,
            "processing_status": self.processing_status,
            "duplicate_status": self.duplicate_status,
            "total_rows": self.total_rows,
            "inserted_transactions": self.inserted_transactions,
            "duplicate_transactions": self.duplicate_transactions,
            "overlap_summary": self.overlap_summary.to_dict(),
        }


@dataclass(frozen=True)
class CardProcessingResult:
    statement: CardStatementFileSet
    metadata: CardStatementMetadata
    pdf_audit: CardPdfAudit
    transactions: tuple[CardCsvRow, ...]
    document_comparison: CardDocumentComparison
    output_directory: Path
    import_result: CardImportResult
    categorization_result: "CardCategorizationResult | None" = None


@dataclass(frozen=True)
class CardCategorizedTransaction:
    transaction_key: str
    issuer_name: str
    statement_key: str
    cardholder_name: str | None
    booking_date: date | None
    transaction_date: date | None
    description: str
    raw_description: str
    amount: Decimal
    signed_amount: Decimal
    currency: str | None
    row_type: str
    canonical_merchant: str
    payment_type: str
    category: str
    subcategory: str
    category_confidence: Decimal
    categorization_source: str
    categorization_reason: str
    eligible_for_categorization: bool
    excluded_from_normal_spending: bool
    needs_review: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "transaction_key": self.transaction_key,
            "issuer": self.issuer_name,
            "statement_key": self.statement_key,
            "cardholder_name": self.cardholder_name or "",
            "booking_date": self.booking_date.isoformat() if self.booking_date else "",
            "transaction_date": self.transaction_date.isoformat() if self.transaction_date else "",
            "description": self.description,
            "raw_description": self.raw_description,
            "amount": f"{self.amount:.2f}",
            "signed_amount": f"{self.signed_amount:.2f}",
            "currency": self.currency or "",
            "row_type": self.row_type,
            "canonical_merchant": self.canonical_merchant,
            "payment_type": self.payment_type,
            "category": self.category,
            "subcategory": self.subcategory,
            "category_confidence": f"{self.category_confidence:.2f}",
            "categorization_source": self.categorization_source,
            "categorization_reason": self.categorization_reason,
            "eligible_for_categorization": self.eligible_for_categorization,
            "excluded_from_normal_spending": self.excluded_from_normal_spending,
            "needs_review": self.needs_review,
        }


@dataclass(frozen=True)
class CardCategorizationResult:
    assignments: tuple[CardCategorizedTransaction, ...]
    database_path: Path

    def source_summary_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for assignment in self.assignments:
            counts[assignment.categorization_source] = counts.get(assignment.categorization_source, 0) + 1
        return counts

    def eligible_row_count(self) -> int:
        return sum(1 for assignment in self.assignments if assignment.eligible_for_categorization)

    def excluded_row_count(self) -> int:
        return sum(1 for assignment in self.assignments if not assignment.eligible_for_categorization)

    def uncategorized_row_count(self) -> int:
        return sum(
            1
            for assignment in self.assignments
            if assignment.eligible_for_categorization and assignment.category == "Other" and assignment.subcategory == "Uncategorized"
        )
