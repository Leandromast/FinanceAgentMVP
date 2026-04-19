from __future__ import annotations

import csv
import hashlib
import json
import re
from datetime import date
from pathlib import Path

from finance_mvp.domain.models import (
    FinancialSemanticsRecord,
    HistoricalAccount,
    HistoricalImportResult,
    ImportOverlapSummary,
    MonthlyAccountSummary,
    ProcessingResult,
)
from finance_mvp.historical.repository import HistoricalLedgerRepository
from finance_mvp.historical.semantics import (
    FINANCIAL_ROLES,
    classify_historical_transaction,
    manual_override_planning_role,
    summarize_monthly_account,
)
from finance_mvp.reporting.semantic_suspects import (
    build_semantic_review_candidates_template_rows,
    build_semantic_review_candidate_rows,
    build_semantic_suspect_rows,
    write_semantic_review_candidates_template_csv,
    write_semantic_review_candidates_csv,
    write_semantic_suspects_csv,
)
from finance_mvp.reporting.semantic_override_impact import (
    build_semantic_override_impact_payload,
    write_semantic_override_impact_csv,
    write_semantic_override_impact_markdown,
)
from finance_mvp.reporting.monthly_financial_view import (
    build_monthly_financial_view_rows,
    write_monthly_financial_view_json,
)
from finance_mvp.reporting.validation_workbook import export_financial_validation_workbook

LEGACY_FINGERPRINT_VERSION = "v1"
STABLE_FINGERPRINT_VERSION = "v2"


def persist_historical_ledger(result: ProcessingResult, bank_root: Path) -> HistoricalImportResult:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    account = _resolve_account(repository, result)
    diagnostics_dir = bank_root.parent / "diagnostics"
    maintenance = _backfill_stable_fingerprints_and_repair_duplicates(
        repository,
        account.account_id,
        account.account_key,
    )
    _write_fingerprint_migration_report(diagnostics_dir, account, repository, maintenance)
    _write_deduplication_repair_report(diagnostics_dir, account, repository, maintenance)
    csv_path = _path_text(result.batch.csv_path)
    pdf_path = _path_text(result.batch.pdf_path)
    existing_batch = repository.fetch_batch(
        batch_date=result.batch.batch_date,
        csv_path=csv_path,
        pdf_path=pdf_path,
    )
    existing_batch_id = int(existing_batch["import_batch_id"]) if existing_batch is not None else None
    prior_batches = repository.fetch_account_batches(account.account_id, exclude_batch_id=existing_batch_id)
    overlap = _analyze_overlap(result, prior_batches)
    processing_status = _processing_status(result)
    batch_id, imported_at = repository.upsert_import_batch(
        batch_date=result.batch.batch_date,
        csv_path=csv_path,
        pdf_path=pdf_path,
        period_start=_date_text(result.metadata.period_from),
        period_end=_date_text(result.metadata.period_until),
        account_id=account.account_id,
        processing_status=processing_status,
        row_count=len(result.transactions),
        inserted_transaction_count=0,
        duplicate_transaction_count=0,
        overlap_warning=overlap.overlap_exists or overlap.possible_gap,
        overlap_status=overlap.overlap_type,
        overlap_summary=overlap.to_dict(),
    )

    transaction_key_by_row = _categorization_keys_by_row(result)
    existing_links = repository.fetch_batch_links(batch_id)
    if processing_status == "reconciliation_succeeded":
        categorization_by_row = _categorization_lookup(result)
        for reconciliation_row in result.reconciliation_rows:
            transaction = reconciliation_row.transaction
            categorization = categorization_by_row.get(transaction.source_row_number)
            categorization_transaction_key = transaction_key_by_row.get(transaction.source_row_number)
            fingerprint = build_transaction_fingerprint(account, transaction, categorization)
            existing_link = existing_links.get(transaction.source_row_number)
            fingerprint_row = repository.fetch_fingerprint(
                account.account_id,
                fingerprint,
                preferred_versions=(STABLE_FINGERPRINT_VERSION, LEGACY_FINGERPRINT_VERSION),
            )
            existing_link_transaction_id = None
            if existing_link is not None and existing_link["historical_transaction_id"]:
                existing_link_transaction_id = int(existing_link["historical_transaction_id"])
            if existing_link is not None and existing_link["fingerprint"] == fingerprint and existing_link["historical_transaction_id"]:
                _upsert_historical_row(
                    repository=repository,
                    result=result,
                    account=account,
                    batch_id=batch_id,
                    reconciliation_row=reconciliation_row,
                    fingerprint=fingerprint,
                    historical_transaction_id=int(existing_link["historical_transaction_id"]),
                    categorization_transaction_key=categorization_transaction_key,
                )
                continue

            if (
                existing_link_transaction_id is not None
                and fingerprint_row is not None
                and int(fingerprint_row["historical_transaction_id"]) == existing_link_transaction_id
            ):
                _upsert_historical_row(
                    repository=repository,
                    result=result,
                    account=account,
                    batch_id=batch_id,
                    reconciliation_row=reconciliation_row,
                    fingerprint=fingerprint,
                    historical_transaction_id=existing_link_transaction_id,
                    categorization_transaction_key=categorization_transaction_key,
                )
                repository.upsert_batch_transaction_link(
                    import_batch_id=batch_id,
                    source_row_number=transaction.source_row_number,
                    transaction_number=transaction.transaction_number,
                    fingerprint=fingerprint,
                    historical_transaction_id=existing_link_transaction_id,
                    categorization_transaction_key=categorization_transaction_key,
                    link_status=str(existing_link["link_status"]),
                    duplicate_reason=existing_link["duplicate_reason"],
                )
                continue

            if fingerprint_row is not None:
                repository.upsert_batch_transaction_link(
                    import_batch_id=batch_id,
                    source_row_number=transaction.source_row_number,
                    transaction_number=transaction.transaction_number,
                    fingerprint=fingerprint,
                    historical_transaction_id=int(fingerprint_row["historical_transaction_id"]),
                    categorization_transaction_key=categorization_transaction_key,
                    link_status="duplicate",
                    duplicate_reason=str(fingerprint_row["duplicate_reason"]),
                )
                continue

            historical_transaction_id = _upsert_historical_row(
                repository=repository,
                result=result,
                account=account,
                batch_id=batch_id,
                reconciliation_row=reconciliation_row,
                fingerprint=fingerprint,
                historical_transaction_id=None,
                categorization_transaction_key=categorization_transaction_key,
            )
            repository.upsert_fingerprint(
                account_id=account.account_id,
                fingerprint=fingerprint,
                historical_transaction_id=historical_transaction_id,
                duplicate_reason="fingerprint_match_existing_transaction",
                fingerprint_version=STABLE_FINGERPRINT_VERSION,
            )
            repository.upsert_batch_transaction_link(
                import_batch_id=batch_id,
                source_row_number=transaction.source_row_number,
                transaction_number=transaction.transaction_number,
                fingerprint=fingerprint,
                historical_transaction_id=historical_transaction_id,
                categorization_transaction_key=categorization_transaction_key,
                link_status="inserted",
                duplicate_reason=None,
            )
    inserted_count, duplicate_count = repository.summarize_batch_links(batch_id)
    overlap = ImportOverlapSummary(
        overlap_exists=overlap.overlap_exists or duplicate_count > 0,
        overlap_type=_final_overlap_type(overlap, len(result.transactions), duplicate_count, processing_status),
        overlapping_batch_dates=overlap.overlapping_batch_dates,
        duplicate_rows_detected=duplicate_count,
        looks_like_continuation=overlap.looks_like_continuation,
        possible_gap=overlap.possible_gap,
        gap_days=overlap.gap_days,
        has_prior_history=overlap.has_prior_history,
        full_duplicate_batch=duplicate_count == len(result.transactions) and len(result.transactions) > 0,
    )
    repository.upsert_import_batch(
        batch_date=result.batch.batch_date,
        csv_path=csv_path,
        pdf_path=pdf_path,
        period_start=_date_text(result.metadata.period_from),
        period_end=_date_text(result.metadata.period_until),
        account_id=account.account_id,
        processing_status=processing_status,
        row_count=len(result.transactions),
        inserted_transaction_count=inserted_count,
        duplicate_transaction_count=duplicate_count,
        overlap_warning=overlap.overlap_exists or overlap.possible_gap,
        overlap_status=overlap.overlap_type,
        overlap_summary=overlap.to_dict(),
    )
    _refresh_account_financial_views(repository, account)
    return HistoricalImportResult(
        account=account,
        batch_id=batch_id,
        processing_status=processing_status,
        batch_date=result.batch.batch_date,
        total_rows=len(result.transactions),
        inserted_transactions=inserted_count,
        duplicate_transactions=duplicate_count,
        historical_transaction_count=repository.count_historical_transactions(account.account_id),
        overlap_summary=overlap,
        csv_path=result.batch.csv_path or Path(csv_path),
        pdf_path=result.batch.pdf_path or Path(pdf_path),
        period_start=result.metadata.period_from,
        period_end=result.metadata.period_until,
        imported_at=imported_at,
    )


