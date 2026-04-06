from __future__ import annotations

from pathlib import Path

from finance_mvp.categorization.services import CategorizationOptions, categorize_reconciled_transactions
from finance_mvp.categorization.web_enrichment import OptionalWebMerchantEnricher, build_default_web_enricher
from finance_mvp.domain.models import AuditSummary, BatchDiscoverySnapshot, BatchFileSet, ProcessingResult
from finance_mvp.historical.service import persist_historical_ledger
from finance_mvp.parser.batch_discovery import select_latest_valid_batch
from finance_mvp.parser.csv_parser import parse_csv_statement
from finance_mvp.parser.pdf_parser import parse_pdf_audit
from finance_mvp.reconciliation.engine import normalize_transactions, reconcile_transactions
from finance_mvp.reporting.writers import write_processing_outputs
from finance_mvp.services.batch_discovery_service import get_batch_discovery_snapshot
from finance_mvp.validation.document_compare import compare_csv_and_pdf


def get_available_batches(bank_root: Path) -> tuple[BatchFileSet, ...]:
    return get_batch_discovery_snapshot(bank_root).batches


def get_discovery_snapshot(bank_root: Path) -> BatchDiscoverySnapshot:
    return get_batch_discovery_snapshot(bank_root)


def process_latest_batch(bank_root: Path) -> ProcessingResult:
    return process_batch(select_latest_valid_batch(bank_root), bank_root)


def process_batch(
    batch: BatchFileSet,
    bank_root: Path,
    *,
    allow_live_web_enrichment: bool = False,
    web_enricher: OptionalWebMerchantEnricher | None = None,
    allow_live_web_review_lookup: bool | None = None,
    review_web_enricher: OptionalWebMerchantEnricher | None = None,
) -> ProcessingResult:
    from finance_mvp.categorization.web_review import run_automatic_bank_review_pipeline

    if not batch.is_valid or batch.csv_path is None or batch.pdf_path is None:
        raise ValueError(f"Cannot process invalid batch {batch.batch_date}: {', '.join(batch.issues)}")

    metadata, raw_transactions = parse_csv_statement(batch.csv_path)
    normalized_transactions = normalize_transactions(raw_transactions)
    reconciliation_rows, anomalies = reconcile_transactions(metadata, normalized_transactions)
    pdf_audit = parse_pdf_audit(batch.pdf_path)
    document_comparison = compare_csv_and_pdf(metadata, normalized_transactions, pdf_audit)
    output_directory = bank_root / "output" / batch.batch_date
    audit_summary = AuditSummary(
        batch_date=batch.batch_date,
        selected_csv=batch.csv_path,
        selected_pdf=batch.pdf_path,
        metadata=metadata,
        pdf_audit=pdf_audit,
        document_comparison=document_comparison,
        anomaly_count=len(anomalies),
        reconciliation_failures=sum(1 for row in reconciliation_rows if row.reconciliation_status == "mismatch"),
        valid_running_balances=sum(1 for row in reconciliation_rows if row.reconciliation_status == "matched"),
        total_transactions=len(normalized_transactions),
    )
    result = ProcessingResult(
        batch=batch,
        metadata=metadata,
        transactions=normalized_transactions,
        reconciliation_rows=reconciliation_rows,
        anomalies=anomalies,
        pdf_audit=pdf_audit,
        document_comparison=document_comparison,
        audit_summary=audit_summary,
        output_directory=output_directory,
    )
    active_web_enricher = web_enricher or build_default_web_enricher()
    categorization_result = categorize_reconciled_transactions(
        result,
        bank_root,
        web_enricher=active_web_enricher,
        options=CategorizationOptions(
            allow_cached_web_enrichment=True,
            allow_live_web_enrichment=allow_live_web_enrichment,
        ),
    )
    result = ProcessingResult(
        batch=result.batch,
        metadata=result.metadata,
        transactions=result.transactions,
        reconciliation_rows=result.reconciliation_rows,
        anomalies=result.anomalies,
        pdf_audit=result.pdf_audit,
        document_comparison=result.document_comparison,
        audit_summary=result.audit_summary,
        output_directory=result.output_directory,
        categorization_result=categorization_result,
    )
    historical_import_result = persist_historical_ledger(result, bank_root)
    result = ProcessingResult(
        batch=result.batch,
        metadata=result.metadata,
        transactions=result.transactions,
        reconciliation_rows=result.reconciliation_rows,
        anomalies=result.anomalies,
        pdf_audit=result.pdf_audit,
        document_comparison=result.document_comparison,
        audit_summary=result.audit_summary,
        output_directory=result.output_directory,
        categorization_result=result.categorization_result,
        historical_import_result=historical_import_result,
    )
    write_processing_outputs(result)
    active_review_enricher = review_web_enricher or active_web_enricher
    if allow_live_web_review_lookup is None:
        allow_live_web_review_lookup = active_review_enricher.lookup_client is not None and (
            review_web_enricher is not None or allow_live_web_enrichment
        )
    run_automatic_bank_review_pipeline(
        bank_root,
        result,
        web_enricher=active_review_enricher,
        allow_live_lookup=allow_live_web_review_lookup,
    )
    return result
