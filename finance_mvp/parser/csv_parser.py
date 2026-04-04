from __future__ import annotations

import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from finance_mvp.domain.models import StatementMetadata, Transaction


METADATA_KEYS = {
    "Account number:": "account_number",
    "IBAN:": "iban",
    "From:": "period_from",
    "Until:": "period_until",
    "Opening balance:": "opening_balance",
    "Closing balance:": "closing_balance",
    "Valued in:": "currency",
    "Numbers of transactions in this period:": "transaction_count",
}


def parse_csv_statement(csv_path: Path) -> tuple[StatementMetadata, tuple[Transaction, ...]]:
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle, delimiter=";"))

    metadata_values: dict[str, object] = {value: None for value in METADATA_KEYS.values()}
    header_index: int | None = None
    for index, row in enumerate(rows):
        if row and row[0] == "Trade date":
            header_index = index
            break
        if len(row) >= 2 and row and row[0] in METADATA_KEYS:
            metadata_values[METADATA_KEYS[row[0]]] = _parse_metadata_value(METADATA_KEYS[row[0]], row[1].strip())

    if header_index is None:
        raise ValueError(f"CSV table header not found in {csv_path}")

    transactions: list[Transaction] = []
    for source_row_number, row in enumerate(rows[header_index + 1 :], start=header_index + 2):
        if not any(cell.strip() for cell in row):
            continue
        padded = row + [""] * (15 - len(row))
        transactions.append(
            Transaction(
                source_row_number=source_row_number,
                trade_date=_parse_date(padded[0]),
                trade_time=padded[1].strip() or None,
                booking_date=_parse_date(padded[2]),
                value_date=_parse_date(padded[3]),
                currency=padded[4].strip() or None,
                debit=_parse_decimal(padded[5]) or Decimal("0.00"),
                credit=_parse_decimal(padded[6]) or Decimal("0.00"),
                individual_amount=_parse_decimal(padded[7]),
                running_balance=_parse_decimal(padded[8]),
                transaction_number=padded[9].strip() or None,
                description_1=padded[10].strip(),
                description_2=padded[11].strip(),
                description_3=padded[12].strip(),
                footnotes=padded[13].strip(),
            )
        )

    metadata = StatementMetadata(**metadata_values)
    return metadata, tuple(transactions)


def _parse_metadata_value(key: str, value: str) -> object:
    if not value:
        return None
    if key in {"period_from", "period_until"}:
        return _parse_date(value)
    if key in {"opening_balance", "closing_balance"}:
        return _parse_decimal(value)
    if key == "transaction_count":
        return int(value)
    return value


def _parse_date(value: str) -> datetime.date | None:
    value = value.strip()
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()


def _parse_decimal(value: str) -> Decimal | None:
    text = value.strip()
    if not text:
        return None
    normalized = text.replace(",", "")
    try:
        return Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal value: {value}") from exc

