from __future__ import annotations

from decimal import Decimal

from finance_mvp.domain.models import Anomaly, NormalizedTransaction, ReconciliationRow, StatementMetadata, Transaction


OPENING_KEYWORDS = ("balance brought forward",)
FEE_KEYWORDS = ("balance closing of service prices", "service prices")
CASH_KEYWORDS = ("atm withdrawal", "bancomat withdrawal", "cash withdrawal")
CARD_KEYWORDS = ("debit card payment", "credit card statement", "direct debit")
SALARY_KEYWORDS = ("lohn/gehalt", "salary")


def normalize_transactions(transactions: tuple[Transaction, ...]) -> tuple[NormalizedTransaction, ...]:
    normalized: list[NormalizedTransaction] = []
    for index, transaction in enumerate(transactions):
        raw_description = " | ".join(
            part for part in (transaction.description_1, transaction.description_2, transaction.description_3) if part
        )
        signed_amount = transaction.credit if transaction.credit != Decimal("0.00") else transaction.debit
        row_type = _classify_row(raw_description)
        normalized.append(
            NormalizedTransaction(
                source_row_number=transaction.source_row_number,
                booking_date=transaction.booking_date,
                value_date=transaction.value_date,
                trade_date=transaction.trade_date,
                raw_description=raw_description,
                counterparty_guess=_counterparty_guess(transaction.description_1),
                debit=transaction.debit,
                credit=transaction.credit,
                signed_amount=signed_amount,
                running_balance=transaction.running_balance,
                row_type=row_type,
                transaction_number=transaction.transaction_number,
                excluded_from_analytics=row_type == "opening_balance",
                original_order_index=index,
            )
        )
    return tuple(normalized)


def reconcile_transactions(
    metadata: StatementMetadata, transactions: tuple[NormalizedTransaction, ...]
) -> tuple[tuple[ReconciliationRow, ...], tuple[Anomaly, ...]]:
    ordered = sorted(transactions, key=_chronological_sort_key)
    anomalies: list[Anomaly] = []
    seen_transaction_numbers: set[str] = set()
    row_by_id: dict[int, ReconciliationRow] = {}
    previous_balance = metadata.opening_balance

    for transaction in ordered:
        if transaction.transaction_number:
            if transaction.transaction_number in seen_transaction_numbers:
                anomalies.append(
                    Anomaly(
                        category="duplicate_transaction_number",
                        severity="medium",
                        source_row_number=transaction.source_row_number,
                        transaction_number=transaction.transaction_number,
                        message=f"Duplicate transaction number {transaction.transaction_number}",
                    )
                )
            seen_transaction_numbers.add(transaction.transaction_number)

        expected_balance = None if previous_balance is None else previous_balance + transaction.signed_amount
        difference = None
        status = "missing_balance"
        if transaction.running_balance is not None and expected_balance is not None:
            difference = transaction.running_balance - expected_balance
            status = "matched" if difference == Decimal("0.00") else "mismatch"
        elif transaction.running_balance is None:
            anomalies.append(
                Anomaly(
                    category="missing_running_balance",
                    severity="high",
                    source_row_number=transaction.source_row_number,
                    transaction_number=transaction.transaction_number,
                    message="Transaction has no running balance.",
                )
            )
        else:
            status = "not_checked"

        if status == "mismatch":
            anomalies.append(
                Anomaly(
                    category="reconciliation_mismatch",
                    severity="high",
                    source_row_number=transaction.source_row_number,
                    transaction_number=transaction.transaction_number,
                    message=(
                        f"Expected running balance {expected_balance:.2f} but found "
                        f"{transaction.running_balance:.2f}."
                    ),
                )
            )

        if transaction.row_type == "opening_balance" and transaction.signed_amount < Decimal("0.00"):
            anomalies.append(
                Anomaly(
                    category="opening_balance_negative",
                    severity="medium",
                    source_row_number=transaction.source_row_number,
                    transaction_number=transaction.transaction_number,
                    message="Opening balance row has a negative signed amount.",
                )
            )

        row = ReconciliationRow(
            transaction=transaction,
            expected_balance=expected_balance,
            reconciliation_difference=difference,
            reconciliation_status=status,
        )
        row_by_id[transaction.original_order_index] = row
        if transaction.running_balance is not None:
            previous_balance = transaction.running_balance

    for transaction in transactions:
        if not transaction.booking_date and not transaction.value_date:
            anomalies.append(
                Anomaly(
                    category="missing_dates",
                    severity="medium",
                    source_row_number=transaction.source_row_number,
                    transaction_number=transaction.transaction_number,
                    message="Transaction is missing both booking date and value date.",
                )
            )

    rows = tuple(row_by_id[index] for index in range(len(transactions)))
    return rows, tuple(anomalies)


def _chronological_sort_key(transaction: NormalizedTransaction) -> tuple:
    return (
        transaction.trade_date or transaction.value_date or transaction.booking_date,
        -transaction.source_row_number,
    )


def _classify_row(description: str) -> str:
    text = description.lower()
    if any(keyword in text for keyword in OPENING_KEYWORDS):
        return "opening_balance"
    if any(keyword in text for keyword in FEE_KEYWORDS):
        return "service_fee"
    if any(keyword in text for keyword in CASH_KEYWORDS):
        return "cash_withdrawal"
    if "standing order" in text:
        return "standing_order"
    if "paynet order" in text or "payment order" in text or "e-bill" in text:
        return "payment"
    if any(keyword in text for keyword in CARD_KEYWORDS):
        return "card_or_direct_debit"
    if "credit" in text or any(keyword in text for keyword in SALARY_KEYWORDS):
        return "credit"
    return "other"


def _counterparty_guess(description_1: str) -> str:
    if not description_1:
        return ""
    return description_1.split(";")[0].strip()
