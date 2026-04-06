from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from finance_mvp.localization import financial_role_label, planning_role_label, semantic_source_label


@dataclass(frozen=True)
class BatchFileSet:
    batch_date: str
    csv_path: Path | None = None
    pdf_path: Path | None = None
    issues: tuple[str, ...] = ()

    @property
    def is_valid(self) -> bool:
        return self.csv_path is not None and self.pdf_path is not None and not self.issues


@dataclass(frozen=True)
class BatchDiscoveryEntry:
    name: str
    path: Path
    matched: bool
    reason: str
    batch_date: str | None = None
    extension: str | None = None


@dataclass(frozen=True)
class BatchDiscoverySnapshot:
    bank_root: Path
    resolved_bank_root: Path
    entries: tuple[BatchDiscoveryEntry, ...]
    batches: tuple[BatchFileSet, ...]

    @property
    def matched_entries(self) -> tuple[BatchDiscoveryEntry, ...]:
        return tuple(entry for entry in self.entries if entry.matched)

    @property
    def ignored_entries(self) -> tuple[BatchDiscoveryEntry, ...]:
        return tuple(entry for entry in self.entries if not entry.matched)

    @property
    def valid_batches(self) -> tuple[BatchFileSet, ...]:
        return tuple(batch for batch in self.batches if batch.is_valid)

    @property
    def latest_valid_batch(self) -> BatchFileSet | None:
        return self.valid_batches[0] if self.valid_batches else None


@dataclass(frozen=True)
class StatementMetadata:
    account_number: str | None
    iban: str | None
    period_from: date | None
    period_until: date | None
    opening_balance: Decimal | None
    closing_balance: Decimal | None
    currency: str | None
    transaction_count: int | None


@dataclass(frozen=True)
class Transaction:
    source_row_number: int
    trade_date: date | None
    trade_time: str | None
    booking_date: date | None
    value_date: date | None
    currency: str | None
    debit: Decimal
    credit: Decimal
    individual_amount: Decimal | None
    running_balance: Decimal | None
    transaction_number: str | None
    description_1: str
    description_2: str
    description_3: str
    footnotes: str


@dataclass(frozen=True)
class NormalizedTransaction:
    source_row_number: int
    booking_date: date | None
    value_date: date | None
    trade_date: date | None
    raw_description: str
    counterparty_guess: str
    debit: Decimal
    credit: Decimal
    signed_amount: Decimal
    running_balance: Decimal | None
    row_type: str
    transaction_number: str | None
    excluded_from_analytics: bool
    original_order_index: int

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for key in ("booking_date", "value_date", "trade_date"):
            payload[key] = payload[key].isoformat() if payload[key] else ""
        for key in ("debit", "credit", "signed_amount", "running_balance"):
            value = payload[key]
            payload[key] = "" if value is None else f"{value:.2f}"
        return payload


@dataclass(frozen=True)
class ReconciliationRow:
    transaction: NormalizedTransaction
    expected_balance: Decimal | None
    reconciliation_difference: Decimal | None
    reconciliation_status: str

    def to_dict(self) -> dict[str, Any]:
        data = self.transaction.to_dict()
        data["expected_balance"] = "" if self.expected_balance is None else f"{self.expected_balance:.2f}"
        data["reconciliation_difference"] = (
            "" if self.reconciliation_difference is None else f"{self.reconciliation_difference:.2f}"
        )
        data["reconciliation_status"] = self.reconciliation_status
        return data


@dataclass(frozen=True)
class Anomaly:
    category: str
    severity: str
    source_row_number: int | None
    transaction_number: str | None
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PdfAuditData:
    page_count: int
    created_on: date | None
    current_balance: Decimal | None
    iban: str | None
    visible_balances: tuple[Decimal, ...] = ()
    opening_balance_row_amount: Decimal | None = None
    opening_balance_row_label: str | None = None
    period_months: tuple[str, ...] = ()


@dataclass(frozen=True)
class DocumentComparison:
    csv_period_from: date | None
    csv_period_until: date | None
    pdf_created_on: date | None
    csv_closing_balance: Decimal | None
    pdf_current_balance: Decimal | None
    csv_opening_balance: Decimal | None
    pdf_opening_balance_row_amount: Decimal | None
    csv_transaction_count: int | None
    normalized_transaction_count: int
    opening_balance_row_count: int
    running_balances_missing_in_pdf: tuple[str, ...] = ()
    balances_seen_in_pdf_not_in_csv: tuple[str, ...] = ()
    iban_match: bool | None = None
    closing_balance_match: bool | None = None
    opening_balance_match: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key in ("csv_period_from", "csv_period_until", "pdf_created_on"):
            value = data[key]
            data[key] = value.isoformat() if value else None
        for key in (
            "csv_closing_balance",
            "pdf_current_balance",
            "csv_opening_balance",
            "pdf_opening_balance_row_amount",
        ):
            value = data[key]
            data[key] = None if value is None else f"{value:.2f}"
        return data


