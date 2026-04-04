from __future__ import annotations

from collections import Counter
from decimal import Decimal

from finance_mvp.domain.models import CategoryRule, NormalizedTransaction


def detect_recurring_merchants(transactions: tuple[NormalizedTransaction, ...], canonical_merchants: tuple[str, ...]) -> set[str]:
    counts: Counter[tuple[str, Decimal]] = Counter()
    for transaction, merchant in zip(transactions, canonical_merchants, strict=False):
        if transaction.excluded_from_analytics or transaction.signed_amount >= Decimal("0.00"):
            continue
        if transaction.booking_date is None:
            continue
        counts[(merchant, abs(transaction.signed_amount))] += 1
    return {merchant for (merchant, _amount), count in counts.items() if count >= 2}


def build_recurring_rule_match(
    transaction: NormalizedTransaction,
    canonical_merchant: str,
    recurring_merchants: set[str],
) -> tuple[str, str, Decimal, str] | None:
    if canonical_merchant not in recurring_merchants:
        return None
    lowered = transaction.raw_description.lower()
    if "concordia" in lowered:
        return ("Insurance", "", Decimal("0.75"), "Recurring insurer payment")
    if "salt" in lowered:
        return ("Utilities", "Telecom", Decimal("0.72"), "Recurring telecom payment")
    if transaction.row_type == "standing_order":
        return ("Housing", "Standing Order", Decimal("0.68"), "Recurring standing order")
    return ("Other", "Recurring", Decimal("0.60"), "Recurring merchant pattern")


def rule_supports_amount(rule: CategoryRule, amount: Decimal) -> bool:
    absolute_amount = abs(amount)
    if rule.amount_min is not None and absolute_amount < rule.amount_min:
        return False
    if rule.amount_max is not None and absolute_amount > rule.amount_max:
        return False
    return True
