from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

from finance_mvp.cards.discovery import inspect_card_discovery
from finance_mvp.cards.models import (
    CardCsvRow,
    CardDocumentComparison,
    CardImportOverlapSummary,
    CardImportResult,
    CardProcessingResult,
    CardStatementFileSet,
    CardStatementMetadata,
)
from finance_mvp.cards.parser import parse_card_csv
from finance_mvp.cards.pdf_audit import parse_card_pdf_audit
from finance_mvp.cards.reporting import write_card_processing_outputs
from finance_mvp.cards.repository import CardLedgerRepository


def get_available_card_statements(cards_root: Path) -> tuple[CardStatementFileSet, ...]:
    return inspect_card_discovery(cards_root).statements


def ingest_cards(cards_root: Path) -> tuple[CardProcessingResult, ...]:
    repository = CardLedgerRepository(cards_root / "cards.sqlite3")
    snapshot = inspect_card_discovery(cards_root)
    results: list[CardProcessingResult] = []
    valid_statements = sorted(snapshot.valid_statements, key=lambda item: item.statement_key)
    for statement in valid_statements:
        results.append(process_card_statement(statement, cards_root, repository=repository))
    return tuple(results)


def process_card_statement(
    statement: CardStatementFileSet,
    cards_root: Path,
    *,
    repository: CardLedgerRepository | None = None,
) -> CardProcessingResult:
    if not statement.is_valid or statement.csv_path is None or statement.pdf_path is None:
        raise ValueError(f"Cannot process invalid card statement {statement.statement_key}: {', '.join(statement.issues)}")

    active_repository = repository or CardLedgerRepository(cards_root / "cards.sqlite3")
    csv_rows, comparison = parse_card_csv(statement.statement_key, statement.issuer_code, statement.csv_path)
    pdf_audit = parse_card_pdf_audit(statement.issuer_code, statement.pdf_path)
    metadata = _build_metadata(statement, csv_rows, pdf_audit)
    statement_key = metadata.statement_key
    metadata = CardStatementMetadata(**{**metadata.__dict__, "statement_key": statement_key})
    comparison = _merge_document_comparison(comparison, pdf_audit, metadata)
    account_row = active_repository.upsert_account(
        account_key=_build_account_key(metadata),
        issuer_name=metadata.issuer_name,
        card_account_identifier=metadata.card_account_identifier,
        account_number=metadata.account_number,
        account_holder=metadata.account_holder,
        card_product=metadata.card_product,
        currency=metadata.currency,
    )
    existing_statement = active_repository.fetch_statement_by_key(statement_key)
    statement_id = active_repository.upsert_statement(
        statement_key=statement_key,
        card_account_id=int(account_row["card_account_id"]),
        issuer_name=metadata.issuer_name,
        source_format=metadata.source_format,
        period_key=metadata.period_key,
        statement_period_start=_date_text(metadata.statement_period_start),
        statement_period_end=_date_text(metadata.statement_period_end),
        statement_date=_date_text(metadata.statement_date),
        due_date=_date_text(metadata.due_date),
        debit_date=_date_text(metadata.debit_date),
        account_holder=metadata.account_holder,
        account_number=metadata.account_number,
        card_account_identifier=metadata.card_account_identifier,
        card_product=metadata.card_product,
        currency=metadata.currency,
        previous_balance=_decimal_text(metadata.previous_balance),
        payment_amount=_decimal_text(metadata.payment_amount),
        new_transactions_total=_decimal_text(metadata.new_transactions_total),
        statement_total_amount=_decimal_text(metadata.statement_total_amount),
        source_csv_path=statement.csv_path.as_posix(),
        source_pdf_path=statement.pdf_path.as_posix(),
        row_count=len(csv_rows),
        inserted_transaction_count=0,
        duplicate_transaction_count=0,
    )
    overlap = CardImportOverlapSummary(
        duplicate_statement_detected=existing_statement is not None,
        overlap_type="full_duplicate_statement" if existing_statement is not None else "first_import",
        duplicate_rows_detected=0,
        inserted_rows=0,
        has_prior_history=existing_statement is not None,
        statement_key=statement_key,
    )
    import_run_id = active_repository.create_import_run(
        statement_key=statement_key,
        card_statement_id=statement_id,
        issuer_name=metadata.issuer_name,
        source_csv_path=statement.csv_path.as_posix(),
        source_pdf_path=statement.pdf_path.as_posix(),
        processing_status="parsed",
        duplicate_status="pending",
        row_count=len(csv_rows),
        inserted_transaction_count=0,
        duplicate_transaction_count=0,
        overlap_summary=overlap.to_dict(),
    )

    occurrence_counter: Counter[str] = Counter()
    for row in csv_rows:
        core_fingerprint = _build_core_fingerprint(metadata, row)
        occurrence_counter[core_fingerprint] += 1
        fingerprint = _build_fingerprint(metadata, row, core_fingerprint, occurrence_counter[core_fingerprint])
        existing_row = active_repository.fetch_fingerprint(int(account_row["card_account_id"]), fingerprint)
        if existing_row is not None:
            reason = "full_duplicate_statement" if existing_statement is not None else "fingerprint_match_existing_card_transaction"
            active_repository.upsert_transaction_link(
                card_import_run_id=import_run_id,
                source_row_number=row.source_row_number,
                fingerprint=fingerprint,
                card_transaction_id=int(existing_row["card_transaction_id"]),
                link_status="duplicate",
                duplicate_reason=reason,
            )
            continue

        card_transaction_id = active_repository.upsert_transaction(
            card_account_id=int(account_row["card_account_id"]),
            first_seen_statement_id=statement_id,
            fingerprint=fingerprint,
            core_fingerprint=core_fingerprint,
            occurrence_index=occurrence_counter[core_fingerprint],
            source_row_number=row.source_row_number,
            issuer_name=row.issuer_name,
            source_format=row.source_format,
            account_number=row.account_number or metadata.account_number,
            card_account_identifier=row.card_account_identifier or metadata.card_account_identifier,
            card_product=row.card_product or metadata.card_product,
            cardholder_name=row.cardholder_name,
            card_number_mask=row.card_number_mask,
            purchase_date=_date_text(row.purchase_date),
            booking_date=_date_text(row.booking_date),
            description=row.description,
            raw_description=row.raw_description,
            merchant=row.merchant,
            amount=_decimal_text(row.amount),
            signed_amount=_decimal_text(row.signed_amount),
            currency=row.currency or metadata.currency,
            original_currency=row.original_currency,
            original_amount=_decimal_text(row.original_amount),
            exchange_rate=_decimal_text(row.exchange_rate, places=8),
            debit_credit_indicator=row.debit_credit_indicator,
            status=row.status,
            sector=row.sector,
            merchant_category=row.merchant_category,
            registered_category=row.registered_category,
            row_type=row.row_type,
            source_csv_path=statement.csv_path.as_posix(),
        )
        active_repository.upsert_transaction_link(
            card_import_run_id=import_run_id,
            source_row_number=row.source_row_number,
            fingerprint=fingerprint,
            card_transaction_id=card_transaction_id,
            link_status="inserted",
            duplicate_reason=None,
        )

    inserted_count, duplicate_count = active_repository.summarize_import_run(import_run_id)
    duplicate_status = _final_duplicate_status(existing_statement is not None, len(csv_rows), inserted_count, duplicate_count)
    overlap = CardImportOverlapSummary(
        duplicate_statement_detected=existing_statement is not None or duplicate_count > 0,
        overlap_type=duplicate_status,
        duplicate_rows_detected=duplicate_count,
        inserted_rows=inserted_count,
        has_prior_history=existing_statement is not None,
        statement_key=statement_key,
    )
    active_repository.update_import_run(
        card_import_run_id=import_run_id,
        processing_status="completed",
        duplicate_status=duplicate_status,
        inserted_transaction_count=inserted_count,
        duplicate_transaction_count=duplicate_count,
        overlap_summary=overlap.to_dict(),
    )
    active_repository.upsert_statement(
        statement_key=statement_key,
        card_account_id=int(account_row["card_account_id"]),
        issuer_name=metadata.issuer_name,
        source_format=metadata.source_format,
        period_key=metadata.period_key,
        statement_period_start=_date_text(metadata.statement_period_start),
        statement_period_end=_date_text(metadata.statement_period_end),
        statement_date=_date_text(metadata.statement_date),
        due_date=_date_text(metadata.due_date),
        debit_date=_date_text(metadata.debit_date),
        account_holder=metadata.account_holder,
        account_number=metadata.account_number,
        card_account_identifier=metadata.card_account_identifier,
        card_product=metadata.card_product,
        currency=metadata.currency,
        previous_balance=_decimal_text(metadata.previous_balance),
        payment_amount=_decimal_text(metadata.payment_amount),
        new_transactions_total=_decimal_text(metadata.new_transactions_total),
        statement_total_amount=_decimal_text(metadata.statement_total_amount),
        source_csv_path=statement.csv_path.as_posix(),
        source_pdf_path=statement.pdf_path.as_posix(),
        row_count=len(csv_rows),
        inserted_transaction_count=inserted_count,
        duplicate_transaction_count=duplicate_count,
    )
    import_result = CardImportResult(
        statement_id=statement_id,
        import_run_id=import_run_id,
        processing_status="completed",
        duplicate_status=duplicate_status,
        total_rows=len(csv_rows),
        inserted_transactions=inserted_count,
        duplicate_transactions=duplicate_count,
        overlap_summary=overlap,
    )
    result = CardProcessingResult(
        statement=statement,
        metadata=metadata,
        pdf_audit=pdf_audit,
        transactions=csv_rows,
        document_comparison=comparison,
        output_directory=cards_root / "output" / statement_key,
        import_result=import_result,
    )
    write_card_processing_outputs(result)
    return result