def list_import_history(bank_root: Path) -> tuple[dict[str, object], ...]:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    rows = repository.list_import_history()
    history: list[dict[str, object]] = []
    for row in rows:
        history.append(
            {
                "batch_id": int(row["import_batch_id"]),
                "account_id": int(row["account_id"]),
                "batch_date": row["batch_date"],
                "account_display": row["iban"] or row["account_number"] or row["account_key"],
                "identity_source": row["identity_source"],
                "period_start": row["period_start"],
                "period_end": row["period_end"],
                "processing_status": row["processing_status"],
                "row_count": int(row["row_count"] or 0),
                "inserted_transaction_count": int(row["inserted_transaction_count"] or 0),
                "duplicate_transaction_count": int(row["duplicate_transaction_count"] or 0),
                "overlap_status": row["overlap_status"],
                "overlap_warning": bool(row["overlap_warning"]),
                "imported_at": row["imported_at"],
            }
        )
    return tuple(history)


def refresh_historical_account_views(bank_root: Path, account_id: int) -> None:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    account = repository.fetch_account_by_id(account_id)
    if account is None:
        return
    _refresh_account_financial_views(repository, account)


def refresh_import_batch_summary(bank_root: Path, import_batch_id: int) -> None:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    _refresh_batch_summary(repository, import_batch_id)


def list_monthly_account_summaries(
    bank_root: Path,
    *,
    account_id: int | None = None,
) -> tuple[dict[str, object], ...]:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    rows = repository.list_monthly_account_summaries(account_id=account_id)
    summaries: list[dict[str, object]] = []
    for row in rows:
        account_display = row["iban"] or row["account_number"] or row["account_owner_marker"] or row["account_key"]
        summaries.append(
            {
                "month": row["month"],
                "account_id": int(row["account_id"]),
                "account_display": account_display,
                "currency": row["currency"],
                "total_income": row["total_income"],
                "total_expense": row["total_expense"],
                "total_transfers": row["total_transfers"],
                "total_credit_card_payments": row["total_credit_card_payments"],
                "total_investments": row["total_investments"],
                "total_fees": row["total_fees"],
                "total_taxes": row["total_taxes"],
                "total_cash_withdrawals": row["total_cash_withdrawals"],
                "total_refunds": row["total_refunds"],
                "net_operating_cashflow": row["net_operating_cashflow"],
                "transaction_count": int(row["transaction_count"] or 0),
                "top_categories": json.loads(row["top_categories_json"] or "[]"),
            }
        )
    return tuple(summaries)


