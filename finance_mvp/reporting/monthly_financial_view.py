from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from finance_mvp.historical.financial_policy import (
    MONTHLY_FINANCIAL_VIEW_FIELDS,
    apply_financial_policy,
    empty_monthly_financial_bucket,
)


def build_monthly_financial_view_rows(
    *,
    account_id: int,
    account_display: str,
    currency: str | None,
    historical_rows,
    semantics_rows,
) -> list[dict[str, object]]:
    semantics_by_transaction_id = {
        int(item["historical_transaction_id"]): item
        for item in semantics_rows
    }
    grouped: dict[str, dict[str, object]] = {}

    for row in historical_rows:
        transaction_id = int(row["historical_transaction_id"])
        semantics = semantics_by_transaction_id.get(transaction_id)
        if semantics is None:
            continue
        month_key = _resolve_month_key(row)
        if month_key is None:
            continue
        bucket = grouped.setdefault(month_key, empty_monthly_financial_bucket())
        apply_financial_policy(
            bucket,
            signed_amount=Decimal(str(row["signed_amount"] or "0.00")),
            financial_role=str(semantics["financial_role"] or "unknown"),
            row_type=str(row["row_type"] or ""),
            excluded_from_analytics=bool(row["excluded_from_analytics"]),
            raw_description=str(row["raw_description"] or ""),
            semantic_reason=str(semantics["semantic_reason"] or ""),
        )

    payload: list[dict[str, object]] = []
    for month_key in sorted(grouped):
        bucket = grouped[month_key]
        payload.append(
            {
                "month_key": month_key,
                "account_id": account_id,
                "account_display": account_display,
                "currency": currency,
                "transaction_count": int(bucket["transaction_count"]),
                "structural_row_count": int(bucket["structural_row_count"]),
                "total_income": _decimal_text(bucket["total_income"]),
                "total_real_spending": _decimal_text(bucket["total_real_spending"]),
                "total_transfer_in": _decimal_text(bucket["total_transfer_in"]),
                "total_transfer_out": _decimal_text(bucket["total_transfer_out"]),
                "total_credit_card_payments": _decimal_text(bucket["total_credit_card_payments"]),
                "total_investments": _decimal_text(bucket["total_investments"]),
                "total_fees": _decimal_text(bucket["total_fees"]),
                "total_taxes": _decimal_text(bucket["total_taxes"]),
                "total_refunds": _decimal_text(bucket["total_refunds"]),
                "total_cash_withdrawals": _decimal_text(bucket["total_cash_withdrawals"]),
                "total_unknown_inflow": _decimal_text(bucket["total_unknown_inflow"]),
                "total_unknown_outflow": _decimal_text(bucket["total_unknown_outflow"]),
                "total_structural_inflow": _decimal_text(bucket["total_structural_inflow"]),
                "total_structural_outflow": _decimal_text(bucket["total_structural_outflow"]),
                "gross_cash_in": _decimal_text(bucket["gross_cash_in"]),
                "gross_cash_out": _decimal_text(bucket["gross_cash_out"]),
                "net_cash_flow": _decimal_text(bucket["net_cash_flow"]),
                "net_spending": _decimal_text(bucket["net_spending"]),
                "budget_relevant_spending": _decimal_text(bucket["budget_relevant_spending"]),
                "financial_role_counts": dict(sorted(bucket["financial_role_counts"].items())),
            }
        )
    return payload


def write_monthly_financial_view_json(path: Path, rows: list[dict[str, object]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "fields": list(MONTHLY_FINANCIAL_VIEW_FIELDS),
        "rows": rows,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def _resolve_month_key(row) -> str | None:
    for field_name in ("value_date", "booking_date", "trade_date"):
        value = str(row[field_name] or "").strip()
        if value:
            return value[:7]
    return None


def _decimal_text(value: object) -> str:
    return f"{Decimal(str(value or '0.00')):.2f}"
