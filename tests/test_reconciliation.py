from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from finance_mvp.domain.models import StatementMetadata, Transaction
from finance_mvp.reconciliation.engine import normalize_transactions, reconcile_transactions


class ReconciliationTests(unittest.TestCase):
    def test_flags_balance_mismatch_and_excludes_opening_balance(self) -> None:
        metadata = StatementMetadata(
            account_number="1",
            iban="CH",
            period_from=date(2026, 1, 1),
            period_until=date(2026, 1, 31),
            opening_balance=Decimal("0.00"),
            closing_balance=Decimal("8.00"),
            currency="CHF",
            transaction_count=2,
        )
        transactions = (
            Transaction(
                source_row_number=1,
                trade_date=date(2026, 1, 1),
                trade_time=None,
                booking_date=date(2026, 1, 1),
                value_date=date(2026, 1, 1),
                currency="CHF",
                debit=Decimal("0.00"),
                credit=Decimal("10.00"),
                individual_amount=None,
                running_balance=Decimal("10.00"),
                transaction_number="OPEN",
                description_1="Balance brought forward",
                description_2="",
                description_3="",
                footnotes="",
            ),
            Transaction(
                source_row_number=2,
                trade_date=date(2026, 1, 2),
                trade_time=None,
                booking_date=date(2026, 1, 2),
                value_date=date(2026, 1, 2),
                currency="CHF",
                debit=Decimal("-1.00"),
                credit=Decimal("0.00"),
                individual_amount=None,
                running_balance=Decimal("8.50"),
                transaction_number="TX1",
                description_1="Coffee Shop",
                description_2="",
                description_3="",
                footnotes="",
            ),
        )

        normalized = normalize_transactions(transactions)
        rows, anomalies = reconcile_transactions(metadata, normalized)

        self.assertTrue(normalized[0].excluded_from_analytics)
        self.assertEqual("mismatch", rows[1].reconciliation_status)
        self.assertTrue(any(item.category == "reconciliation_mismatch" for item in anomalies))


if __name__ == "__main__":
    unittest.main()

