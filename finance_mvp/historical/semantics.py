from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from finance_mvp.domain.models import FinancialSemanticsRecord, HistoricalAccount, MonthlyAccountSummary

ZERO = Decimal("0.00")
FINANCIAL_ROLES = (
    "income",
    "expense",
    "transfer",
    "credit_card_payment",
    "investment",
    "fee",
    "tax",
    "cash_withdrawal",
    "refund",
    "unknown",
)

_SALARY_KEYWORDS = ("salary", "lohn", "payroll", "bonus", "wage")
_REFUND_KEYWORDS = ("refund", "rueckerstattung", "rückerstattung", "chargeback", "reversal", "credit note")
_TRANSFER_KEYWORDS = (
    "transfer",
    "kontoübertrag",
    "konto ubertrag",
    "internal transfer",
    "account transfer",
    "own account",
    "zwischenkonto",
)
_CARD_PAYMENT_KEYWORDS = (
    "credit card bill",
    "card bill",
    "visa bill",
    "mastercard bill",
    "viseca",
    "swisscard",
    "credit card payment",
)
_INVESTMENT_KEYWORDS = (
    "investment",
    "broker",
    "portfolio",
    "securities",
    "trading",
    "interactive brokers",
    "degiro",
    "saxo",
)
_FEE_KEYWORDS = ("fee", "gebuehr", "gebühr", "service charge", "commission", "account fee")
_TAX_KEYWORDS = ("tax", "steuer", "finanzverwaltung", "serafe")
_CASH_KEYWORDS = ("cash withdrawal", "atm withdrawal", "postomat", "atm", "cash")

_FIXED_RECURRING_CATEGORIES = {"Housing", "Insurance", "Utilities", "Health"}
_VARIABLE_RECURRING_CATEGORIES = {"Groceries", "Transport"}
_DISCRETIONARY_CATEGORIES = {"Dining", "Shopping", "Cash", "Other"}