def summarize_card_results(results: tuple[CardProcessingResult, ...]) -> dict[str, object]:
    issuer_counts: Counter[str] = Counter()
    row_type_counts: Counter[str] = Counter()
    cardholder_counts: Counter[str] = Counter()
    for result in results:
        for row in result.transactions:
            issuer_counts[row.issuer_name] += 1
            row_type_counts[row.row_type] += 1
            if row.cardholder_name:
                cardholder_counts[row.cardholder_name] += 1
    return {
        "statement_count": len(results),
        "transaction_count": sum(len(result.transactions) for result in results),
        "issuer_counts": dict(issuer_counts),
        "row_type_counts": dict(row_type_counts),
        "ubs_cardholder_counts": {name: count for name, count in cardholder_counts.items()},
        "output_directories": [result.output_directory.as_posix() for result in results],
    }


def _build_metadata(
    statement: CardStatementFileSet,
    rows: tuple[CardCsvRow, ...],
    pdf_audit,
) -> CardStatementMetadata:
    account_number = pdf_audit.account_number or next((row.account_number for row in rows if row.account_number), None)
    card_account_identifier = pdf_audit.card_account_identifier or next(
        (row.card_account_identifier for row in rows if row.card_account_identifier),
        None,
    )
    card_product = pdf_audit.card_product or _infer_card_product(statement)
    previous_balance = pdf_audit.previous_balance or _sum_abs_signed(rows, "opening_balance")
    payment_amount = _normalize_credit_amount(pdf_audit.payment_amount) or _sum_abs_signed(rows, "payment")
    new_transactions_total = pdf_audit.new_transactions_total or _sum_new_transaction_liability(rows)
    statement_total_amount = pdf_audit.statement_total_amount or (previous_balance - payment_amount + new_transactions_total)
    period_start = pdf_audit.statement_period_start or _min_date(rows)
    period_end = pdf_audit.statement_period_end or _max_date(rows)
    statement_date = pdf_audit.statement_date or period_end
    statement_key = _build_statement_key(
        period_key=statement.period_key,
        issuer_code=statement.issuer_code,
        account_identifier=card_account_identifier or account_number,
        statement_date=statement_date,
    )
    cardholder_totals = pdf_audit.cardholder_totals or _build_cardholder_totals(rows)
    return CardStatementMetadata(
        statement_key=statement_key,
        period_key=statement.period_key,
        issuer_code=statement.issuer_code,
        issuer_name=statement.issuer_name,
        source_format=rows[0].source_format if rows else statement.issuer_code,
        statement_period_start=period_start,
        statement_period_end=period_end,
        statement_date=statement_date,
        due_date=pdf_audit.due_date,
        debit_date=pdf_audit.debit_date,
        account_holder=pdf_audit.account_holder,
        account_number=account_number,
        card_account_identifier=card_account_identifier,
        card_product=card_product,
        currency=pdf_audit.currency or next((row.currency for row in rows if row.currency), None),
        previous_balance=previous_balance,
        payment_amount=payment_amount,
        new_transactions_total=new_transactions_total,
        statement_total_amount=statement_total_amount,
        minimum_payment=pdf_audit.minimum_payment,
        cardholder_totals=cardholder_totals,
    )