def list_monthly_financial_view(
    bank_root: Path,
    *,
    account_id: int | None = None,
) -> tuple[dict[str, object], ...]:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    selected_account_ids: list[int]
    if account_id is not None:
        selected_account_ids = [account_id]
    else:
        import_history = repository.list_import_history()
        selected_account_ids = sorted({int(row["account_id"]) for row in import_history})

    rows: list[dict[str, object]] = []
    for current_account_id in selected_account_ids:
        account = repository.fetch_account_by_id(current_account_id)
        if account is None:
            continue
        rows.extend(
            build_monthly_financial_view_rows(
                account_id=account.account_id,
                account_display=account.display_name,
                currency=account.currency,
                historical_rows=repository.list_account_historical_transactions(account.account_id, active_only=True),
                semantics_rows=repository.list_transaction_financial_semantics(account.account_id),
            )
        )
    rows.sort(key=lambda item: (str(item["month_key"]), int(item["account_id"])))
    return tuple(rows)


def export_monthly_financial_view(
    bank_root: Path,
    output_path: Path,
    *,
    account_id: int | None = None,
) -> Path:
    rows = list(list_monthly_financial_view(bank_root, account_id=account_id))
    return write_monthly_financial_view_json(output_path, rows)


def list_financial_semantics(
    bank_root: Path,
    *,
    account_id: int,
) -> tuple[dict[str, object], ...]:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    semantics_rows = {
        int(item["historical_transaction_id"]): item
        for item in repository.list_transaction_financial_semantics(account_id)
    }
    history_rows = repository.list_account_historical_transactions(account_id, active_only=True)
    payload: list[dict[str, object]] = []
    for row in history_rows:
        semantics = semantics_rows.get(int(row["historical_transaction_id"]))
        if semantics is None:
            continue
        payload.append(
            {
                "historical_transaction_id": int(row["historical_transaction_id"]),
                "batch_date": row["first_seen_batch_date"],
                "source_row_number": int(row["source_row_number"]),
                "booking_date": row["booking_date"],
                "value_date": row["value_date"],
                "trade_date": row["trade_date"],
                "raw_description": row["raw_description"],
                "signed_amount": row["signed_amount"],
                "running_balance": row["running_balance"],
                "row_type": row["row_type"],
                "reconciliation_status": row["reconciliation_status"],
                "reconciliation_difference": row["reconciliation_difference"],
                "category": row["category"],
                "subcategory": row["subcategory"],
                "canonical_merchant": row["canonical_merchant"],
                "payment_type": row["payment_type"],
                "financial_role": semantics["financial_role"],
                "planning_role": semantics["planning_role"],
                "semantic_source": semantics["semantic_source"],
                "semantic_reason": semantics["semantic_reason"],
                "semantic_detail": semantics["semantic_detail"],
                "updated_at": semantics["updated_at"],
            }
        )
    return tuple(payload)


def set_financial_role_override(
    bank_root: Path,
    *,
    historical_transaction_id: int,
    financial_role: str,
) -> dict[str, object]:
    normalized_role = str(financial_role or "").strip()
    if normalized_role not in FINANCIAL_ROLES:
        raise ValueError(f"Unsupported financial_role override: {financial_role}")

    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    return _set_financial_role_override(
        repository,
        historical_transaction_id=historical_transaction_id,
        financial_role=normalized_role,
    )


def apply_semantic_review_csv(
    bank_root: Path,
    csv_path: Path,
) -> dict[str, object]:
    required_columns = {"transaction_id", "review_financial_role"}
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = set(reader.fieldnames or ())
        missing_columns = sorted(required_columns - fieldnames)
        if missing_columns:
            raise ValueError(
                f"Semantic review CSV is missing required columns: {', '.join(missing_columns)}"
            )

        total_rows = 0
        blank_review_rows = 0
        unchanged_rows = 0
        applied_rows = 0
        review_state_updated_rows = 0
        review_event_rows = 0
        invalid_rows: list[str] = []
        applied_transaction_ids: list[int] = []

        for row in reader:
            total_rows += 1
            transaction_id_text = str(row.get("transaction_id", "") or "").strip()
            review_financial_role = str(row.get("review_financial_role", "") or "").strip()
            current_financial_role = str(row.get("financial_role", "") or "").strip()
            review_note = str(row.get("review_note", "") or "").strip()
            if not review_financial_role:
                blank_review_rows += 1
                continue
            if not transaction_id_text.isdigit():
                invalid_rows.append(f"row {total_rows}: invalid transaction_id '{transaction_id_text}'")
                continue
            if review_financial_role not in FINANCIAL_ROLES:
                invalid_rows.append(
                    f"transaction_id {transaction_id_text}: unsupported review_financial_role '{review_financial_role}'"
                )
                continue
            transaction_id = int(transaction_id_text)
            historical_row = repository.fetch_historical_transaction(transaction_id)
            if historical_row is None:
                invalid_rows.append(f"transaction_id {transaction_id_text}: historical transaction was not found")
                continue
            account_id = int(historical_row["account_id"])
            if review_financial_role == current_financial_role:
                unchanged_rows += 1
            else:
                _set_financial_role_override(
                    repository,
                    historical_transaction_id=transaction_id,
                    financial_role=review_financial_role,
                    historical_row=historical_row,
                )
                applied_rows += 1
                applied_transaction_ids.append(transaction_id)
            review_result = repository.record_semantic_review(
                transaction_id=transaction_id,
                account_id=account_id,
                status="reviewed",
                review_financial_role=review_financial_role,
                note=review_note,
                source="semantic_review_csv",
                event_type="reviewed",
            )
            review_state_updated_rows += int(bool(review_result["state_updated"]))
            review_event_rows += int(bool(review_result["event_recorded"]))

    return {
        "csv_path": str(csv_path),
        "total_rows": total_rows,
        "blank_review_rows": blank_review_rows,
        "unchanged_rows": unchanged_rows,
        "applied_rows": applied_rows,
        "review_state_updated_rows": review_state_updated_rows,
        "review_event_rows": review_event_rows,
        "invalid_rows": invalid_rows,
        "applied_transaction_ids": applied_transaction_ids,
    }