@dataclass(frozen=True)
class AuditSummary:
    batch_date: str
    selected_csv: Path
    selected_pdf: Path
    metadata: StatementMetadata
    pdf_audit: PdfAuditData
    document_comparison: DocumentComparison
    anomaly_count: int
    reconciliation_failures: int
    valid_running_balances: int
    total_transactions: int

    def to_lines(self) -> list[str]:
        metadata = self.metadata
        comparison = self.document_comparison
        lines = [
            f"Lote: {self.batch_date}",
            f"CSV: {self.selected_csv}",
            f"PDF: {self.selected_pdf}",
            "",
            "Metadados do extrato",
            f"  Período: {metadata.period_from or 'N/D'} até {metadata.period_until or 'N/D'}",
            f"  Moeda: {metadata.currency or 'N/D'}",
            f"  Conta: {metadata.account_number or 'N/D'}",
            f"  IBAN: {metadata.iban or 'N/D'}",
            f"  Saldo inicial: {metadata.opening_balance if metadata.opening_balance is not None else 'N/D'}",
            f"  Saldo final: {metadata.closing_balance if metadata.closing_balance is not None else 'N/D'}",
            f"  N.º de transações no CSV: {metadata.transaction_count if metadata.transaction_count is not None else 'N/D'}",
            "",
            "Reconciliação",
            f"  Total de linhas normalizadas: {self.total_transactions}",
            f"  Saldos correntes validados: {self.valid_running_balances}",
            f"  Falhas no saldo corrente: {self.reconciliation_failures}",
            f"  Anomalias: {self.anomaly_count}",
            "",
            "Comparação CSV/PDF",
            f"  PDF criado em: {self.pdf_audit.created_on or 'N/D'}",
            f"  Saldo atual no PDF: {self.pdf_audit.current_balance if self.pdf_audit.current_balance is not None else 'N/D'}",
            f"  IBAN coincide: {comparison.iban_match}",
            f"  Saldo final coincide: {comparison.closing_balance_match}",
            f"  Saldo inicial coincide: {comparison.opening_balance_match}",
            f"  Saldos em falta no PDF: {len(comparison.running_balances_missing_in_pdf)}",
            f"  Saldos extra vistos no PDF: {len(comparison.balances_seen_in_pdf_not_in_csv)}",
        ]
        return lines


@dataclass(frozen=True)
class ProcessingResult:
    batch: BatchFileSet
    metadata: StatementMetadata
    transactions: tuple[NormalizedTransaction, ...]
    reconciliation_rows: tuple[ReconciliationRow, ...]
    anomalies: tuple[Anomaly, ...]
    pdf_audit: PdfAuditData
    document_comparison: DocumentComparison
    audit_summary: AuditSummary
    output_directory: Path
    categorization_result: "CategorizationResult | None" = None
    historical_import_result: "HistoricalImportResult | None" = None


@dataclass(frozen=True)
class CategoryDefinition:
    category: str
    subcategory: str = ""
    is_active: bool = True


@dataclass(frozen=True)
class MerchantNormalizationResult:
    canonical_merchant: str
    payment_type: str


@dataclass(frozen=True)
class RuleCondition:
    field_name: str
    operator: str
    value: str = ""
    value_min: Decimal | None = None
    value_max: Decimal | None = None


@dataclass(frozen=True)
class CategoryRule:
    rule_id: int | None
    priority: int
    category: str
    subcategory: str
    match_type: str
    pattern: str
    payment_type: str | None = None
    amount_min: Decimal | None = None
    amount_max: Decimal | None = None
    recurring_only: bool = False
    confidence: Decimal = Decimal("0.80")
    is_active: bool = True
    source: str = "local"
    conditions: tuple[RuleCondition, ...] = ()
    name: str = ""


@dataclass(frozen=True)
class WebEnrichmentResult:
    lookup_key: str
    canonical_merchant: str
    payment_type: str
    category: str
    subcategory: str
    confidence: Decimal
    provider_name: str
    source: str = "web_enrichment"
    inferred_website: str = ""
    inferred_business_type: str = ""