def _merge_document_comparison(
    comparison: CardDocumentComparison,
    pdf_audit,
    metadata: CardStatementMetadata,
) -> CardDocumentComparison:
    return CardDocumentComparison(
        issuer_name=comparison.issuer_name,
        statement_key=metadata.statement_key,
        pdf_statement_total_amount=pdf_audit.statement_total_amount,
        csv_statement_total_amount=comparison.csv_statement_total_amount,
        pdf_previous_balance=pdf_audit.previous_balance,
        csv_previous_balance=comparison.csv_previous_balance,
        pdf_payment_amount=_normalize_credit_amount(pdf_audit.payment_amount),
        csv_payment_amount=comparison.csv_payment_amount,
        pdf_new_transactions_total=pdf_audit.new_transactions_total,
        csv_new_transactions_total=comparison.csv_new_transactions_total,
        pdf_row_count_hint=None,
        csv_row_count=comparison.csv_row_count,
        row_type_counts=comparison.row_type_counts,
        cardholder_counts=comparison.cardholder_counts,
    )


def _build_account_key(metadata: CardStatementMetadata) -> str:
    identifier = _normalize_identifier(metadata.card_account_identifier or metadata.account_number) or metadata.statement_key
    return f"card:{metadata.issuer_code.lower()}:{identifier}"


