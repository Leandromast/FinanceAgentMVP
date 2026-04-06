from __future__ import annotations

import csv
import re
from decimal import Decimal
from pathlib import Path

SENSITIVE_ROLE_POINTS = {
    "unknown": 45,
    "transfer": 20,
    "investment": 18,
    "credit_card_payment": 18,
    "tax": 15,
    "cash_withdrawal": 15,
    "fee": 12,
}

CONSUMPTION_CATEGORIES = {
    "housing",
    "groceries",
    "dining",
    "shopping",
    "transport",
    "health",
    "utilities",
}

GENERIC_SEMANTIC_REASONS = {
    "",
    "default_negative_outflow",
    "default_positive_inflow",
    "no_semantic_signal",
}

INTERNAL_TRANSFER_PATTERNS = (
    "savings",
    "own account",
    "internal transfer",
    "account transfer",
    "zwischenkonto",
    "card bill",
    "credit card",
    "swisscard",
    "investment",
    "broker",
    "ubs investment foundation",
)

PATTERN_FLAGS = (
    (re.compile(r"\bubs investment foundation\b", re.IGNORECASE), "pattern_ubs_investment_foundation"),
    (re.compile(r"\b(card payment|credit card bill|swisscard|viseca)\b", re.IGNORECASE), "pattern_card_payment"),
    (re.compile(r"\b(finanzverwaltung|steuer|tax office|serafe)\b", re.IGNORECASE), "pattern_tax_office"),
    (re.compile(r"\b(atm|cash withdrawal|postomat)\b", re.IGNORECASE), "pattern_atm"),
)

FIELDNAMES = [
    "transaction_id",
    "batch_id",
    "posted_date",
    "amount",
    "currency",
    "description",
    "raw_description",
    "payment_type",
    "direction",
    "category",
    "subcategory",
    "financial_role",
    "planning_role",
    "semantic_reason",
    "semantic_detail",
    "review_bucket",
    "review_priority_score",
    "review_priority_rank",
    "exclusion_reason",
    "suspicion_score",
    "suspicion_flags",
]

REVIEW_TEMPLATE_FIELDNAMES = [
    "transaction_id",
    "batch_id",
    "posted_date",
    "amount",
    "currency",
    "description",
    "raw_description",
    "payment_type",
    "direction",
    "category",
    "subcategory",
    "financial_role",
    "planning_role",
    "semantic_reason",
    "semantic_detail",
    "review_bucket",
    "review_priority_score",
    "review_priority_rank",
    "review_financial_role",
    "review_note",
]


def build_semantic_suspect_rows(
    history_rows,
    semantics_rows,
    *,
    currency: str | None,
) -> list[dict[str, str]]:
    semantics_by_transaction_id = {
        int(item["historical_transaction_id"]): item
        for item in semantics_rows
    }
    suspects: list[dict[str, str]] = []
    for row in history_rows:
        transaction_id = int(row["historical_transaction_id"])
        semantics = semantics_by_transaction_id.get(transaction_id)
        if semantics is None:
            continue
        suspect = build_semantic_suspect_row(row, semantics, currency=currency)
        if int(suspect["suspicion_score"]) <= 0:
            continue
        suspects.append(suspect)
    suspects.sort(
        key=lambda item: (
            -int(item["review_priority_score"]),
            -int(item["suspicion_score"]),
            -abs(Decimal(item["amount"])),
            str(item["posted_date"]),
            int(item["transaction_id"]),
        )
    )
    for index, suspect in enumerate(suspects, start=1):
        suspect["review_priority_rank"] = str(index)
    return suspects


