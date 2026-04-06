from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from pypdf import PdfReader

from finance_mvp.cards.models import CardPdfAudit


def parse_card_pdf_audit(issuer_code: str, pdf_path: Path) -> CardPdfAudit:
    reader = PdfReader(str(pdf_path))
    text = "\n".join((page.extract_text() or "") for page in reader.pages)
    compact = " ".join(text.replace("\xa0", " ").split())
    if issuer_code == "SCinvoice":
        return _parse_swisscard_pdf(compact, len(reader.pages))
    if issuer_code == "UBSCCinvoice":
        return _parse_ubs_pdf(compact, len(reader.pages))
    raise ValueError(f"Unsupported card issuer code: {issuer_code}")


def _parse_swisscard_pdf(text: str, page_count: int) -> CardPdfAudit:
    balance_sequence = re.search(
        r"PreviousbalanceYourpayments TotalnewtransactionsNewbalanceinourfavor Minimumpayment"
        r"CHF([0-9'.,-]+) CHF([0-9'.,-]+) CHF([0-9'.,-]+) CHF([0-9'.,-]+) CHF([0-9'.,-]+)",
        text,
    )
    return CardPdfAudit(
        issuer_name="Swisscard",
        page_count=page_count,
        extracted_text_characters=len(text),
        statement_period_start=_extract_period(text, r"Statementperiod (\d{2}\.\d{2}\.\d{2})–(\d{2}\.\d{2}\.\d{2})", 1),
        statement_period_end=_extract_period(text, r"Statementperiod (\d{2}\.\d{2}\.\d{2})–(\d{2}\.\d{2}\.\d{2})", 2),
        statement_date=_extract_date(text, r"Statementdate (\d{2}\.\d{2}\.\d{4})"),
        due_date=_extract_date(text, r"Payableuntil (\d{2}\.\d{2}\.\d{4})"),
        debit_date=None,
        account_holder=_extract_text(text, r"Accountholder([A-Z ]+?) StatementSWISS"),
        account_number=_extract_text(text, r"Accountnumber (\d+)"),
        card_account_identifier=_extract_text(text, r"Accountnumber (\d+)"),
        card_product="Swiss Miles & More Gold",
        currency="CHF",
        previous_balance=_extract_grouped_money(balance_sequence, 1),
        payment_amount=_extract_grouped_money(balance_sequence, 2),
        new_transactions_total=_extract_grouped_money(balance_sequence, 3),
        statement_total_amount=_extract_grouped_money(balance_sequence, 4),
        minimum_payment=_extract_grouped_money(balance_sequence, 5),
    )


def _parse_ubs_pdf(text: str, page_count: int) -> CardPdfAudit:
    cardholder_totals = tuple(
        (
            match.group(1).strip(),
            _parse_money(match.group(2)),
        )
        for match in re.finditer(
            r"Card total ([A-Z .]+?), UBS Visa Card(?: Platinum)? ([0-9'.,-]+)",
            text,
        )
    )
    return CardPdfAudit(
        issuer_name="UBS Credit Cards",
        page_count=page_count,
        extracted_text_characters=len(text),
        statement_period_start=_extract_period(text, r"Billing period (\d{2}\.\d{2}\.\d{4}) - (\d{2}\.\d{2}\.\d{4})", 1),
        statement_period_end=_extract_period(text, r"Billing period (\d{2}\.\d{2}\.\d{4}) - (\d{2}\.\d{2}\.\d{4})", 2),
        statement_date=_extract_date(text, r"Date of invoice (\d{2}\.\d{2}\.\d{4})"),
        due_date=None,
        debit_date=_extract_date(text, r"will be debited by (\d{2}\.\d{2}\.\d{4})"),
        account_holder=_extract_text(text, r"Account holder ([A-Z ]+?) Billing period"),
        account_number=_extract_text(text, r"Card account ([0-9 ]+)"),
        card_account_identifier=_extract_text(text, r"Card account ([0-9 ]+)"),
        card_product="UBS Visa Card Platinum",
        currency="CHF",
        previous_balance=_extract_money(text, r"Amount of last statement ([0-9'.,-]+)"),
        payment_amount=_extract_money(text, r"Direct debit of \d{2}\.\d{2}\.\d{4} (-?[0-9'.,-]+)"),
        new_transactions_total=None,
        statement_total_amount=_extract_money(text, r"Statement amount ([0-9'.,-]+)"),
        minimum_payment=None,
        cardholder_totals=cardholder_totals,
    )


def _extract_text(text: str, pattern: str) -> str | None:
    match = re.search(pattern, text)
    if not match:
        return None
    value = " ".join(match.group(1).split())
    return value or None


def _extract_date(text: str, pattern: str):
    match = re.search(pattern, text)
    if not match:
        return None
    return datetime.strptime(match.group(1), "%d.%m.%Y").date()


def _extract_period(text: str, pattern: str, group_index: int):
    match = re.search(pattern, text)
    if not match:
        return None
    raw = match.group(group_index)
    fmt = "%d.%m.%Y" if len(raw) == 10 else "%d.%m.%y"
    return datetime.strptime(raw, fmt).date()


def _extract_money(text: str, pattern: str) -> Decimal | None:
    match = re.search(pattern, text)
    if not match:
        return None
    return _parse_money(match.group(1))


def _extract_grouped_money(match: re.Match[str] | None, group_index: int) -> Decimal | None:
    if match is None:
        return None
    return _parse_money(match.group(group_index))


def _parse_money(value: str) -> Decimal:
    normalized = value.replace("'", "").replace(",", ".").strip()
    try:
        return Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid money value extracted from PDF: {value}") from exc