@dataclass(frozen=True)
class WebCategorizationSuggestion:
    suggestion_id: int | None
    source_domain: str
    transaction_key: str
    batch_reference: str
    description: str
    raw_description: str
    normalized_description: str
    amount: Decimal
    row_type: str
    payment_type: str
    current_category: str
    current_subcategory: str
    current_category_source: str
    current_confidence: Decimal
    lookup_key: str
    suggested_merchant: str
    suggested_category: str
    suggested_subcategory: str
    confidence_score: Decimal
    confidence_reason: str
    evidence_summary: str
    source_provider: str
    review_status: str = "pending"
    review_decision: str = ""
    review_note: str = ""
    created_at: str | None = None
    reviewed_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "suggestion_id": "" if self.suggestion_id is None else self.suggestion_id,
            "source_domain": self.source_domain,
            "transaction_id": self.transaction_key,
            "batch_reference": self.batch_reference,
            "description": self.description,
            "raw_description": self.raw_description,
            "normalized_description": self.normalized_description,
            "amount": f"{self.amount:.2f}",
            "row_type": self.row_type,
            "payment_type": self.payment_type,
            "current_category": self.current_category,
            "current_subcategory": self.current_subcategory,
            "current_category_source": self.current_category_source,
            "current_confidence": f"{self.current_confidence:.2f}",
            "lookup_key": self.lookup_key,
            "suggested_merchant": self.suggested_merchant,
            "suggested_category": self.suggested_category,
            "suggested_subcategory": self.suggested_subcategory,
            "confidence_score": f"{self.confidence_score:.2f}",
            "confidence_reason": self.confidence_reason,
            "evidence_summary": self.evidence_summary,
            "source_provider": self.source_provider,
            "review_status": self.review_status,
            "review_decision": self.review_decision,
            "review_note": self.review_note,
            "created_at": self.created_at or "",
            "reviewed_at": self.reviewed_at or "",
        }


@dataclass(frozen=True)
class MerchantCategoryMapping:
    canonical_merchant: str
    default_category: str
    default_subcategory: str = ""
    mapping_source: str = "local"
    enabled: bool = True
    last_used: str | None = None
    last_updated: str | None = None
    linked_rule_count: int = 0


@dataclass(frozen=True)
class CategorizedTransaction:
    source_row_number: int
    booking_date: date | None
    value_date: date | None
    raw_description: str
    transaction_number: str | None
    signed_amount: Decimal
    canonical_merchant: str
    payment_type: str
    category: str
    subcategory: str
    category_confidence: Decimal
    category_source: str
    source_detail: str
    rule_id: int | None
    rule_name: str
    user_override: bool
    needs_review: bool
    is_recurring_candidate: bool
    excluded_from_categorization: bool
    transaction_key: str
    enrichment_status: str = "not_applicable"
    enrichment_source: str = ""
    enrichment_confidence: Decimal | None = None
    inferred_website: str = ""
    inferred_business_type: str = ""
    _enrichment_rows_checked: int = 0
    _cached_lookup_hits: int = 0
    _fresh_lookup_attempted: int = 0
    _successful_lookup_count: int = 0
    _failed_lookup_count: int = 0

    @property
    def confidence(self) -> Decimal:
        return self.category_confidence

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_row_number": self.source_row_number,
            "booking_date": self.booking_date.isoformat() if self.booking_date else "",
            "value_date": self.value_date.isoformat() if self.value_date else "",
            "raw_description": self.raw_description,
            "transaction_number": self.transaction_number or "",
            "signed_amount": f"{self.signed_amount:.2f}",
            "canonical_merchant": self.canonical_merchant,
            "payment_type": self.payment_type,
            "category": self.category,
            "subcategory": self.subcategory,
            "confidence": f"{self.category_confidence:.2f}",
            "category_confidence": f"{self.category_confidence:.2f}",
            "category_source": self.category_source,
            "source_detail": self.source_detail,
            "rule_id": "" if self.rule_id is None else self.rule_id,
            "rule_name": self.rule_name,
            "user_override": self.user_override,
            "needs_review": self.needs_review,
            "is_recurring_candidate": self.is_recurring_candidate,
            "excluded_from_categorization": self.excluded_from_categorization,
            "enrichment_status": self.enrichment_status,
            "enrichment_source": self.enrichment_source,
            "enrichment_confidence": (
                "" if self.enrichment_confidence is None else f"{self.enrichment_confidence:.2f}"
            ),
            "inferred_website": self.inferred_website,
            "inferred_business_type": self.inferred_business_type,
            "transaction_key": self.transaction_key,
        }