def classify_historical_transaction(account_id: int, row) -> FinancialSemanticsRecord:
    amount = _decimal(row["signed_amount"])
    description = str(row["raw_description"] or "")
    description_lc = description.lower()
    category = row["category"]
    subcategory = row["subcategory"]
    canonical_merchant = row["canonical_merchant"]
    payment_type = row["payment_type"]
    row_type = str(row["row_type"] or "")
    excluded_from_analytics = bool(row["excluded_from_analytics"])

    if row_type == "opening_balance" or excluded_from_analytics:
        return _semantics_record(
            account_id=account_id,
            row=row,
            amount=amount,
            financial_role="unknown",
            planning_role="ignore_for_budget",
            semantic_source="rule_based",
            semantic_reason="excluded_or_opening_balance",
            semantic_detail="Opening balance or analytics-excluded row kept out of operating summaries",
        )

    if amount > ZERO and _looks_like_refund(category, subcategory, canonical_merchant, description_lc):
        return _semantics_record(
            account_id=account_id,
            row=row,
            amount=amount,
            financial_role="refund",
            planning_role="ignore_for_budget",
            semantic_source="rule_based",
            semantic_reason="refund_signal_detected",
            semantic_detail="Positive credit matched refund category, merchant, or description keywords",
        )

    if _looks_like_credit_card_payment(category, subcategory, canonical_merchant, payment_type, description_lc):
        return _semantics_record(
            account_id=account_id,
            row=row,
            amount=amount,
            financial_role="credit_card_payment",
            planning_role="settlement",
            semantic_source="rule_based",
            semantic_reason="credit_card_settlement_signal",
            semantic_detail="Transfer-like card bill settlement kept separate from operating spend",
        )

    if _looks_like_investment(category, subcategory, canonical_merchant, description_lc):
        return _semantics_record(
            account_id=account_id,
            row=row,
            amount=amount,
            financial_role="investment",
            planning_role="non_operational",
            semantic_source="rule_based",
            semantic_reason="investment_signal_detected",
            semantic_detail="Investment contribution or settlement separated from operating expenses",
        )

    if amount > ZERO and _looks_like_income(category, subcategory, canonical_merchant, description_lc):
        return _semantics_record(
            account_id=account_id,
            row=row,
            amount=amount,
            financial_role="income",
            planning_role=_income_planning_role(category, subcategory, description_lc),
            semantic_source="rule_based",
            semantic_reason="income_signal_detected",
            semantic_detail="Positive credit matched salary or income signals",
        )

    if _looks_like_fee(category, subcategory, payment_type, description_lc):
        return _semantics_record(
            account_id=account_id,
            row=row,
            amount=amount,
            financial_role="fee",
            planning_role="non_operational",
            semantic_source="rule_based",
            semantic_reason="fee_signal_detected",
            semantic_detail="Fee-like transaction isolated from normal spending totals",
        )

    if _looks_like_tax(category, subcategory, canonical_merchant, description_lc):
        return _semantics_record(
            account_id=account_id,
            row=row,
            amount=amount,
            financial_role="tax",
            planning_role="non_operational",
            semantic_source="rule_based",
            semantic_reason="tax_signal_detected",
            semantic_detail="Tax-like payment classified separately from regular expenses",
        )

    if _looks_like_cash_withdrawal(row_type, category, payment_type, canonical_merchant, description_lc):
        return _semantics_record(
            account_id=account_id,
            row=row,
            amount=amount,
            financial_role="cash_withdrawal",
            planning_role="ignore_for_budget",
            semantic_source="rule_based",
            semantic_reason="cash_withdrawal_signal_detected",
            semantic_detail="Cash withdrawal is tracked separately to avoid treating it as direct merchant spend",
        )

    if _looks_like_transfer(category, subcategory, canonical_merchant, payment_type, description_lc):
        return _semantics_record(
            account_id=account_id,
            row=row,
            amount=amount,
            financial_role="transfer",
            planning_role="ignore_for_budget",
            semantic_source="rule_based",
            semantic_reason="transfer_signal_detected",
            semantic_detail="Internal transfer or account-to-account movement excluded from operating cashflow",
        )

    if amount < ZERO:
        return _semantics_record(
            account_id=account_id,
            row=row,
            amount=amount,
            financial_role="expense",
            planning_role=_expense_planning_role(category, subcategory, description_lc),
            semantic_source="inferred_local",
            semantic_reason="default_negative_outflow",
            semantic_detail="Negative reconciled outflow treated as normal expense after higher-priority semantic checks",
        )

    if amount > ZERO:
        return _semantics_record(
            account_id=account_id,
            row=row,
            amount=amount,
            financial_role="income",
            planning_role="unknown",
            semantic_source="inferred_local",
            semantic_reason="default_positive_inflow",
            semantic_detail="Positive reconciled inflow without a stronger semantic signal",
        )

    return _semantics_record(
        account_id=account_id,
        row=row,
        amount=amount,
        financial_role="unknown",
        planning_role="unknown",
        semantic_source="inferred_local",
        semantic_reason="no_semantic_signal",
        semantic_detail="No deterministic semantic mapping matched this transaction",
    )