def write_semantic_suspects_csv(path: Path, rows: list[dict[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)
    return path


def build_semantic_suspect_row(row, semantics, *, currency: str | None) -> dict[str, str]:
    return _build_suspect_row(row, semantics, currency=currency)


def build_semantic_review_candidate_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        dict(row)
        for row in rows
        if row["review_bucket"] in {"manual_review_required", "likely_ok_but_high_value"}
    ]


def write_semantic_review_candidates_csv(path: Path, rows: list[dict[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)
    return path


def build_semantic_review_candidates_template_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    template_rows: list[dict[str, str]] = []
    for row in build_semantic_review_candidate_rows(rows):
        template_row = {fieldname: row.get(fieldname, "") for fieldname in REVIEW_TEMPLATE_FIELDNAMES}
        template_row["review_financial_role"] = ""
        template_row["review_note"] = ""
        template_rows.append(template_row)
    return template_rows


def write_semantic_review_candidates_template_csv(path: Path, rows: list[dict[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_TEMPLATE_FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _build_suspect_row(row, semantics, *, currency: str | None) -> dict[str, str]:
    amount = Decimal(str(row["signed_amount"]))
    abs_amount = abs(amount)
    raw_description = str(row["raw_description"] or "")
    canonical_merchant = str(row["canonical_merchant"] or "").strip()
    description = canonical_merchant or str(row["counterparty_guess"] or "").strip() or raw_description
    category = str(row["category"] or "").strip()
    subcategory = str(row["subcategory"] or "").strip()
    payment_type = str(row["payment_type"] or "").strip()
    financial_role = str(semantics["financial_role"] or "").strip()
    planning_role = str(semantics["planning_role"] or "").strip()
    semantic_reason = str(semantics["semantic_reason"] or "").strip()
    semantic_detail = str(semantics["semantic_detail"] or "").strip()
    description_lc = " ".join((description, raw_description, canonical_merchant)).lower()
    row_type = str(row["row_type"] or "").strip()
    excluded_from_analytics = bool(row["excluded_from_analytics"])

    score = 0
    flags: list[str] = []

    role_points = SENSITIVE_ROLE_POINTS.get(financial_role)
    if role_points is not None:
        score += role_points
        flags.append(f"role_{financial_role}")

    if category and financial_role == "unknown":
        score += 25
        flags.append("categorized_but_financial_role_unknown")

    if _looks_like_consumption(category, subcategory) and financial_role == "transfer":
        score += 35
        flags.append("consumption_category_with_transfer_role")

    high_amount_threshold = _high_amount_threshold(financial_role)
    if high_amount_threshold is not None and abs_amount >= high_amount_threshold:
        score += 15
        flags.append("high_amount_sensitive_role")
        if abs_amount >= high_amount_threshold * 2:
            score += 10
            flags.append("very_high_amount_sensitive_role")

    if semantic_reason in GENERIC_SEMANTIC_REASONS:
        score += 20
        flags.append("generic_or_empty_semantic_reason")

    if payment_type == "transfer" and _looks_like_external_transfer_counterparty(description_lc):
        score += 18
        flags.append("transfer_payment_external_counterparty_signal")

    for pattern, flag in PATTERN_FLAGS:
        if pattern.search(description_lc):
            flags.append(flag)

    unique_flags = sorted(set(flags))
    review_bucket, review_priority_score, exclusion_reason = _classify_review_bucket(
        row_type=row_type,
        excluded_from_analytics=excluded_from_analytics,
        raw_description=raw_description,
        semantic_reason=semantic_reason,
        financial_role=financial_role,
        suspicion_score=score,
        suspicion_flags=unique_flags,
    )
    posted_date = str(row["booking_date"] or row["value_date"] or row["trade_date"] or "")
    return {
        "transaction_id": str(row["historical_transaction_id"]),
        "batch_id": str(row["first_seen_batch_id"]),
        "posted_date": posted_date,
        "amount": f"{amount:.2f}",
        "currency": str(currency or ""),
        "description": description,
        "raw_description": raw_description,
        "payment_type": payment_type,
        "direction": _direction(amount),
        "category": category,
        "subcategory": subcategory,
        "financial_role": financial_role,
        "planning_role": planning_role,
        "semantic_reason": semantic_reason,
        "semantic_detail": semantic_detail,
        "review_bucket": review_bucket,
        "review_priority_score": str(review_priority_score),
        "review_priority_rank": "",
        "exclusion_reason": exclusion_reason,
        "suspicion_score": str(score),
        "suspicion_flags": ";".join(unique_flags),
    }


def _direction(amount: Decimal) -> str:
    if amount > 0:
        return "inflow"
    if amount < 0:
        return "outflow"
    return "neutral"


def _looks_like_consumption(category: str, subcategory: str) -> bool:
    normalized_category = " ".join(category.lower().split())
    normalized_subcategory = " ".join(subcategory.lower().split())
    return normalized_category in CONSUMPTION_CATEGORIES or normalized_subcategory in CONSUMPTION_CATEGORIES


def _high_amount_threshold(financial_role: str) -> Decimal | None:
    if financial_role in {"transfer", "investment", "credit_card_payment", "tax"}:
        return Decimal("500.00")
    if financial_role in {"cash_withdrawal", "fee"}:
        return Decimal("150.00")
    if financial_role == "unknown":
        return Decimal("250.00")
    return None


def _looks_like_external_transfer_counterparty(description_lc: str) -> bool:
    if not description_lc:
        return False
    if any(pattern in description_lc for pattern in INTERNAL_TRANSFER_PATTERNS):
        return False
    if re.search(r"\b(to|from|an|von)\b", description_lc):
        return True
    if re.search(r"\b[a-z]{3,}\s+(ag|gmbh|sa|sarl|ltd)\b", description_lc):
        return True
    return False


def _classify_review_bucket(
    *,
    row_type: str,
    excluded_from_analytics: bool,
    raw_description: str,
    semantic_reason: str,
    financial_role: str,
    suspicion_score: int,
    suspicion_flags: list[str],
) -> tuple[str, int, str]:
    description_lc = " ".join(str(raw_description or "").lower().split())
    flag_set = set(suspicion_flags)
    if (
        row_type == "opening_balance"
        or excluded_from_analytics
        or semantic_reason == "excluded_or_opening_balance"
        or "balance brought forward" in description_lc
        or description_lc.startswith("opening balance")
    ):
        return ("structural_non_review", 0, "structural_opening_balance_or_carry_forward")

    high_value = "high_amount_sensitive_role" in suspicion_flags or "very_high_amount_sensitive_role" in suspicion_flags
    conflict_flags = {
        "categorized_but_financial_role_unknown",
        "consumption_category_with_transfer_role",
        "transfer_payment_external_counterparty_signal",
    }
    if financial_role == "unknown" or any(flag in conflict_flags for flag in suspicion_flags):
        return ("manual_review_required", suspicion_score + 40, "")
    if flag_set and flag_set <= {
        "generic_or_empty_semantic_reason",
        "pattern_card_payment",
        "pattern_atm",
        "pattern_tax_office",
        "pattern_ubs_investment_foundation",
    }:
        return ("diagnostic_only", 5, "generic_default_semantic_assignment")
    if high_value:
        return ("likely_ok_but_high_value", suspicion_score + 15, "")
    return ("known_sensitive_role", suspicion_score, "")
