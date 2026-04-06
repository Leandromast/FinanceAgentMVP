from __future__ import annotations

from decimal import Decimal

from finance_mvp.recurrence.models import ExpectedRecurringBaselineItem


EXPECTED_RECURRING_BASELINE: tuple[ExpectedRecurringBaselineItem, ...] = (
    ExpectedRecurringBaselineItem(
        label="Salary from Alpiq",
        expected_description_hint=("alpiq", "lohn", "gehalt", "salary"),
        expected_amount=Decimal("11712.00"),
        tolerance=Decimal("900.00"),
        expected_frequency="monthly",
        expected_financial_role="income",
        notes="Approximate monthly salary baseline used for validation, not hard-coded recurrence truth.",
    ),
    ExpectedRecurringBaselineItem(
        label="Rent",
        expected_description_hint=("housing", "binningen", "niehues", "wincasa", "anlagestiftung"),
        expected_amount=Decimal("2590.00"),
        tolerance=Decimal("700.00"),
        expected_frequency="monthly",
        expected_financial_role="expense",
        notes="Current rent is around CHF 2590, with prior historical rent above CHF 3100 before the latest move.",
    ),
    ExpectedRecurringBaselineItem(
        label="Concordia health insurance premium",
        expected_description_hint=("concordia", "kranken", "unfallversicherung", "insurance"),
        expected_amount=Decimal("1181.75"),
        tolerance=Decimal("125.00"),
        expected_frequency="monthly",
        expected_financial_role="expense",
        notes="Only the monthly premium should match; other Concordia charges may be consultations or medicines.",
    ),
    ExpectedRecurringBaselineItem(
        label="Salt mobile",
        expected_description_hint=("salt", "standing order", "telecom"),
        expected_amount=Decimal("39.95"),
        tolerance=Decimal("5.00"),
        expected_frequency="monthly",
        expected_financial_role="expense",
        notes="May only become fully visible once credit-card invoice detail exists.",
        card_detail_dependent=True,
    ),
    ExpectedRecurringBaselineItem(
        label="Salt internet",
        expected_description_hint=("salt", "e-bill", "telecom"),
        expected_amount=Decimal("64.90"),
        tolerance=Decimal("8.00"),
        expected_frequency="monthly",
        expected_financial_role="expense",
        notes="May only become fully visible once credit-card invoice detail exists.",
        card_detail_dependent=True,
    ),
    ExpectedRecurringBaselineItem(
        label="Tesla leasing / Opus via Banka Migros",
        expected_description_hint=("opus", "banca migros", "migros", "leasing", "tesla"),
        expected_amount=Decimal("372.15"),
        tolerance=Decimal("8.00"),
        expected_frequency="monthly",
        expected_financial_role="expense",
        notes="Monthly recurring leasing installment.",
    ),
    ExpectedRecurringBaselineItem(
        label="Baloise Tesla / Opus insurance",
        expected_description_hint=("baloise", "opus", "insurance", "tesla"),
        expected_amount=Decimal("817.30"),
        tolerance=Decimal("15.00"),
        expected_frequency="semiannual",
        expected_financial_role="expense",
        notes="Expected about every six months.",
    ),
    ExpectedRecurringBaselineItem(
        label="Banka Migros Tesla down payment",
        expected_description_hint=("banca migros", "migros", "opus", "tesla"),
        expected_amount=Decimal("6022.15"),
        tolerance=Decimal("25.00"),
        expected_frequency="monthly",
        expected_financial_role="expense",
        notes="Explicitly one-off Tesla down payment; must not be treated as recurring.",
        explicitly_non_recurring=True,
    ),
)