def _set_financial_role_override(
    repository: HistoricalLedgerRepository,
    *,
    historical_transaction_id: int,
    financial_role: str,
    historical_row=None,
) -> dict[str, object]:
    normalized_role = str(financial_role or "").strip()
    if normalized_role not in FINANCIAL_ROLES:
        raise ValueError(f"Unsupported financial_role override: {financial_role}")

    historical_row = historical_row or repository.fetch_historical_transaction(historical_transaction_id)
    if historical_row is None:
        raise ValueError(f"Historical transaction {historical_transaction_id} was not found.")

    account_id = int(historical_row["account_id"])
    prior_semantics_by_id = {
        int(item["historical_transaction_id"]): item
        for item in repository.list_transaction_financial_semantics(account_id)
    }
    prior_semantics = prior_semantics_by_id.get(historical_transaction_id)
    previous_role = "" if prior_semantics is None else str(prior_semantics["financial_role"] or "").strip()
    repository.upsert_transaction_semantic_override(
        historical_transaction_id=historical_transaction_id,
        account_id=account_id,
        financial_role=normalized_role,
        semantic_source="manual_override",
        semantic_reason="manual_financial_role_override",
        semantic_detail=(
            f"Manual financial_role override applied"
            + (f" from {previous_role} to {normalized_role}" if previous_role else f" to {normalized_role}")
        ),
    )
    account = repository.fetch_account_by_id(account_id)
    if account is None:
        raise RuntimeError(f"Account {account_id} was not found for manual override refresh.")
    semantics_records, _summaries = _refresh_account_financial_views(repository, account)
    updated = next(
        item
        for item in semantics_records
        if item.historical_transaction_id == historical_transaction_id
    )
    return updated.to_dict()


def generate_financial_validation_report(
    bank_root: Path,
    output_path: Path,
    *,
    account_id: int | None = None,
) -> Path:
    return export_financial_validation_workbook(bank_root, output_path, account_id=account_id)


def export_semantic_suspects_csv(
    bank_root: Path,
    output_path: Path,
    *,
    account_id: int | None = None,
) -> Path:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    selected_account_id = account_id
    if selected_account_id is None:
        import_history = repository.list_import_history()
        selected_account_id = int(import_history[0]["account_id"]) if import_history else None

    rows: list[dict[str, str]] = []
    if selected_account_id is not None:
        account = repository.fetch_account_by_id(selected_account_id)
        if account is None:
            raise ValueError(f"Account {selected_account_id} was not found.")
        history_rows = repository.list_account_historical_transactions(selected_account_id, active_only=True)
        semantics_rows = repository.list_transaction_financial_semantics(selected_account_id)
        rows = build_semantic_suspect_rows(history_rows, semantics_rows, currency=account.currency)
    write_semantic_review_candidates_csv(
        get_semantic_review_candidates_csv_path(output_path),
        build_semantic_review_candidate_rows(rows),
    )
    return write_semantic_suspects_csv(output_path, rows)


def export_semantic_review_candidates_template_csv(
    bank_root: Path,
    output_path: Path,
    *,
    account_id: int | None = None,
) -> Path:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    selected_account_id = account_id
    if selected_account_id is None:
        import_history = repository.list_import_history()
        selected_account_id = int(import_history[0]["account_id"]) if import_history else None

    rows: list[dict[str, str]] = []
    if selected_account_id is not None:
        account = repository.fetch_account_by_id(selected_account_id)
        if account is None:
            raise ValueError(f"Account {selected_account_id} was not found.")
        history_rows = repository.list_account_historical_transactions(selected_account_id, active_only=True)
        semantics_rows = repository.list_transaction_financial_semantics(selected_account_id)
        rows = build_semantic_suspect_rows(history_rows, semantics_rows, currency=account.currency)
    return write_semantic_review_candidates_template_csv(
        output_path,
        build_semantic_review_candidates_template_rows(rows),
    )


def report_semantic_override_impact(
    bank_root: Path,
    markdown_path: Path,
    *,
    account_id: int | None = None,
) -> dict[str, object]:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    selected_account_id = account_id
    if selected_account_id is None:
        import_history = repository.list_import_history()
        selected_account_id = int(import_history[0]["account_id"]) if import_history else None

    payload = {
        "markdown_path": markdown_path,
        "csv_path": markdown_path.with_name("semantic_override_impact.csv"),
        "summary": {
            "total_manual_overrides": 0,
            "overrides_included_in_report": 0,
            "improved_suspicion_score_count": 0,
            "improved_rank_count": 0,
            "moved_out_of_manual_review_required_count": 0,
            "overrides_still_in_review_candidates_count": 0,
        },
        "impact_rows": [],
        "current_review_candidates": [],
    }
    if selected_account_id is None:
        write_semantic_override_impact_csv(payload["csv_path"], [])
        write_semantic_override_impact_markdown(
            payload["markdown_path"],
            summary=payload["summary"],
            impact_rows=[],
            current_review_candidates=[],
        )
        return payload

    account = repository.fetch_account_by_id(selected_account_id)
    if account is None:
        raise ValueError(f"Account {selected_account_id} was not found.")
    history_rows = repository.list_account_historical_transactions(selected_account_id, active_only=True)
    semantics_rows = repository.list_transaction_financial_semantics(selected_account_id)
    override_rows = repository.list_transaction_financial_semantic_overrides(selected_account_id)
    payload = build_semantic_override_impact_payload(
        account_id=selected_account_id,
        currency=account.currency,
        history_rows=history_rows,
        semantics_rows=semantics_rows,
        override_rows=override_rows,
    )
    csv_path = markdown_path.with_name("semantic_override_impact.csv")
    write_semantic_override_impact_csv(csv_path, payload["impact_rows"])
    write_semantic_override_impact_markdown(
        markdown_path,
        summary=payload["summary"],
        impact_rows=payload["impact_rows"],
        current_review_candidates=payload["current_review_candidates"],
    )
    payload["markdown_path"] = markdown_path
    payload["csv_path"] = csv_path
    return payload