@dataclass(frozen=True)
class WebEnrichmentRunSummary:
    rows_checked: int = 0
    cached_hits: int = 0
    fresh_lookups_attempted: int = 0
    successful_enrichments: int = 0
    failed_lookups: int = 0


@dataclass(frozen=True)
class CategorizationResult:
    assignments: tuple[CategorizedTransaction, ...]
    database_path: Path
    skipped: bool = False
    skip_reason: str | None = None
    cache_hits: int = 0
    enrichment_hits: int = 0
    enrichment_run_summary: WebEnrichmentRunSummary = WebEnrichmentRunSummary()

    def source_summary_counts(self) -> dict[str, int]:
        summary = {
            "manual_override": 0,
            "local_rule": 0,
            "merchant_mapping": 0,
            "web_enrichment": 0,
            "heuristic": 0,
            "uncategorized": 0,
        }
        for assignment in self.assignments:
            if assignment.category_source in summary:
                summary[assignment.category_source] += 1
        return summary

    def summary_lines(self) -> list[str]:
        if self.skipped:
            return [
                "Categorização",
                f"  Ignorada: {self.skip_reason or 'motivo desconhecido'}",
            ]
        uncategorized = sum(1 for item in self.assignments if item.needs_review)
        manual = sum(1 for item in self.assignments if item.user_override)
        recurring = sum(1 for item in self.assignments if item.is_recurring_candidate)
        source_counts = self.source_summary_counts()
        return [
            "Categorização",
            f"  Base de dados: {self.database_path}",
            f"  Transações categorizadas: {len(self.assignments)}",
            f"  Requer revisão: {uncategorized}",
            f"  Overrides manuais: {manual}",
            f"  Candidatos recorrentes: {recurring}",
            f"  Contagem de origem manual_override: {source_counts['manual_override']}",
            f"  Contagem de origem local_rule: {source_counts['local_rule']}",
            f"  Contagem de origem merchant_mapping: {source_counts['merchant_mapping']}",
            f"  Contagem de origem web_enrichment: {source_counts['web_enrichment']}",
            f"  Contagem de origem heuristic: {source_counts['heuristic']}",
            f"  Contagem de origem uncategorized: {source_counts['uncategorized']}",
            f"  Hits de cache do enriquecimento web: {self.cache_hits}",
            f"  Consultas de enriquecimento web usadas: {self.enrichment_hits}",
        ]


@dataclass(frozen=True)
class HistoricalAccount:
    account_id: int
    account_key: str
    identity_source: str
    iban: str | None = None
    account_number: str | None = None
    account_owner_marker: str | None = None
    currency: str | None = None

    @property
    def display_name(self) -> str:
        if self.iban:
            return self.iban
        if self.account_number:
            return self.account_number
        if self.account_owner_marker:
            return self.account_owner_marker
        return self.account_key


@dataclass(frozen=True)
class ImportOverlapSummary:
    overlap_exists: bool
    overlap_type: str
    overlapping_batch_dates: tuple[str, ...] = ()
    duplicate_rows_detected: int = 0
    looks_like_continuation: bool = False
    possible_gap: bool = False
    gap_days: int | None = None
    has_prior_history: bool = False
    full_duplicate_batch: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "overlap_exists": self.overlap_exists,
            "overlap_type": self.overlap_type,
            "overlapping_batch_dates": list(self.overlapping_batch_dates),
            "duplicate_rows_detected": self.duplicate_rows_detected,
            "looks_like_continuation": self.looks_like_continuation,
            "possible_gap": self.possible_gap,
            "gap_days": self.gap_days,
            "has_prior_history": self.has_prior_history,
            "full_duplicate_batch": self.full_duplicate_batch,
        }


