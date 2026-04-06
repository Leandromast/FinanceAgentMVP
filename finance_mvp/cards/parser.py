from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from finance_mvp.cards.models import CardCsvRow, CardDocumentComparison


def parse_card_csv(statement_key: str, issuer_code: str, csv_path: Path) -> tuple[tuple[CardCsvRow, ...], CardDocumentComparison]:
    if issuer_code == "SCinvoice":
        rows = _parse_swisscard_csv(csv_path)
    elif issuer_code == "UBSCCinvoice":
        rows = _parse_ubs_csv(csv_path)
    else:
        raise ValueError(f"Unsupported card issuer code: {issuer_code}")
    return tuple(rows), build_card_document_comparison(statement_key, rows)


def build_card_document_comparison(statement_key: str, rows: list[CardCsvRow]) -> CardDocumentComparison:
    issuer_name = rows[0].issuer_name if rows else ""
    row_type_counts = Counter(row.row_type for row in rows)
    cardholder_counts = Counter((row.cardholder_name or "") for row in rows if row.cardholder_name)
    has_opening_balance = any(row.row_type == "opening_balance" for row in rows)
    previous_balance = _sum_abs_signed(rows, "opening_balance") if has_opening_balance else None
    payment_amount = _sum_abs_signed(rows, "payment")
    new_transactions_total = _sum_new_transaction_liability(rows)
    statement_total = None if previous_balance is None else previous_balance - payment_amount + new_transactions_total
    return CardDocumentComparison(
        issuer_name=issuer_name,
        statement_key=statement_key,
        pdf_statement_total_amount=None,
        csv_statement_total_amount=statement_total,
        pdf_previous_balance=None,
        csv_previous_balance=previous_balance,
        pdf_payment_amount=None,
        csv_payment_amount=payment_amount,
        pdf_new_transactions_total=None,
        csv_new_transactions_total=new_transactions_total,
        pdf_row_count_hint=None,
        csv_row_count=len(rows),
        row_type_counts=dict(row_type_counts),
        cardholder_counts=dict(cardholder_counts),
    )


def _parse_swisscard_csv(csv_path: Path) -> list[CardCsvRow]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows: list[CardCsvRow] = []
        for source_row_number, raw in enumerate(reader, start=2):
            raw_amount = _parse_decimal(raw.get("Amount"))
            if raw_amount is None:
                continue
            amount = abs(raw_amount)
            indicator = _clean(raw.get("Debit/Credit"))
            description = _clean(raw.get("Description")) or ""
            row_type = _classify_swisscard_row(description=description, indicator=indicator, amount=raw_amount)
            rows.append(
                CardCsvRow(
                    source_row_number=source_row_number,
                    issuer_name="Swisscard",
                    source_format="swisscard_csv_v1",
                    account_number=None,
                    card_account_identifier=None,
                    card_product=None,
                    cardholder_name=None,
                    card_number_mask=_clean(raw.get("Card number")),
                    purchase_date=_parse_day_first(raw.get("Transaction date")),
                    booking_date=_parse_day_first(raw.get("Transaction date")),
                    description=description,
                    raw_description=description,
                    merchant=_clean(raw.get("Merchant")),
                    amount=amount,
                    signed_amount=_signed_amount_from_indicator(amount, indicator),
                    currency=_clean(raw.get("Currency")) or "CHF",
                    original_currency=_clean(raw.get("Foreign Currency")),
                    original_amount=_parse_decimal(raw.get("Amount in foreign currency")),
                    exchange_rate=None,
                    debit_credit_indicator=indicator,
                    status=_clean(raw.get("Status")),
                    sector=_clean(raw.get("Merchant Category")),
                    merchant_category=_clean(raw.get("Merchant Category")),
                    registered_category=_clean(raw.get("Registered Category")),
                    row_type=row_type,
                    original_order_index=len(rows),
                )
            )
        return rows