def summarize_monthly_account(
    account: HistoricalAccount,
    rows,
    semantics_by_transaction_id: dict[int, FinancialSemanticsRecord],
) -> tuple[MonthlyAccountSummary, ...]:
    monthly_totals: dict[str, dict[str, object]] = {}
    for row in rows:
        transaction_id = int(row["historical_transaction_id"])
        semantics = semantics_by_transaction_id.get(transaction_id)
        if semantics is None:
            continue
        month = _resolve_month(row)
        if month is None:
            continue
        bucket = monthly_totals.setdefault(
            month,
            {
                "income": ZERO,
                "expense": ZERO,
                "transfer": ZERO,
                "credit_card_payment": ZERO,
                "investment": ZERO,
                "fee": ZERO,
                "tax": ZERO,
                "cash_withdrawal": ZERO,
                "refund": ZERO,
                "transaction_count": 0,
                "category_totals": defaultdict(lambda: ZERO),
            },
        )
        magnitude = abs(_decimal(row["signed_amount"]))
        role = semantics.financial_role
        if role == "income":
            bucket["income"] += magnitude
        elif role == "expense":
            bucket["expense"] += magnitude
        elif role == "transfer":
            bucket["transfer"] += magnitude
        elif role == "credit_card_payment":
            bucket["credit_card_payment"] += magnitude
        elif role == "investment":
            bucket["investment"] += magnitude
        elif role == "fee":
            bucket["fee"] += magnitude
        elif role == "tax":
            bucket["tax"] += magnitude
        elif role == "cash_withdrawal":
            bucket["cash_withdrawal"] += magnitude
        elif role == "refund":
            bucket["refund"] += magnitude
        bucket["transaction_count"] += 1
        if role == "expense":
            category_name = str(row["category"] or "Uncategorized")
            bucket["category_totals"][category_name] += magnitude

    summaries: list[MonthlyAccountSummary] = []
    for month, bucket in sorted(monthly_totals.items()):
        category_totals = bucket["category_totals"]
        top_categories = tuple(
            sorted(category_totals.items(), key=lambda item: (-item[1], item[0]))[:5]
        )
        summaries.append(
            MonthlyAccountSummary(
                month=month,
                account_id=account.account_id,
                account_display=account.display_name,
                currency=account.currency,
                total_income=bucket["income"],
                total_expense=bucket["expense"],
                total_transfers=bucket["transfer"],
                total_credit_card_payments=bucket["credit_card_payment"],
                total_investments=bucket["investment"],
                total_fees=bucket["fee"],
                total_taxes=bucket["tax"],
                total_cash_withdrawals=bucket["cash_withdrawal"],
                total_refunds=bucket["refund"],
                net_operating_cashflow=(
                    bucket["income"]
                    + bucket["refund"]
                    - bucket["expense"]
                    - bucket["fee"]
                    - bucket["tax"]
                ),
                transaction_count=int(bucket["transaction_count"]),
                top_categories=top_categories,
            )
        )
    return tuple(summaries)


def _semantics_record(
    *,
    account_id: int,
    row,
    amount: Decimal,
    financial_role: str,
    planning_role: str,
    semantic_source: str,
    semantic_reason: str,
    semantic_detail: str,
) -> FinancialSemanticsRecord:
    return FinancialSemanticsRecord(
        historical_transaction_id=int(row["historical_transaction_id"]),
        account_id=account_id,
        source_row_number=int(row["source_row_number"]),
        booking_date=_parse_date(row["booking_date"]),
        value_date=_parse_date(row["value_date"]),
        trade_date=_parse_date(row["trade_date"]),
        raw_description=str(row["raw_description"] or ""),
        signed_amount=amount,
        category=row["category"],
        subcategory=row["subcategory"],
        canonical_merchant=row["canonical_merchant"],
        payment_type=row["payment_type"],
        financial_role=financial_role,
        planning_role=planning_role,
        semantic_source=semantic_source,
        semantic_reason=semantic_reason,
        semantic_detail=semantic_detail,
    )


def manual_override_planning_role(financial_role: str, fallback: str) -> str:
    role = str(financial_role or "").strip()
    if role == "income":
        return "fixed_recurring" if fallback == "fixed_recurring" else "unknown"
    if role == "expense":
        return fallback if fallback in {"fixed_recurring", "variable_recurring", "discretionary"} else "unknown"
    if role == "transfer":
        return "ignore_for_budget"
    if role == "credit_card_payment":
        return "settlement"
    if role in {"investment", "fee", "tax"}:
        return "non_operational"
    if role == "cash_withdrawal":
        return "ignore_for_budget"
    if role == "refund":
        return "ignore_for_budget"
    return "unknown"


def _looks_like_income(category, subcategory, canonical_merchant, description_lc: str) -> bool:
    category_text = _fold_text(category)
    subcategory_text = _fold_text(subcategory)
    merchant_text = _fold_text(canonical_merchant)
    if category_text == "income" or subcategory_text == "salary":
        return True
    return any(keyword in " ".join((description_lc, merchant_text)) for keyword in _SALARY_KEYWORDS)


def _looks_like_refund(category, subcategory, canonical_merchant, description_lc: str) -> bool:
    category_text = _fold_text(category)
    subcategory_text = _fold_text(subcategory)
    merchant_text = _fold_text(canonical_merchant)
    if category_text == "refunds" or subcategory_text == "refund":
        return True
    combined = " ".join((description_lc, merchant_text))
    return any(keyword in combined for keyword in _REFUND_KEYWORDS)


