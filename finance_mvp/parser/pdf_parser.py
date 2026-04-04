from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from pypdf import PdfReader

from finance_mvp.domain.models import PdfAuditData


CREATED_ON_RE = re.compile(r"Created on\s+(?P<date>\d{2}\.\d{2}\.\d{4})")
IBAN_RE = re.compile(r"IBAN\s+(?P<iban>[A-Z]{2}\d{2}(?:\s\d{4}){4}\s?[A-Z0-9])")
LINE_END_BALANCE_RE = re.compile(r"(?P<prefix>.+?)\s(?P<balance>-?\d{1,3}(?:,\d{3})*\.\d{2})$")
STANDALONE_AMOUNT_RE = re.compile(r"^-?\d{1,3}(?:,\d{3})*\.\d{2}$")
OPENING_ROW_RE = re.compile(
    r"Balance brought forward\s+(?P<amount1>\d{1,3}(?:,\d{3})*\.\d{2})\s+(?P<amount2>\d{1,3}(?:,\d{3})*\.\d{2})",
    re.DOTALL,
)
MONTH_YEAR_RE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}\b"
)
BALANCE_CONTEXT_KEYWORDS = ("order", "withdrawal", "payment", "credit", "prices", "forward", "debit", "standing")


def parse_pdf_audit(pdf_path: Path) -> PdfAuditData:
    reader = PdfReader(str(pdf_path))
    full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    lines = [line.strip() for line in full_text.splitlines() if line.strip()]

    current_balance = _find_current_balance(lines)
    created_on = _match_date(CREATED_ON_RE.search(full_text), "date")
    iban_match = IBAN_RE.search(full_text)
    opening_match = OPENING_ROW_RE.search(full_text)

    visible_balances: list[Decimal] = []
    for line in lines:
        match = LINE_END_BALANCE_RE.match(line)
        if not match:
            continue
        prefix = match.group("prefix")
        if prefix.startswith("Page ") or prefix.startswith("Displayed in Assets online"):
            continue
        visible_balances.append(_to_decimal(match.group("balance")))
    visible_balances.extend(_extract_standalone_balances(lines))

    opening_balance_row_amount = None
    if opening_match:
        opening_balance_row_amount = _to_decimal(opening_match.group("amount2"))

    months = tuple(dict.fromkeys(MONTH_YEAR_RE.findall(full_text)))
    return PdfAuditData(
        page_count=len(reader.pages),
        created_on=created_on,
        current_balance=current_balance,
        iban=iban_match.group("iban").strip() if iban_match else None,
        visible_balances=tuple(visible_balances),
        opening_balance_row_amount=opening_balance_row_amount,
        opening_balance_row_label="Balance brought forward" if opening_match else None,
        period_months=months,
    )


def _to_decimal(value: str) -> Decimal:
    return Decimal(value.replace(",", ""))


def _find_current_balance(lines: list[str]) -> Decimal | None:
    for index, line in enumerate(lines):
        if line == "Current balance":
            for offset in range(1, 4):
                probe_index = index - offset
                if probe_index < 0:
                    break
                probe = lines[probe_index]
                if re.fullmatch(r"\d{1,3}(?:,\d{3})*\.\d{2}", probe):
                    return _to_decimal(probe)
    return None


def _extract_standalone_balances(lines: list[str]) -> list[Decimal]:
    balances: list[Decimal] = []
    for index, line in enumerate(lines):
        if not STANDALONE_AMOUNT_RE.fullmatch(line):
            continue
        value = _to_decimal(line)
        previous = lines[index - 1].lower() if index > 0 else ""
        previous_two = lines[index - 2].lower() if index > 1 else ""
        next_line = lines[index + 1] if index + 1 < len(lines) else ""

        if STANDALONE_AMOUNT_RE.fullmatch(previous) and any(keyword in previous_two for keyword in BALANCE_CONTEXT_KEYWORDS):
            if value >= 0:
                balances.append(value)
        elif any(keyword in previous for keyword in BALANCE_CONTEXT_KEYWORDS) and not STANDALONE_AMOUNT_RE.fullmatch(
            next_line
        ):
            if value >= 0:
                balances.append(value)
    return balances


def _match_date(match: re.Match[str] | None, field: str):
    if not match:
        return None
    return datetime.strptime(match.group(field), "%d.%m.%Y").date()