@dataclass(frozen=True)
class HistoricalImportResult:
    account: HistoricalAccount
    batch_id: int
    processing_status: str
    batch_date: str
    total_rows: int
    inserted_transactions: int
    duplicate_transactions: int
    historical_transaction_count: int
    overlap_summary: ImportOverlapSummary
    csv_path: Path
    pdf_path: Path
    period_start: date | None = None
    period_end: date | None = None
    imported_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "account": {
                "account_id": self.account.account_id,
                "account_key": self.account.account_key,
                "display_name": self.account.display_name,
                "identity_source": self.account.identity_source,
                "iban": self.account.iban,
                "account_number": self.account.account_number,
                "account_owner_marker": self.account.account_owner_marker,
                "currency": self.account.currency,
            },
            "batch_id": self.batch_id,
            "processing_status": self.processing_status,
            "batch_date": self.batch_date,
            "csv_path": str(self.csv_path),
            "pdf_path": str(self.pdf_path),
            "period_start": self.period_start.isoformat() if self.period_start else None,
            "period_end": self.period_end.isoformat() if self.period_end else None,
            "imported_at": self.imported_at,
            "total_rows": self.total_rows,
            "inserted_transactions": self.inserted_transactions,
            "duplicate_transactions": self.duplicate_transactions,
            "historical_transaction_count": self.historical_transaction_count,
            "overlap_summary": self.overlap_summary.to_dict(),
        }

    def summary_lines(self) -> list[str]:
        overlap = self.overlap_summary
        return [
            "Razão histórico",
            f"  Conta: {self.account.display_name}",
            f"  Origem da identidade: {self.account.identity_source}",
            f"  Estado do lote: {self.processing_status}",
            f"  Total de linhas do lote: {self.total_rows}",
            f"  Transações históricas inseridas: {self.inserted_transactions}",
            f"  Linhas duplicadas ignoradas: {self.duplicate_transactions}",
            f"  Linhas históricas da conta: {self.historical_transaction_count}",
            f"  Estado de sobreposição: {overlap.overlap_type}",
            f"  Parece continuação: {overlap.looks_like_continuation}",
            f"  Possível lacuna: {overlap.possible_gap}",
        ]


@dataclass(frozen=True)
class FinancialSemanticsRecord:
    historical_transaction_id: int
    account_id: int
    source_row_number: int
    booking_date: date | None
    value_date: date | None
    trade_date: date | None
    raw_description: str
    signed_amount: Decimal
    category: str | None
    subcategory: str | None
    canonical_merchant: str | None
    payment_type: str | None
    financial_role: str
    planning_role: str
    semantic_source: str
    semantic_reason: str
    semantic_detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "historical_transaction_id": self.historical_transaction_id,
            "account_id": self.account_id,
            "source_row_number": self.source_row_number,
            "booking_date": self.booking_date.isoformat() if self.booking_date else None,
            "value_date": self.value_date.isoformat() if self.value_date else None,
            "trade_date": self.trade_date.isoformat() if self.trade_date else None,
            "raw_description": self.raw_description,
            "signed_amount": f"{self.signed_amount:.2f}",
            "category": self.category,
            "subcategory": self.subcategory,
            "canonical_merchant": self.canonical_merchant,
            "payment_type": self.payment_type,
            "financial_role": self.financial_role,
            "financial_role_label": financial_role_label(self.financial_role),
            "planning_role": self.planning_role,
            "planning_role_label": planning_role_label(self.planning_role),
            "semantic_source": self.semantic_source,
            "semantic_source_label": semantic_source_label(self.semantic_source),
            "semantic_reason": self.semantic_reason,
            "semantic_detail": self.semantic_detail,
        }


@dataclass(frozen=True)
class MonthlyAccountSummary:
    month: str
    account_id: int
    account_display: str
    currency: str | None
    total_income: Decimal
    total_expense: Decimal
    total_transfers: Decimal
    total_credit_card_payments: Decimal
    total_investments: Decimal
    total_fees: Decimal
    total_taxes: Decimal
    total_cash_withdrawals: Decimal
    total_refunds: Decimal
    net_operating_cashflow: Decimal
    transaction_count: int
    top_categories: tuple[tuple[str, Decimal], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "account_id": self.account_id,
            "account_display": self.account_display,
            "currency": self.currency,
            "total_income": f"{self.total_income:.2f}",
            "total_expense": f"{self.total_expense:.2f}",
            "total_transfers": f"{self.total_transfers:.2f}",
            "total_credit_card_payments": f"{self.total_credit_card_payments:.2f}",
            "total_investments": f"{self.total_investments:.2f}",
            "total_fees": f"{self.total_fees:.2f}",
            "total_taxes": f"{self.total_taxes:.2f}",
            "total_cash_withdrawals": f"{self.total_cash_withdrawals:.2f}",
            "total_refunds": f"{self.total_refunds:.2f}",
            "net_operating_cashflow": f"{self.net_operating_cashflow:.2f}",
            "transaction_count": self.transaction_count,
            "top_categories": [
                {"category": category, "amount": f"{amount:.2f}"}
                for category, amount in self.top_categories
            ],
        }
