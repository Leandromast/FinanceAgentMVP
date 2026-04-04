from __future__ import annotations

from decimal import Decimal

from finance_mvp.domain.models import DocumentComparison, NormalizedTransaction, PdfAuditData, StatementMetadata


def compare_csv_and_pdf(
    metadata: StatementMetadata, transactions: tuple[NormalizedTransaction, ...], pdf_audit: PdfAuditData
) -> DocumentComparison:
    csv_balances = {transaction.running_balance for transaction in transactions if transaction.running_balance is not None}
    pdf_balances = set(pdf_audit.visible_balances)
    missing_in_pdf = tuple(f"{value:.2f}" for value in sorted(csv_balances - pdf_balances))
    extra_in_pdf = tuple(f"{value:.2f}" for value in sorted(pdf_balances - csv_balances))
    opening_rows = [transaction for transaction in transactions if transaction.row_type == "opening_balance"]

    return DocumentComparison(
        csv_period_from=metadata.period_from,
        csv_period_until=metadata.period_until,
        pdf_created_on=pdf_audit.created_on,
        csv_closing_balance=metadata.closing_balance,
        pdf_current_balance=pdf_audit.current_balance,
        csv_opening_balance=metadata.opening_balance,
        pdf_opening_balance_row_amount=pdf_audit.opening_balance_row_amount,
        csv_transaction_count=metadata.transaction_count,
        normalized_transaction_count=len(transactions),
        opening_balance_row_count=len(opening_rows),
        running_balances_missing_in_pdf=missing_in_pdf,
        balances_seen_in_pdf_not_in_csv=extra_in_pdf,
        iban_match=_compare_text(metadata.iban, pdf_audit.iban),
        closing_balance_match=_compare_decimal(metadata.closing_balance, pdf_audit.current_balance),
        opening_balance_match=_compare_decimal(
            opening_rows[0].running_balance if opening_rows else metadata.opening_balance,
            pdf_audit.opening_balance_row_amount,
        ),
    )


def _compare_text(left: str | None, right: str | None) -> bool | None:
    if left is None or right is None:
        return None
    return left.replace(" ", "") == right.replace(" ", "")


def _compare_decimal(left: Decimal | None, right: Decimal | None) -> bool | None:
    if left is None or right is None:
        return None
    return left == right
