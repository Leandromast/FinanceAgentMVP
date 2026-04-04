from __future__ import annotations

from decimal import Decimal
import re

from finance_mvp.categorization.heuristics import rule_supports_amount
from finance_mvp.domain.models import CategoryRule, NormalizedTransaction, RuleCondition


SUPPORTED_RULE_OPERATORS = {
    "equals",
    "contains",
    "regex",
    "greater_or_equal",
    "less_or_equal",
    "between",
}


def match_rule(
    transaction: NormalizedTransaction,
    canonical_merchant: str,
    payment_type: str,
    rules: tuple[CategoryRule, ...],
    is_recurring_candidate: bool,
) -> CategoryRule | None:
    lowered_description = transaction.raw_description.lower()
    lowered_merchant = canonical_merchant.lower()

    for rule in sorted(rules, key=lambda item: (item.priority, item.rule_id or 0)):
        if not rule.is_active:
            continue
        if rule.payment_type and rule.payment_type != payment_type:
            continue
        if rule.recurring_only and not is_recurring_candidate:
            continue
        if not rule_supports_amount(rule, transaction.signed_amount):
            continue

        conditions = rule.conditions or _legacy_rule_conditions(rule)
        if conditions and all(
            _condition_matches(
                condition=condition,
                transaction=transaction,
                canonical_merchant=canonical_merchant,
                payment_type=payment_type,
                lowered_description=lowered_description,
                lowered_merchant=lowered_merchant,
            )
            for condition in conditions
        ):
            return rule
        if not conditions and rule.match_type == "amount_range":
            return rule
    return None


def _legacy_rule_conditions(rule: CategoryRule) -> tuple[RuleCondition, ...]:
    conditions: list[RuleCondition] = []
    if rule.match_type == "exact":
        conditions.append(RuleCondition(field_name="canonical_merchant", operator="equals", value=rule.pattern))
    elif rule.match_type == "contains":
        conditions.append(RuleCondition(field_name="raw_description", operator="contains", value=rule.pattern))
    elif rule.match_type == "regex":
        conditions.append(RuleCondition(field_name="raw_description", operator="regex", value=rule.pattern))
    elif rule.match_type == "payment_type":
        conditions.append(RuleCondition(field_name="payment_type", operator="equals", value=rule.pattern))
    if rule.amount_min is not None and rule.amount_max is not None:
        conditions.append(RuleCondition("signed_amount", "between", value_min=rule.amount_min, value_max=rule.amount_max))
    elif rule.amount_min is not None:
        conditions.append(RuleCondition("signed_amount", "greater_or_equal", value_min=rule.amount_min))
    elif rule.amount_max is not None:
        conditions.append(RuleCondition("signed_amount", "less_or_equal", value_max=rule.amount_max))
    return tuple(conditions)


def _condition_matches(
    *,
    condition: RuleCondition,
    transaction: NormalizedTransaction,
    canonical_merchant: str,
    payment_type: str,
    lowered_description: str,
    lowered_merchant: str,
) -> bool:
    if condition.operator not in SUPPORTED_RULE_OPERATORS:
        return False

    field_name = condition.field_name
    if field_name == "canonical_merchant":
        current_value = canonical_merchant
        lowered_value = lowered_merchant
    elif field_name == "raw_description":
        current_value = transaction.raw_description
        lowered_value = lowered_description
    elif field_name == "payment_type":
        current_value = payment_type
        lowered_value = payment_type.lower()
    elif field_name == "signed_amount":
        return _numeric_condition_matches(condition, transaction.signed_amount)
    else:
        return False

    target_value = condition.value or ""
    if condition.operator == "equals":
        return lowered_value == target_value.lower()
    if condition.operator == "contains":
        return target_value.lower() in lowered_value
    if condition.operator == "regex":
        return re.search(target_value, current_value, re.IGNORECASE) is not None
    return False


def _numeric_condition_matches(condition: RuleCondition, amount: Decimal) -> bool:
    absolute_amount = abs(amount)
    if condition.operator == "greater_or_equal":
        threshold = condition.value_min or _parse_decimal(condition.value)
        return threshold is not None and absolute_amount >= threshold
    if condition.operator == "less_or_equal":
        threshold = condition.value_max or _parse_decimal(condition.value)
        return threshold is not None and absolute_amount <= threshold
    if condition.operator == "between":
        lower = condition.value_min
        upper = condition.value_max
        return lower is not None and upper is not None and lower <= absolute_amount <= upper
    return False


def _parse_decimal(value: str) -> Decimal | None:
    if not value:
        return None
    try:
        return Decimal(value)
    except Exception:
        return None


def fallback_category_for_transaction(transaction: NormalizedTransaction, payment_type: str) -> tuple[str, str, Decimal, str]:
    lowered = transaction.raw_description.lower()
    if transaction.row_type == "opening_balance":
        return ("Transfers", "Opening Balance", Decimal("1.00"), "opening_balance")
    if transaction.signed_amount > Decimal("0.00") and ("salary" in lowered or "lohn" in lowered):
        return ("Income", "Salary", Decimal("0.95"), "heuristic")
    if payment_type == "cash":
        return ("Cash", "", Decimal("0.90"), "heuristic")
    if payment_type == "fee" or transaction.row_type == "service_fee":
        return ("Fees", "", Decimal("0.90"), "heuristic")
    if "migros" in lowered or "coop" in lowered or "lidl" in lowered or "aldi" in lowered:
        return ("Groceries", "", Decimal("0.88"), "heuristic")
    if "restaurant" in lowered or "cafe" in lowered or "coffee" in lowered:
        return ("Dining", "", Decimal("0.72"), "heuristic")
    if "transfer" in lowered or payment_type == "transfer":
        return ("Transfers", "", Decimal("0.55"), "heuristic")
    return ("Other", "Uncategorized", Decimal("0.00"), "uncategorized")
