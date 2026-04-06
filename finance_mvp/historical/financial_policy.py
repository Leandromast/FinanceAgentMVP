from __future__ import annotations

from decimal import Decimal

ZERO = Decimal("0.00")

MONTHLY_FINANCIAL_VIEW_FIELDS = (
    "month_key",
    "account_id",
    "account_display",
    "currency",
    "transaction_count",
    "structural_row_count",
    "total_income",
    "total_real_spending",
    "total_transfer_in",
    "total_transfer_out",
    "total_credit_card_payments",
    "total_investments",
    "total_fees",
    "total_taxes",
    "total_refunds",
    "total_cash_withdrawals",
    "total_unknown_inflow",
    "total_unknown_outflow",
    "total_structural_inflow",
    "total_structural_outflow",
    "gross_cash_in",
    "gross_cash_out",
    "net_cash_flow",
    "net_spending",
    "budget_relevant_spending",
)


def empty_monthly_financial_bucket() -> dict[str, object]:
    return {
        "transaction_count": 0,
        "structural_row_count": 0,
        "total_income": ZERO,
        "total_real_spending": ZERO,
        "total_transfer_in": ZERO,
        "total_transfer_out": ZERO,
        "total_credit_card_payments": ZERO,
        "total_investments": ZERO,
        "total_fees": ZERO,
        "total_taxes": ZERO,
        "total_refunds": ZERO,
        "total_cash_withdrawals": ZERO,
        "total_unknown_inflow": ZERO,
        "total_unknown_outflow": ZERO,
        "total_structural_inflow": ZERO,
        "total_structural_outflow": ZERO,
        "gross_cash_in": ZERO,
        "gross_cash_out": ZERO,
        "net_cash_flow": ZERO,
        "net_spending": ZERO,
        "budget_relevant_spending": ZERO,
        "financial_role_counts": {},
    }


def apply_financial_policy(
    bucket: dict[str, object],
    *,
    signed_amount: Decimal,
    financial_role: str,
    row_type: str = "",
    excluded_from_analytics: bool = False,
    raw_description: str = "",
    semantic_reason: str = "",
) -> None:
    role = str(financial_role or "").strip() or "unknown"
    normalized_row_type = str(row_type or "").strip()
    normalized_semantic_reason = str(semantic_reason or "").strip()
    description_lc = " ".join(str(raw_description or "").lower().split())
    magnitude = abs(signed_amount)

    bucket["transaction_count"] += 1
    if _is_structural_row(
        row_type=normalized_row_type,
        excluded_from_analytics=excluded_from_analytics,
        raw_description=description_lc,
        semantic_reason=normalized_semantic_reason,
    ):
        bucket["structural_row_count"] += 1
        if signed_amount >= ZERO:
            bucket["total_structural_inflow"] += signed_amount
        else:
            bucket["total_structural_outflow"] += magnitude
        return

    role_counts = bucket["financial_role_counts"]
    role_counts[role] = int(role_counts.get(role, 0)) + 1

    if signed_amount >= ZERO:
        bucket["gross_cash_in"] += signed_amount
    else:
        bucket["gross_cash_out"] += magnitude
    bucket["net_cash_flow"] += signed_amount

    if role == "income":
        bucket["total_income"] += max(signed_amount, ZERO)
        return

    if role == "expense":
        bucket["total_real_spending"] += magnitude
        bucket["net_spending"] += magnitude
        bucket["budget_relevant_spending"] += magnitude
        return

    if role == "transfer":
        if signed_amount >= ZERO:
            bucket["total_transfer_in"] += signed_amount
        else:
            bucket["total_transfer_out"] += magnitude
        return

    if role == "credit_card_payment":
        bucket["total_credit_card_payments"] += magnitude
        return

    if role == "investment":
        bucket["total_investments"] += magnitude
        return

    if role == "fee":
        bucket["total_fees"] += magnitude
        bucket["net_spending"] += magnitude
        return

    if role == "tax":
        bucket["total_taxes"] += magnitude
        bucket["net_spending"] += magnitude
        return

    if role == "refund":
        refund_amount = max(signed_amount, ZERO)
        bucket["total_refunds"] += refund_amount
        bucket["net_spending"] -= refund_amount
        bucket["budget_relevant_spending"] -= refund_amount
        return

    if role == "cash_withdrawal":
        bucket["total_cash_withdrawals"] += magnitude
        return

    if signed_amount >= ZERO:
        bucket["total_unknown_inflow"] += signed_amount
    else:
        bucket["total_unknown_outflow"] += magnitude


def _is_structural_row(
    *,
    row_type: str,
    excluded_from_analytics: bool,
    raw_description: str,
    semantic_reason: str,
) -> bool:
    return (
        row_type == "opening_balance"
        or excluded_from_analytics
        or semantic_reason == "excluded_or_opening_balance"
        or "balance brought forward" in raw_description
        or raw_description.startswith("opening balance")
        or "carry forward" in raw_description
        or "carry-forward" in raw_description
    )
