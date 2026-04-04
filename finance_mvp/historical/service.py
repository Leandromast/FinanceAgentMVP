from __future__ import annotations

import hashlib
import re
from datetime import date
from pathlib import Path

from finance_mvp.domain.models import (
    HistoricalAccount,
    HistoricalImportResult,
    ImportOverlapSummary,
    ProcessingResult,
)
from finance_mvp.historical.repository import HistoricalLedgerRepository


def persist_historical_ledger(result: ProcessingResult, bank_root: Path) -> HistoricalImportResult:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    account = _resolve_account(repository, result)
    _refresh_fingerprint_aliases(repository, account.account_id, account.account_key)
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
            fingerprint_row = repository.fetch_fingerprint(account.account_id, fingerprint)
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


def _refresh_fingerprint_aliases(
    repository: HistoricalLedgerRepository,
    account_id: int,
    account_key: str,
) -> None:
    rows = repository.list_account_historical_transactions(account_id)
    aliases: list[tuple[str, int, str]] = []
    for row in rows:
        fingerprint = build_historical_row_fingerprint(account_key, row)
        duplicate_reason = f"stable_identity_fingerprint_v2:{row['historical_transaction_id']}"
        aliases.append((fingerprint, int(row["historical_transaction_id"]), duplicate_reason))
    repository.replace_fingerprint_aliases(
        account_id=account_id,
        fingerprint_version="v2",
        aliases=tuple(aliases),
    )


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