def get_financial_validation_report_path(
    bank_root: Path,
    *,
    batch_date: str | None = None,
) -> Path:
    if batch_date:
        target_batch_date = batch_date
    else:
        repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
        import_history = repository.list_import_history()
        target_batch_date = str(import_history[0]["batch_date"]) if import_history else "latest_run"
    return bank_root / "output" / target_batch_date / "financial_validation_report.xlsx"


def get_monthly_financial_view_path(
    bank_root: Path,
    *,
    batch_date: str | None = None,
) -> Path:
    if batch_date:
        target_batch_date = batch_date
    else:
        repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
        import_history = repository.list_import_history()
        target_batch_date = str(import_history[0]["batch_date"]) if import_history else "latest_run"
    return bank_root / "output" / target_batch_date / "monthly_financial_view.json"


def get_semantic_suspects_csv_path(
    bank_root: Path,
    *,
    batch_date: str | None = None,
) -> Path:
    if batch_date:
        target_batch_date = batch_date
    else:
        repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
        import_history = repository.list_import_history()
        target_batch_date = str(import_history[0]["batch_date"]) if import_history else "latest_run"
    return bank_root / "output" / target_batch_date / "semantic_suspects.csv"


def get_semantic_review_candidates_csv_path(path: Path) -> Path:
    return path.with_name("semantic_review_candidates.csv")


def get_semantic_review_candidates_template_csv_path(
    bank_root: Path,
    *,
    batch_date: str | None = None,
) -> Path:
    return get_semantic_suspects_csv_path(bank_root, batch_date=batch_date).with_name("semantic_review_candidates_template.csv")


def get_semantic_override_impact_markdown_path(
    bank_root: Path,
    *,
    batch_date: str | None = None,
) -> Path:
    return get_semantic_suspects_csv_path(bank_root, batch_date=batch_date).with_name("semantic_override_impact_report.md")