def _parse_ubs_csv(csv_path: Path) -> list[CardCsvRow]:
    with _open_csv_text_stream(csv_path) as handle:
        first_line = handle.readline()
        if first_line.lower().startswith("sep="):
            delimiter = first_line.strip().split("=", 1)[1]
        else:
            delimiter = ";"
            handle.seek(0)
        reader = csv.DictReader(handle, delimiter=delimiter)
        rows: list[CardCsvRow] = []
        for source_row_number, raw in enumerate(reader, start=3):
            description = _clean(raw.get("Booking text"))
            if not description:
                continue
            debit = _parse_decimal(raw.get("Debit")) or Decimal("0.00")
            credit = _parse_decimal(raw.get("Credit")) or Decimal("0.00")
            amount = _parse_decimal(raw.get("Amount")) or abs(debit) or abs(credit)
            amount = abs(amount)
            row_type = _classify_ubs_row(description=description, debit=debit, credit=credit)
            rows.append(
                CardCsvRow(
                    source_row_number=source_row_number,
                    issuer_name="UBS Credit Cards",
                    source_format="ubs_credit_card_csv_v1",
                    account_number=_clean(raw.get("Account number")),
                    card_account_identifier=_clean(raw.get("Account number")),
                    card_product=None,
                    cardholder_name=_clean(raw.get("Account/Cardholder")),
                    card_number_mask=_clean(raw.get("Card number")),
                    purchase_date=_parse_day_first(raw.get("Purchase date")),
                    booking_date=_parse_day_first(raw.get("Booked")),
                    description=description,
                    raw_description=description,
                    merchant=_extract_ubs_merchant(description),
                    amount=amount,
                    signed_amount=_signed_amount_from_debit_credit(row_type=row_type, debit=debit, credit=credit, amount=amount),
                    currency=_clean(raw.get("Currency")) or "CHF",
                    original_currency=_clean(raw.get("Original currency")),
                    original_amount=_parse_decimal(raw.get("Amount")),
                    exchange_rate=_parse_decimal(raw.get("Rate")),
                    debit_credit_indicator="Credit" if credit > 0 else "Debit",
                    status=None,
                    sector=_clean(raw.get("Sector")),
                    merchant_category=_clean(raw.get("Sector")),
                    registered_category=None,
                    row_type=row_type,
                    original_order_index=len(rows),
                )
            )
        return rows


def _signed_amount_from_indicator(amount: Decimal, indicator: str | None) -> Decimal:
    if indicator and indicator.lower() == "credit":
        return amount
    return -amount


def _signed_amount_from_debit_credit(*, row_type: str, debit: Decimal, credit: Decimal, amount: Decimal) -> Decimal:
    if row_type == "opening_balance":
        return -amount
    if credit > 0:
        return credit
    if debit > 0:
        return -debit
    return -amount


def _classify_swisscard_row(*, description: str, indicator: str | None, amount: Decimal) -> str:
    normalized = description.lower()
    if "payment" in normalized and "thank you" in normalized:
        return "payment"
    if "adjustment" in normalized:
        return "adjustment"
    if "cancellation" in normalized or (indicator and indicator.lower() == "credit"):
        return "refund"
    if "fee" in normalized or "surcharge" in normalized:
        return "fee"
    if amount < 0:
        return "refund"
    return "purchase"


def _classify_ubs_row(*, description: str, debit: Decimal, credit: Decimal) -> str:
    normalized = description.lower()
    if "balance brought forward" in normalized:
        return "opening_balance"
    if "direct debit" in normalized:
        return "payment"
    if "surcharge" in normalized or "processing fee" in normalized:
        return "fee"
    if "refund" in normalized or credit > 0:
        return "refund"
    if "adjust" in normalized:
        return "adjustment"
    return "purchase"


def _extract_ubs_merchant(description: str) -> str:
    if description.lower().startswith("twint * "):
        return description.split("TWINT * ", 1)[1].strip()
    return description


def _sum_abs_signed(rows: list[CardCsvRow], row_type: str) -> Decimal:
    total = Decimal("0.00")
    for row in rows:
        if row.row_type == row_type:
            total += abs(row.signed_amount)
    return total


def _sum_new_transaction_liability(rows: list[CardCsvRow]) -> Decimal:
    total = Decimal("0.00")
    for row in rows:
        if row.row_type not in {"opening_balance", "payment"}:
            total += -row.signed_amount
    return total


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    compact = " ".join(str(value).strip().split())
    return compact or None


def _parse_day_first(value: str | None):
    text = _clean(value)
    if not text:
        return None
    return datetime.strptime(text, "%d.%m.%Y").date()


def _parse_decimal(value: str | None) -> Decimal | None:
    text = _clean(value)
    if not text:
        return None
    normalized = text.replace("'", "").replace(",", ".")
    try:
        return Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal value: {value}") from exc


def _open_csv_text_stream(csv_path: Path):
    raw = csv_path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return io.StringIO(raw.decode(encoding))
        except UnicodeDecodeError:
            continue
    return io.StringIO(raw.decode("utf-8", errors="replace"))