def _build_statement_key(*, period_key: str, issuer_code: str, account_identifier: str | None, statement_date: date | None) -> str:
    normalized_identifier = _normalize_identifier(account_identifier) or "unknown"
    statement_date_key = statement_date.strftime("%Y%m%d") if statement_date else period_key
    return f"{period_key}_{issuer_code}_{normalized_identifier}_{statement_date_key}"


def _build_core_fingerprint(metadata: CardStatementMetadata, row: CardCsvRow) -> str:
    raw = "|".join(
        [
            _build_account_key(metadata),
            _date_text(row.booking_date) or "",
            _date_text(row.purchase_date) or "",
            f"{row.signed_amount:.2f}",
            _normalize_text(row.cardholder_name or ""),
            _normalize_text(row.card_number_mask or ""),
            _normalize_description(row.raw_description),
            row.row_type,
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _build_fingerprint(
    metadata: CardStatementMetadata,
    row: CardCsvRow,
    core_fingerprint: str,
    occurrence_index: int,
) -> str:
    raw = "|".join(
        [
            _build_account_key(metadata),
            core_fingerprint,
            str(occurrence_index),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _build_cardholder_totals(rows: tuple[CardCsvRow, ...]) -> tuple[tuple[str, Decimal], ...]:
    totals: dict[str, Decimal] = {}
    for row in rows:
        if not row.cardholder_name or row.row_type in {"opening_balance", "payment"}:
            continue
        totals[row.cardholder_name] = totals.get(row.cardholder_name, Decimal("0.00")) + abs(row.signed_amount)
    return tuple(sorted(totals.items()))


def _infer_card_product(statement: CardStatementFileSet) -> str:
    if statement.issuer_code == "SCinvoice":
        return "Swiss Miles & More Gold"
    return "UBS Visa Card Platinum"


def _normalize_identifier(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = re.sub(r"[^A-Za-z0-9]+", "", value)
    return cleaned.lower() or None


def _normalize_text(value: str) -> str:
    return " ".join(value.lower().split())


def _normalize_description(value: str) -> str:
    normalized = _normalize_text(value)
    return re.sub(r"[^a-z0-9]+", " ", normalized).strip()


def _min_date(rows: tuple[CardCsvRow, ...]) -> date | None:
    dates = [row.purchase_date or row.booking_date for row in rows if row.purchase_date or row.booking_date]
    return min(dates) if dates else None


def _max_date(rows: tuple[CardCsvRow, ...]) -> date | None:
    dates = [row.booking_date or row.purchase_date for row in rows if row.purchase_date or row.booking_date]
    return max(dates) if dates else None


def _sum_abs_signed(rows: tuple[CardCsvRow, ...], row_type: str) -> Decimal:
    total = Decimal("0.00")
    for row in rows:
        if row.row_type == row_type:
            total += abs(row.signed_amount)
    return total


def _sum_new_transaction_liability(rows: tuple[CardCsvRow, ...]) -> Decimal:
    total = Decimal("0.00")
    for row in rows:
        if row.row_type not in {"opening_balance", "payment"}:
            total += -row.signed_amount
    return total


def _normalize_credit_amount(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return abs(value)


def _date_text(value: date | None) -> str | None:
    return value.isoformat() if value else None


def _decimal_text(value: Decimal | None, *, places: int = 2) -> str | None:
    if value is None:
        return None
    return f"{value:.{places}f}"


def _final_duplicate_status(statement_exists: bool, total_rows: int, inserted_count: int, duplicate_count: int) -> str:
    if total_rows > 0 and duplicate_count == total_rows:
        return "full_duplicate_statement"
    if statement_exists and inserted_count > 0:
        return "statement_key_reimport_with_new_rows"
    if duplicate_count > 0:
        return "partial_overlap"
    return "ingested"
