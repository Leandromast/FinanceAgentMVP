from __future__ import annotations

import re

from finance_mvp.domain.models import MerchantNormalizationResult, NormalizedTransaction


MERCHANT_PATTERNS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("Concordia", ("concordia",), "e_bill"),
    ("SBB", ("sbb", "cff", "ffs"), "card"),
    ("Salt", ("salt mobile", "salt.ch", "salt "), "direct_debit"),
    ("Migros", ("migros",), "card"),
    ("Coop", ("coop",), "card"),
    ("Lidl", ("lidl",), "card"),
    ("Aldi", ("aldi",), "card"),
    ("Swiss Tax Authority", ("steuer", "tax office", "kanton", "gemeinde"), "e_bill"),
    ("SERAFE", ("serafe",), "e_bill"),
    ("IWB Industrielle Werke Basel", ("iwb industrielle werke basel",), "e_bill"),
    ("Finanzverwaltung", ("finanzverwaltung",), "e_bill"),
    ("Universitatsspital Basel", ("universitatsspital basel", "universitätsspital basel"), "e_bill"),
    ("SwissCaution", ("swisscaution", "sc swisscaution sa"), "e_bill"),
    ("PAUL Saint Louis", ("paul saint louis", "paul 68300 st louis", "paul;68300 st louis", "paul;68300 saint louis"), "card"),
    ("Swissquote", ("swissquote",), "investment_transfer"),
    ("PostFinance Card Bill", ("credit card statement", "card bill"), "card_bill"),
    ("Cash Withdrawal", ("atm withdrawal", "bancomat withdrawal", "cash withdrawal"), "cash"),
)


def normalize_merchant(transaction: NormalizedTransaction) -> MerchantNormalizationResult:
    description = transaction.raw_description.strip()
    lowered = description.lower()
    payment_type = _infer_payment_type(lowered, transaction.row_type)

    for canonical, keywords, forced_type in MERCHANT_PATTERNS:
        if any(keyword in lowered for keyword in keywords):
            return MerchantNormalizationResult(canonical_merchant=canonical, payment_type=forced_type)

    merchant = _strip_noise(description)
    if not merchant:
        merchant = transaction.counterparty_guess.strip() or "Unknown"

    return MerchantNormalizationResult(canonical_merchant=merchant, payment_type=payment_type)


def _infer_payment_type(description: str, row_type: str) -> str:
    if "e-bill" in description or "ebill" in description:
        return "e_bill"
    if "standing order" in description:
        return "standing_order"
    if "direct debit" in description or "lsv" in description:
        return "direct_debit"
    if "debit card" in description or "pos" in description:
        return "card"
    if "salary" in description or "lohn" in description or row_type == "credit":
        return "salary"
    if row_type == "cash_withdrawal":
        return "cash"
    if row_type == "standing_order":
        return "standing_order"
    if row_type == "service_fee":
        return "fee"
    if row_type == "opening_balance":
        return "opening_balance"
    return "transfer"


def _strip_noise(description: str) -> str:
    cleaned = description
    cleaned = re.sub(r"\b\d{2}\.\d{2}\.\d{4}\b", " ", cleaned)
    cleaned = re.sub(r"\bCH\d{2}[A-Z0-9 ]+\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\b(?:ref|reference|iban|konto|account|transaction|tx)\b[:# ]*[A-Z0-9-]+",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:debit card payment|credit card statement|standing order|payment order|paynet order|e-bill|direct debit)\b",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"[^A-Za-z0-9&/ ]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -|/")
    if not cleaned:
        return ""
    return " ".join(part.capitalize() if not part.isupper() else part for part in cleaned.split()[:4])