def _looks_like_transfer(category, subcategory, canonical_merchant, payment_type, description_lc: str) -> bool:
    category_text = _fold_text(category)
    subcategory_text = _fold_text(subcategory)
    merchant_text = _fold_text(canonical_merchant)
    payment_text = _fold_text(payment_type)
    if category_text == "transfers" or subcategory_text in {"internal transfer", "account transfer"}:
        return True
    combined = " ".join((description_lc, merchant_text))
    return payment_text in {"transfer", "internal_transfer"} or any(keyword in combined for keyword in _TRANSFER_KEYWORDS)


def _looks_like_credit_card_payment(category, subcategory, canonical_merchant, payment_type, description_lc: str) -> bool:
    category_text = _fold_text(category)
    subcategory_text = _fold_text(subcategory)
    merchant_text = _fold_text(canonical_merchant)
    payment_text = _fold_text(payment_type)
    combined = " ".join((description_lc, merchant_text, payment_text))
    if subcategory_text in {"card payment", "credit card payment", "credit card bill"}:
        return True
    if category_text == "transfers" and "card" in combined:
        return True
    return any(keyword in combined for keyword in _CARD_PAYMENT_KEYWORDS)


def _looks_like_investment(category, subcategory, canonical_merchant, description_lc: str) -> bool:
    combined = " ".join((_fold_text(category), _fold_text(subcategory), _fold_text(canonical_merchant), description_lc))
    return "invest" in combined or any(keyword in combined for keyword in _INVESTMENT_KEYWORDS)


def _looks_like_fee(category, subcategory, payment_type, description_lc: str) -> bool:
    combined = " ".join((_fold_text(category), _fold_text(subcategory), _fold_text(payment_type), description_lc))
    return _fold_text(category) == "fees" or _fold_text(payment_type) == "fee" or any(
        keyword in combined for keyword in _FEE_KEYWORDS
    )


def _looks_like_tax(category, subcategory, canonical_merchant, description_lc: str) -> bool:
    combined = " ".join((_fold_text(category), _fold_text(subcategory), _fold_text(canonical_merchant), description_lc))
    return _fold_text(category) == "taxes" or any(keyword in combined for keyword in _TAX_KEYWORDS)


def _looks_like_cash_withdrawal(row_type: str, category, payment_type, canonical_merchant, description_lc: str) -> bool:
    if row_type == "cash_withdrawal":
        return True
    combined = " ".join((_fold_text(category), _fold_text(payment_type), _fold_text(canonical_merchant), description_lc))
    return _fold_text(payment_type) == "cash" or any(keyword in combined for keyword in _CASH_KEYWORDS)


def _income_planning_role(category, subcategory, description_lc: str) -> str:
    category_text = _fold_text(category)
    subcategory_text = _fold_text(subcategory)
    if category_text == "income" or subcategory_text == "salary":
        return "fixed_recurring"
    if any(keyword in description_lc for keyword in _SALARY_KEYWORDS):
        return "fixed_recurring"
    return "unknown"


def _expense_planning_role(category, subcategory, description_lc: str) -> str:
    category_text = _title_case(category)
    subcategory_text = _fold_text(subcategory)
    if category_text in _FIXED_RECURRING_CATEGORIES:
        return "fixed_recurring"
    if category_text in _VARIABLE_RECURRING_CATEGORIES:
        return "variable_recurring"
    if category_text in _DISCRETIONARY_CATEGORIES:
        return "discretionary"
    if any(keyword in description_lc for keyword in ("rent", "subscription", "insurance", "mobile", "internet")):
        return "fixed_recurring"
    if subcategory_text in {"public transport", "groceries"}:
        return "variable_recurring"
    return "unknown"


def _resolve_month(row) -> str | None:
    value = _parse_date(row["value_date"]) or _parse_date(row["booking_date"]) or _parse_date(row["trade_date"])
    if value is None:
        return None
    return value.strftime("%Y-%m")


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(str(value))


def _decimal(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _fold_text(value) -> str:
    return " ".join(str(value or "").lower().split())


def _title_case(value) -> str:
    return str(value or "").strip().title()