def build_transaction_fingerprint(
    account: HistoricalAccount,
    transaction,
    categorization=None,
) -> str:
    merchant_basis = ""
    payment_basis = ""
    if categorization is not None:
        merchant_basis = _normalize_text(getattr(categorization, "canonical_merchant", "") or "")
        payment_basis = _normalize_text(getattr(categorization, "payment_type", "") or "")
    description_basis = merchant_basis or _normalize_description(transaction.raw_description)
    raw = "|".join(
        [
            account.account_key,
            _date_text(transaction.value_date) or "",
            _date_text(transaction.trade_date) or "",
            ""
            if transaction.value_date is not None or transaction.trade_date is not None
            else (_date_text(transaction.booking_date) or ""),
            f"{transaction.signed_amount:.2f}",
            description_basis,
            payment_basis,
            transaction.row_type,
            "" if transaction.running_balance is None else f"{transaction.running_balance:.2f}",
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _resolve_account(repository: HistoricalLedgerRepository, result: ProcessingResult) -> HistoricalAccount:
    iban = _normalize_account_value(result.metadata.iban or result.pdf_audit.iban)
    account_number = _normalize_account_value(result.metadata.account_number)
    if iban:
        account_key = f"iban:{iban}"
        identity_source = "iban"
    elif account_number:
        account_key = f"account_number:{account_number}"
        identity_source = "account_number"
    else:
        csv_name = result.batch.csv_path.name if result.batch.csv_path else result.batch.batch_date
        account_key = f"batch_scoped_fallback:{csv_name}"
        identity_source = "batch_scoped_fallback"
    return repository.upsert_account(
        account_key=account_key,
        identity_source=identity_source,
        iban=iban,
        account_number=account_number,
        account_owner_marker=None,
        currency=result.metadata.currency,
    )


def _refresh_account_financial_views(
    repository: HistoricalLedgerRepository,
    account: HistoricalAccount,
) -> tuple[tuple[FinancialSemanticsRecord, ...], tuple[MonthlyAccountSummary, ...]]:
    rows = repository.list_account_historical_transactions(account.account_id, active_only=True)
    overrides_by_transaction_id = {
        int(row["historical_transaction_id"]): row
        for row in repository.list_transaction_financial_semantic_overrides(account.account_id)
    }
    semantics_records = tuple(
        _apply_semantic_override(
            classify_historical_transaction(account.account_id, row),
            overrides_by_transaction_id.get(int(row["historical_transaction_id"])),
        )
        for row in rows
    )
    for semantics in semantics_records:
        repository.upsert_transaction_semantics(semantics)
    summaries = summarize_monthly_account(
        account,
        rows,
        {item.historical_transaction_id: item for item in semantics_records},
    )
    repository.replace_monthly_account_summaries(account_id=account.account_id, summaries=summaries)
    return semantics_records, summaries


def _apply_semantic_override(
    semantics: FinancialSemanticsRecord,
    override_row,
) -> FinancialSemanticsRecord:
    if override_row is None:
        return semantics
    overridden_role = str(override_row["financial_role"] or "").strip() or semantics.financial_role
    return FinancialSemanticsRecord(
        historical_transaction_id=semantics.historical_transaction_id,
        account_id=semantics.account_id,
        source_row_number=semantics.source_row_number,
        booking_date=semantics.booking_date,
        value_date=semantics.value_date,
        trade_date=semantics.trade_date,
        raw_description=semantics.raw_description,
        signed_amount=semantics.signed_amount,
        category=semantics.category,
        subcategory=semantics.subcategory,
        canonical_merchant=semantics.canonical_merchant,
        payment_type=semantics.payment_type,
        financial_role=overridden_role,
        planning_role=manual_override_planning_role(overridden_role, semantics.planning_role),
        semantic_source=str(override_row["semantic_source"] or "manual_override"),
        semantic_reason=str(override_row["semantic_reason"] or "manual_financial_role_override"),
        semantic_detail=str(override_row["semantic_detail"] or ""),
    )


def _analyze_overlap(result: ProcessingResult, prior_batches) -> ImportOverlapSummary:
    if not prior_batches:
        return ImportOverlapSummary(overlap_exists=False, overlap_type="first_import", has_prior_history=False)

    period_start = result.metadata.period_from
    period_end = result.metadata.period_until
    overlapping_batch_dates: list[str] = []
    previous_period_ends: list[date] = []
    next_period_starts: list[date] = []
    for batch in prior_batches:
        prior_start = _parse_date(batch["period_start"])
        prior_end = _parse_date(batch["period_end"])
        if prior_end is not None:
            previous_period_ends.append(prior_end)
        if prior_start is not None:
            next_period_starts.append(prior_start)
        if (
            period_start is not None
            and period_end is not None
            and prior_start is not None
            and prior_end is not None
            and not (period_end < prior_start or period_start > prior_end)
        ):
            overlapping_batch_dates.append(batch["batch_date"])

    latest_prior_end = max(previous_period_ends) if previous_period_ends else None
    earliest_prior_start = min(next_period_starts) if next_period_starts else None
    looks_like_continuation = False
    possible_gap = False
    gap_days: int | None = None
    if period_start is not None and latest_prior_end is not None and period_start > latest_prior_end:
        delta = (period_start - latest_prior_end).days
        looks_like_continuation = delta <= 7
        possible_gap = delta > 1
        gap_days = delta - 1 if delta > 1 else 0
    elif period_end is not None and earliest_prior_start is not None and period_end < earliest_prior_start:
        delta = (earliest_prior_start - period_end).days
        possible_gap = delta > 1
        gap_days = delta - 1 if delta > 1 else 0

    overlap_type = "date_range_overlap" if overlapping_batch_dates else "continuation_candidate"
    if possible_gap and not overlapping_batch_dates:
        overlap_type = "possible_gap"
    return ImportOverlapSummary(
        overlap_exists=bool(overlapping_batch_dates),
        overlap_type=overlap_type,
        overlapping_batch_dates=tuple(overlapping_batch_dates),
        duplicate_rows_detected=0,
        looks_like_continuation=looks_like_continuation,
        possible_gap=possible_gap,
        gap_days=gap_days,
        has_prior_history=True,
        full_duplicate_batch=False,
    )


def _upsert_historical_row(
    *,
    repository: HistoricalLedgerRepository,
    result: ProcessingResult,
    account: HistoricalAccount,
    batch_id: int,
    reconciliation_row,
    fingerprint: str,
    historical_transaction_id: int | None,
    categorization_transaction_key: str | None,
) -> int:
    categorization = _categorization_lookup(result).get(reconciliation_row.transaction.source_row_number)
    transaction = reconciliation_row.transaction
    first_seen_batch_id = batch_id
    if historical_transaction_id is not None:
        current_row = repository.fetch_historical_transaction(historical_transaction_id)
        if current_row is not None:
            first_seen_batch_id = int(current_row["first_seen_batch_id"])
    return repository.upsert_historical_transaction(
        account_id=account.account_id,
        historical_transaction_id=historical_transaction_id,
        first_seen_batch_id=first_seen_batch_id,
        fingerprint=fingerprint,
        categorization_transaction_key=categorization_transaction_key,
        source_row_number=transaction.source_row_number,
        transaction_number=transaction.transaction_number,
        booking_date=_date_text(transaction.booking_date),
        value_date=_date_text(transaction.value_date),
        trade_date=_date_text(transaction.trade_date),
        raw_description=transaction.raw_description,
        counterparty_guess=transaction.counterparty_guess,
        debit=f"{transaction.debit:.2f}",
        credit=f"{transaction.credit:.2f}",
        signed_amount=f"{transaction.signed_amount:.2f}",
        running_balance=None if transaction.running_balance is None else f"{transaction.running_balance:.2f}",
        row_type=transaction.row_type,
        reconciliation_status=reconciliation_row.reconciliation_status,
        reconciliation_difference=None
        if reconciliation_row.reconciliation_difference is None
        else f"{reconciliation_row.reconciliation_difference:.2f}",
        excluded_from_analytics=transaction.excluded_from_analytics,
        canonical_merchant=None if categorization is None else categorization.canonical_merchant,
        payment_type=None if categorization is None else categorization.payment_type,
        category=None if categorization is None else categorization.category,
        subcategory=None if categorization is None else categorization.subcategory,
        category_confidence=None if categorization is None else f"{categorization.category_confidence:.2f}",
        category_source=None if categorization is None else categorization.category_source,
    )


def _categorization_lookup(result: ProcessingResult) -> dict[int, object]:
    categorization = result.categorization_result
    if categorization is None or categorization.skipped:
        return {}
    return {assignment.source_row_number: assignment for assignment in categorization.assignments}


def _categorization_keys_by_row(result: ProcessingResult) -> dict[int, str]:
    categorization = result.categorization_result
    if categorization is None or categorization.skipped:
        return {}
    return {assignment.source_row_number: assignment.transaction_key for assignment in categorization.assignments}


def _processing_status(result: ProcessingResult) -> str:
    if any(row.reconciliation_status == "mismatch" for row in result.reconciliation_rows):
        return "reconciliation_failed"
    return "reconciliation_succeeded"


def _date_text(value: date | None) -> str | None:
    return value.isoformat() if value else None


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value)


def _normalize_account_value(value: str | None) -> str | None:
    if value is None:
        return None
    compact = "".join(value.upper().split())
    return compact or None


def _normalize_text(value: str) -> str:
    return " ".join(value.lower().split())


def _normalize_description(value: str) -> str:
    lowered = _normalize_text(value)
    without_transaction_number = re.sub(r"transaction no\.\s*[a-z0-9]+", "", lowered)
    without_costs = re.sub(r"costs:\s*[^|;]+", "", without_transaction_number)
    alphanumeric = re.sub(r"[^a-z0-9]+", " ", without_costs)
    return " ".join(alphanumeric.split())


def _path_text(value: Path | None) -> str:
    if value is None:
        return ""
    return value.as_posix()


def _final_overlap_type(
    overlap: ImportOverlapSummary,
    total_rows: int,
    duplicate_count: int,
    processing_status: str,
) -> str:
    if processing_status != "reconciliation_succeeded":
        return "reconciliation_failed"
    if total_rows > 0 and duplicate_count == total_rows:
        return "full_duplicate_batch"
    if duplicate_count > 0 and overlap.overlap_exists:
        return "partial_overlap"
    if duplicate_count > 0:
        return "duplicate_rows"
    return overlap.overlap_type


def run_historical_deduplication_maintenance(bank_root: Path) -> dict[str, object]:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    diagnostics_dir = bank_root.parent / "diagnostics"
    report: dict[str, object] = {
        "accounts": [],
        "database_path": str(repository.database_path),
    }
    connection = repository._connect()
    try:
        account_rows = connection.execute(
            "SELECT account_id, account_key, identity_source, iban, account_number, account_owner_marker, currency FROM accounts ORDER BY account_id"
        ).fetchall()
    finally:
        connection.close()
    for row in account_rows:
        account = HistoricalAccount(
            account_id=int(row["account_id"]),
            account_key=row["account_key"],
            identity_source=row["identity_source"],
            iban=row["iban"],
            account_number=row["account_number"],
            account_owner_marker=row["account_owner_marker"],
            currency=row["currency"],
        )
        maintenance = _backfill_stable_fingerprints_and_repair_duplicates(
            repository,
            account.account_id,
            account.account_key,
        )
        _write_fingerprint_migration_report(diagnostics_dir, account, repository, maintenance)
        _write_deduplication_repair_report(diagnostics_dir, account, repository, maintenance)
        report["accounts"].append(
            {
                "account_id": account.account_id,
                "account_key": account.account_key,
                "maintenance": maintenance,
            }
        )
    return report


def _backfill_stable_fingerprints_and_repair_duplicates(
    repository: HistoricalLedgerRepository,
    account_id: int,
    account_key: str,
) -> dict[str, object]:
    rows = repository.list_account_historical_transactions(account_id, active_only=True)
    groups: dict[str, list[object]] = {}
    for row in rows:
        fingerprint = build_historical_row_fingerprint(account_key, row)
        groups.setdefault(fingerprint, []).append(row)

    inserted_or_updated_aliases = 0
    duplicate_groups_detected = 0
    repaired_duplicates = 0
    repaired_batch_ids: set[int] = set()
    repaired_rows: list[dict[str, object]] = []
    for fingerprint, collision_rows in groups.items():
        ordered_rows = sorted(
            collision_rows,
            key=lambda row: (
                row["first_seen_batch_date"] or "",
                int(row["first_seen_batch_id"]),
                int(row["historical_transaction_id"]),
            ),
        )
        canonical = ordered_rows[0]
        canonical_id = int(canonical["historical_transaction_id"])
        repository.upsert_fingerprint(
            account_id=account_id,
            fingerprint=fingerprint,
            historical_transaction_id=canonical_id,
            duplicate_reason=f"stable_identity_fingerprint_v2:{canonical_id}",
            fingerprint_version=STABLE_FINGERPRINT_VERSION,
        )
        inserted_or_updated_aliases += 1
        if len(ordered_rows) == 1:
            continue

        duplicate_groups_detected += 1
        for duplicate in ordered_rows[1:]:
            duplicate_id = int(duplicate["historical_transaction_id"])
            repair_reason = f"stable_v2_duplicate_of:{canonical_id}"
            repository.record_duplicate_repair(
                account_id=account_id,
                canonical_historical_transaction_id=canonical_id,
                duplicate_historical_transaction_id=duplicate_id,
                repaired_batch_id=int(duplicate["first_seen_batch_id"]),
                fingerprint=fingerprint,
                fingerprint_version=STABLE_FINGERPRINT_VERSION,
                reason=repair_reason,
            )
            repository.reassign_fingerprints(
                from_historical_transaction_id=duplicate_id,
                to_historical_transaction_id=canonical_id,
                duplicate_reason=f"repaired_to_canonical_transaction:{canonical_id}",
            )
            batch_ids = repository.update_batch_links_for_repaired_duplicate(
                duplicate_historical_transaction_id=duplicate_id,
                canonical_historical_transaction_id=canonical_id,
                duplicate_reason=repair_reason,
            )
            repository.invalidate_historical_transaction(
                historical_transaction_id=duplicate_id,
                canonical_historical_transaction_id=canonical_id,
                reason=repair_reason,
            )
            repaired_batch_ids.update(batch_ids)
            repaired_duplicates += 1
            repaired_rows.append(
                {
                    "canonical_historical_transaction_id": canonical_id,
                    "duplicate_historical_transaction_id": duplicate_id,
                    "repaired_batch_id": int(duplicate["first_seen_batch_id"]),
                    "fingerprint": fingerprint,
                    "reason": repair_reason,
                }
            )

    for batch_id in sorted(repaired_batch_ids):
        _refresh_batch_summary(repository, batch_id)

    return {
        "active_historical_transactions": len(rows),
        "v2_aliases_upserted": inserted_or_updated_aliases,
        "duplicate_groups_detected": duplicate_groups_detected,
        "repaired_duplicates": repaired_duplicates,
        "repaired_rows": repaired_rows,
        "repaired_batch_ids": sorted(repaired_batch_ids),
    }


def build_historical_row_fingerprint(account_key: str, row) -> str:
    merchant_basis = _normalize_text(row["canonical_merchant"] or "")
    payment_basis = _normalize_text(row["payment_type"] or "")
    description_basis = merchant_basis or _normalize_description(str(row["raw_description"]))
    raw = "|".join(
        [
            account_key,
            row["value_date"] or "",
            row["trade_date"] or "",
            "" if row["value_date"] or row["trade_date"] else (row["booking_date"] or ""),
            f"{float(row['signed_amount']):.2f}",
            description_basis,
            payment_basis,
            row["row_type"] or "",
            "" if row["running_balance"] is None else f"{float(row['running_balance']):.2f}",
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _refresh_batch_summary(repository: HistoricalLedgerRepository, import_batch_id: int) -> None:
    row = repository.fetch_import_batch_by_id(import_batch_id)
    if row is None:
        return
    inserted_count, duplicate_count = repository.summarize_batch_links(import_batch_id)
    overlap_payload = json.loads(row["overlap_summary_json"] or "{}")
    overlap = ImportOverlapSummary(
        overlap_exists=bool(overlap_payload.get("overlap_exists", False)),
        overlap_type=str(overlap_payload.get("overlap_type", "not_checked")),
        overlapping_batch_dates=tuple(overlap_payload.get("overlapping_batch_dates", ())),
        duplicate_rows_detected=int(overlap_payload.get("duplicate_rows_detected", 0) or 0),
        looks_like_continuation=bool(overlap_payload.get("looks_like_continuation", False)),
        possible_gap=bool(overlap_payload.get("possible_gap", False)),
        gap_days=overlap_payload.get("gap_days"),
        has_prior_history=bool(overlap_payload.get("has_prior_history", False)),
        full_duplicate_batch=bool(overlap_payload.get("full_duplicate_batch", False)),
    )
    refreshed = ImportOverlapSummary(
        overlap_exists=overlap.overlap_exists or duplicate_count > 0,
        overlap_type=_final_overlap_type(
            overlap,
            int(row["row_count"] or 0),
            duplicate_count,
            str(row["processing_status"]),
        ),
        overlapping_batch_dates=overlap.overlapping_batch_dates,
        duplicate_rows_detected=duplicate_count,
        looks_like_continuation=overlap.looks_like_continuation,
        possible_gap=overlap.possible_gap,
        gap_days=overlap.gap_days,
        has_prior_history=overlap.has_prior_history,
        full_duplicate_batch=duplicate_count == int(row["row_count"] or 0) and int(row["row_count"] or 0) > 0,
    )
    repository.update_import_batch_counts_and_status(
        import_batch_id=import_batch_id,
        inserted_transaction_count=inserted_count,
        duplicate_transaction_count=duplicate_count,
        overlap_warning=refreshed.overlap_exists or refreshed.possible_gap,
        overlap_status=refreshed.overlap_type,
        overlap_summary=refreshed.to_dict(),
    )


def _write_fingerprint_migration_report(
    diagnostics_dir: Path,
    account: HistoricalAccount,
    repository: HistoricalLedgerRepository,
    maintenance: dict[str, object],
) -> None:
    diagnostics_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Fingerprint Migration Report",
        "",
        f"- account: `{account.display_name}`",
        f"- account_key: `{account.account_key}`",
        f"- historical transactions (active): `{repository.count_historical_transactions(account.account_id, active_only=True)}`",
        f"- historical transactions (all): `{repository.count_historical_transactions(account.account_id, active_only=False)}`",
        f"- v1 fingerprint rows: `{repository.count_fingerprint_rows(account.account_id, fingerprint_version=LEGACY_FINGERPRINT_VERSION)}`",
        f"- v2 fingerprint rows: `{repository.count_fingerprint_rows(account.account_id, fingerprint_version=STABLE_FINGERPRINT_VERSION)}`",
        f"- repair rows recorded: `{repository.count_repair_rows(account.account_id)}`",
        f"- v2 aliases upserted this run: `{maintenance['v2_aliases_upserted']}`",
        f"- duplicate groups detected this run: `{maintenance['duplicate_groups_detected']}`",
        f"- repaired overlap rows this run: `{maintenance['repaired_duplicates']}`",
        f"- repaired batches this run: `{', '.join(str(batch_id) for batch_id in maintenance['repaired_batch_ids']) or 'none'}`",
        "",
        "## Current dedupe behavior",
        "",
        f"- preferred fingerprint version: `{STABLE_FINGERPRINT_VERSION}`",
        f"- legacy fingerprint version kept readable: `{LEGACY_FINGERPRINT_VERSION}`",
        "- new imports check stable v2 fingerprints first and only coexist with legacy v1 rows for auditability",
        "- repaired duplicates are invalidated in-place and their batch links are rewritten to the canonical historical transaction",
    ]
    (diagnostics_dir / "fingerprint_migration_report.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def _write_deduplication_repair_report(
    diagnostics_dir: Path,
    account: HistoricalAccount,
    repository: HistoricalLedgerRepository,
    maintenance: dict[str, object],
) -> None:
    repaired_rows = maintenance["repaired_rows"]
    if not repaired_rows:
        return
    diagnostics_dir.mkdir(parents=True, exist_ok=True)
    batch_ids = maintenance["repaired_batch_ids"]
    batch_suffix = "_".join(str(batch_id) for batch_id in batch_ids) if batch_ids else "all"
    batch_dates: list[str] = []
    for batch_id in batch_ids:
        row = repository.fetch_import_batch_by_id(batch_id)
        if row is not None:
            batch_dates.append(str(row["batch_date"]))
    primary_date = batch_dates[-1] if batch_dates else batch_suffix
    lines = [
        f"# Deduplication Repair Report {primary_date}",
        "",
        f"- account: `{account.display_name}`",
        f"- repaired overlap rows: `{maintenance['repaired_duplicates']}`",
        f"- affected batch ids: `{', '.join(str(batch_id) for batch_id in batch_ids) or 'none'}`",
        f"- affected batch dates: `{', '.join(batch_dates) or 'none'}`",
        "",
        "## Repaired rows",
        "",
    ]
    for item in repaired_rows:
        lines.extend(
            [
                f"- canonical historical_transaction_id: `{item['canonical_historical_transaction_id']}`",
                f"- duplicate historical_transaction_id: `{item['duplicate_historical_transaction_id']}`",
                f"- repaired batch id: `{item['repaired_batch_id']}`",
                f"- stable v2 fingerprint: `{item['fingerprint']}`",
                f"- reason: `{item['reason']}`",
                "",
            ]
        )
    target = diagnostics_dir / f"deduplication_repair_{primary_date}.md"
    target.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
