from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from finance_mvp.cards.repository import CardLedgerRepository
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.recurrence.service import build_recurrence_analysis
from tests.support import repo_scratch_dir
from tests.test_historical_ledger import (
    make_assignment,
    make_result,
    make_transaction,
    with_categorization,
)
from finance_mvp.historical.service import persist_historical_ledger


class RecurrenceDetectionTests(unittest.TestCase):
    def test_detects_deterministic_recurrence_candidates_without_structural_roles(self) -> None:
        with repo_scratch_dir() as tmpdir:
            june = with_categorization(
                make_result(
                    batch_date="20250630",
                    transactions=(
                        make_transaction(1, "Alpiq salary June", "11712.85", "11712.85", booking_date=date(2025, 6, 25)),
                        make_transaction(2, "Rent June", "-3139.95", "8572.90", booking_date=date(2025, 6, 30)),
                        make_transaction(3, "Salt mobile June", "-39.95", "8532.95", booking_date=date(2025, 6, 7)),
                        make_transaction(4, "Credit card bill", "-1200.00", "7332.95", booking_date=date(2025, 6, 28)),
                    ),
                    period_from=date(2025, 6, 1),
                    period_until=date(2025, 6, 30),
                ),
                (
                    make_assignment(
                        make_transaction(1, "Alpiq salary June", "11712.85", "11712.85", booking_date=date(2025, 6, 25)),
                        canonical_merchant="Alpiq AG 4600 Olten",
                        payment_type="salary",
                        transaction_key="salary-2025-06",
                        category="Income",
                        subcategory="Salary",
                    ),
                    make_assignment(
                        make_transaction(2, "Rent June", "-3139.95", "8572.90", booking_date=date(2025, 6, 30)),
                        canonical_merchant="Credit Suisse Anlagestiftung C/o",
                        payment_type="standing_order",
                        transaction_key="rent-2025-06",
                        category="Housing",
                        subcategory="Basel",
                    ),
                    make_assignment(
                        make_transaction(3, "Salt mobile June", "-39.95", "8532.95", booking_date=date(2025, 6, 7)),
                        canonical_merchant="Salt",
                        payment_type="direct_debit",
                        transaction_key="salt-mobile-2025-06",
                        category="Utilities",
                        subcategory="Telecom",
                    ),
                    make_assignment(
                        make_transaction(4, "Credit card bill", "-1200.00", "7332.95", booking_date=date(2025, 6, 28)),
                        canonical_merchant="Swisscard AECS Gmbh P",
                        payment_type="card_bill",
                        transaction_key="card-bill-2025-06",
                        category="Credit Card",
                        subcategory="",
                    ),
                ),
            )
            july = with_categorization(
                make_result(
                    batch_date="20250731",
                    transactions=(
                        make_transaction(1, "Alpiq salary July", "12201.58", "19534.53", booking_date=date(2025, 7, 25)),
                        make_transaction(2, "Rent July", "-3139.95", "16394.58", booking_date=date(2025, 7, 31)),
                        make_transaction(3, "Salt mobile July", "-39.95", "16354.63", booking_date=date(2025, 7, 7)),
                        make_transaction(4, "Credit card bill", "-1188.70", "15165.93", booking_date=date(2025, 7, 28)),
                    ),
                    period_from=date(2025, 7, 1),
                    period_until=date(2025, 7, 31),
                ),
                (
                    make_assignment(
                        make_transaction(1, "Alpiq salary July", "12201.58", "19534.53", booking_date=date(2025, 7, 25)),
                        canonical_merchant="Alpiq AG 4600 Olten",
                        payment_type="salary",
                        transaction_key="salary-2025-07",
                        category="Income",
                        subcategory="Salary",
                    ),
                    make_assignment(
                        make_transaction(2, "Rent July", "-3139.95", "16394.58", booking_date=date(2025, 7, 31)),
                        canonical_merchant="Credit Suisse Anlagestiftung C/o",
                        payment_type="standing_order",
                        transaction_key="rent-2025-07",
                        category="Housing",
                        subcategory="Basel",
                    ),
                    make_assignment(
                        make_transaction(3, "Salt mobile July", "-39.95", "16354.63", booking_date=date(2025, 7, 7)),
                        canonical_merchant="Salt",
                        payment_type="direct_debit",
                        transaction_key="salt-mobile-2025-07",
                        category="Utilities",
                        subcategory="Telecom",
                    ),
                    make_assignment(
                        make_transaction(4, "Credit card bill", "-1188.70", "15165.93", booking_date=date(2025, 7, 28)),
                        canonical_merchant="Swisscard AECS Gmbh P",
                        payment_type="card_bill",
                        transaction_key="card-bill-2025-07",
                        category="Credit Card",
                        subcategory="",
                    ),
                ),
            )
            august = with_categorization(
                make_result(
                    batch_date="20250831",
                    transactions=(
                        make_transaction(1, "Alpiq salary August", "11712.85", "26878.78", booking_date=date(2025, 8, 25)),
                        make_transaction(2, "Rent August", "-3139.95", "23738.83", booking_date=date(2025, 8, 29)),
                        make_transaction(3, "Salt mobile August", "-39.95", "23698.88", booking_date=date(2025, 8, 7)),
                    ),
                    period_from=date(2025, 8, 1),
                    period_until=date(2025, 8, 31),
                ),
                (
                    make_assignment(
                        make_transaction(1, "Alpiq salary August", "11712.85", "26878.78", booking_date=date(2025, 8, 25)),
                        canonical_merchant="Alpiq AG 4600 Olten",
                        payment_type="salary",
                        transaction_key="salary-2025-08",
                        category="Income",
                        subcategory="Salary",
                    ),
                    make_assignment(
                        make_transaction(2, "Rent August", "-3139.95", "23738.83", booking_date=date(2025, 8, 29)),
                        canonical_merchant="Credit Suisse Anlagestiftung C/o",
                        payment_type="standing_order",
                        transaction_key="rent-2025-08",
                        category="Housing",
                        subcategory="Basel",
                    ),
                    make_assignment(
                        make_transaction(3, "Salt mobile August", "-39.95", "23698.88", booking_date=date(2025, 8, 7)),
                        canonical_merchant="Salt",
                        payment_type="direct_debit",
                        transaction_key="salt-mobile-2025-08",
                        category="Utilities",
                        subcategory="Telecom",
                    ),
                ),
            )

            persist_historical_ledger(june, tmpdir)
            persist_historical_ledger(july, tmpdir)
            persist_historical_ledger(august, tmpdir)

            analysis = build_recurrence_analysis(tmpdir, account_id=1)
            descriptions = [candidate.representative_description for candidate in analysis.candidates]
            self.assertTrue(any("Alpiq salary" in item for item in descriptions))
            self.assertTrue(any("Rent" in item for item in descriptions))
            self.assertTrue(any("Salt mobile" in item for item in descriptions))
            self.assertFalse(any("Credit card bill" in item for item in descriptions))

    def test_expected_baseline_comparison_handles_concordia_opus_and_down_payment_guardrail(self) -> None:
        with repo_scratch_dir() as tmpdir:
            january = with_categorization(
                make_result(
                    batch_date="20260131",
                    transactions=(
                        make_transaction(1, "Concordia premium January", "-1208.20", "8791.80", booking_date=date(2026, 1, 5)),
                        make_transaction(2, "Concordia consult January", "-16.55", "8775.25", booking_date=date(2026, 1, 19)),
                        make_transaction(3, "Tesla down payment", "-6022.15", "2753.10", booking_date=date(2026, 1, 20)),
                    ),
                    period_from=date(2026, 1, 1),
                    period_until=date(2026, 1, 31),
                ),
                (
                    make_assignment(
                        make_transaction(1, "Concordia premium January", "-1208.20", "8791.80", booking_date=date(2026, 1, 5)),
                        canonical_merchant="Concordia",
                        payment_type="e_bill",
                        transaction_key="concordia-premium-jan",
                        category="Insurance",
                    ),
                    make_assignment(
                        make_transaction(2, "Concordia consult January", "-16.55", "8775.25", booking_date=date(2026, 1, 19)),
                        canonical_merchant="Concordia",
                        payment_type="e_bill",
                        transaction_key="concordia-consult-jan",
                        category="Insurance",
                    ),
                    make_assignment(
                        make_transaction(3, "Tesla down payment", "-6022.15", "2753.10", booking_date=date(2026, 1, 20)),
                        canonical_merchant="Migros",
                        payment_type="card",
                        transaction_key="opus-down-payment",
                        category="Opus",
                    ),
                ),
            )
            february = with_categorization(
                make_result(
                    batch_date="20260228",
                    transactions=(
                        make_transaction(1, "Concordia premium February", "-1181.75", "1571.35", booking_date=date(2026, 2, 2)),
                        make_transaction(2, "Salt mobile February", "-39.95", "1531.40", booking_date=date(2026, 2, 6)),
                        make_transaction(3, "Baloise February", "-817.30", "714.10", booking_date=date(2026, 2, 27)),
                    ),
                    period_from=date(2026, 2, 1),
                    period_until=date(2026, 2, 28),
                ),
                (
                    make_assignment(
                        make_transaction(1, "Concordia premium February", "-1181.75", "1571.35", booking_date=date(2026, 2, 2)),
                        canonical_merchant="Concordia",
                        payment_type="e_bill",
                        transaction_key="concordia-premium-feb",
                        category="Insurance",
                    ),
                    make_assignment(
                        make_transaction(2, "Salt mobile February", "-39.95", "1531.40", booking_date=date(2026, 2, 6)),
                        canonical_merchant="Salt",
                        payment_type="direct_debit",
                        transaction_key="salt-mobile-feb",
                        category="Utilities",
                        subcategory="Telecom",
                    ),
                    make_assignment(
                        make_transaction(3, "Baloise February", "-817.30", "714.10", booking_date=date(2026, 2, 27)),
                        canonical_merchant="Baloise Versicherung AG Postfach",
                        payment_type="card",
                        transaction_key="baloise-feb",
                        category="Opus",
                        subcategory="Insurance",
                    ),
                ),
            )
            march = with_categorization(
                make_result(
                    batch_date="20260331",
                    transactions=(
                        make_transaction(1, "Concordia premium March", "-1181.75", "-467.65", booking_date=date(2026, 3, 2)),
                        make_transaction(2, "Concordia medicine March", "-18.20", "-485.85", booking_date=date(2026, 3, 2)),
                        make_transaction(3, "Opus March", "-372.15", "-858.00", booking_date=date(2026, 3, 4)),
                        make_transaction(4, "Salt mobile March", "-39.95", "-897.95", booking_date=date(2026, 3, 6)),
                        make_transaction(5, "Salt internet March", "-64.90", "-962.85", booking_date=date(2026, 3, 30)),
                    ),
                    period_from=date(2026, 3, 1),
                    period_until=date(2026, 3, 31),
                ),
                (
                    make_assignment(
                        make_transaction(1, "Concordia premium March", "-1181.75", "-467.65", booking_date=date(2026, 3, 2)),
                        canonical_merchant="Concordia",
                        payment_type="e_bill",
                        transaction_key="concordia-premium-mar",
                        category="Insurance",
                    ),
                    make_assignment(
                        make_transaction(2, "Concordia medicine March", "-18.20", "-485.85", booking_date=date(2026, 3, 2)),
                        canonical_merchant="Concordia",
                        payment_type="e_bill",
                        transaction_key="concordia-medicine-mar",
                        category="Insurance",
                    ),
                    make_assignment(
                        make_transaction(3, "Opus March", "-372.15", "-858.00", booking_date=date(2026, 3, 4)),
                        canonical_merchant="Migros",
                        payment_type="card",
                        transaction_key="opus-mar",
                        category="Opus",
                    ),
                    make_assignment(
                        make_transaction(4, "Salt mobile March", "-39.95", "-897.95", booking_date=date(2026, 3, 6)),
                        canonical_merchant="Salt",
                        payment_type="direct_debit",
                        transaction_key="salt-mobile-mar",
                        category="Utilities",
                        subcategory="Telecom",
                    ),
                    make_assignment(
                        make_transaction(5, "Salt internet March", "-64.90", "-962.85", booking_date=date(2026, 3, 30)),
                        canonical_merchant="Salt",
                        payment_type="direct_debit",
                        transaction_key="salt-internet-mar",
                        category="Utilities",
                        subcategory="Telecom",
                    ),
                ),
            )
            april = with_categorization(
                make_result(
                    batch_date="20260430",
                    transactions=(
                        make_transaction(1, "Concordia premium April", "-1181.75", "-2144.60", booking_date=date(2026, 4, 1)),
                        make_transaction(2, "Opus April", "-372.15", "-2516.75", booking_date=date(2026, 4, 2)),
                    ),
                    period_from=date(2026, 4, 1),
                    period_until=date(2026, 4, 30),
                ),
                (
                    make_assignment(
                        make_transaction(1, "Concordia premium April", "-1181.75", "-2144.60", booking_date=date(2026, 4, 1)),
                        canonical_merchant="Concordia",
                        payment_type="e_bill",
                        transaction_key="concordia-premium-apr",
                        category="Insurance",
                    ),
                    make_assignment(
                        make_transaction(2, "Opus April", "-372.15", "-2516.75", booking_date=date(2026, 4, 2)),
                        canonical_merchant="Migros",
                        payment_type="card",
                        transaction_key="opus-apr",
                        category="Opus",
                    ),
                ),
            )

            persist_historical_ledger(january, tmpdir)
            persist_historical_ledger(february, tmpdir)
            persist_historical_ledger(march, tmpdir)
            persist_historical_ledger(april, tmpdir)

            analysis = build_recurrence_analysis(tmpdir, account_id=1)
            comparison_by_label = {item.expected_label: item for item in analysis.comparisons}

            self.assertEqual("matched_with_variation", comparison_by_label["Concordia health insurance premium"].match_status)
            self.assertIn("ambiguous", comparison_by_label["Concordia health insurance premium"].notes.lower())
            self.assertEqual("matched", comparison_by_label["Tesla leasing / Opus via Banka Migros"].match_status)
            self.assertEqual("not_found", comparison_by_label["Banka Migros Tesla down payment"].match_status)
            self.assertIn("one-off", comparison_by_label["Banka Migros Tesla down payment"].notes.lower())
            self.assertEqual("matched", comparison_by_label["Salt mobile"].match_status)
            self.assertEqual("ambiguous", comparison_by_label["Salt internet"].match_status)
            self.assertEqual("ambiguous", comparison_by_label["Baloise Tesla / Opus insurance"].match_status)

    def test_includes_recurring_card_assignments_without_touching_bank_historical_ledger(self) -> None:
        with repo_scratch_dir() as tmpdir:
            bank_result = with_categorization(
                make_result(
                    batch_date="20260131",
                    transactions=(
                        make_transaction(1, "Salary January", "5000.00", "6000.00", booking_date=date(2026, 1, 25)),
                    ),
                    period_from=date(2026, 1, 1),
                    period_until=date(2026, 1, 31),
                ),
                (
                    make_assignment(
                        make_transaction(1, "Salary January", "5000.00", "6000.00", booking_date=date(2026, 1, 25)),
                        canonical_merchant="Employer AG",
                        payment_type="salary",
                        transaction_key="salary-jan",
                        category="Income",
                        subcategory="Salary",
                    ),
                ),
            )
            persist_historical_ledger(bank_result, tmpdir)

            cards_root = tmpdir / "cards"
            card_repository = CardLedgerRepository(cards_root / "cards.sqlite3")
            categorization_repository = CategorizationRepository(cards_root / "card_categorization.sqlite3")
            account_row = card_repository.upsert_account(
                account_key="card:test",
                issuer_name="Swisscard",
                card_account_identifier="test-account",
                account_number="4000",
                account_holder="Tester",
                card_product="Test Card",
                currency="CHF",
            )

            for index, month in enumerate((1, 2, 3), start=1):
                statement_key = f"20260{month}_SCinvoice_test_20260{month:02d}04"
                statement_id = card_repository.upsert_statement(
                    statement_key=statement_key,
                    card_account_id=int(account_row["card_account_id"]),
                    issuer_name="Swisscard",
                    source_format="scinvoice",
                    period_key=f"20260{month}",
                    statement_period_start=f"2026-{month:02d}-01",
                    statement_period_end=f"2026-{month:02d}-28",
                    statement_date=f"2026-{month:02d}-28",
                    due_date=None,
                    debit_date=None,
                    account_holder="Tester",
                    account_number="4000",
                    card_account_identifier="test-account",
                    card_product="Test Card",
                    currency="CHF",
                    previous_balance="0.00",
                    payment_amount="0.00",
                    new_transactions_total="64.90",
                    statement_total_amount="64.90",
                    source_csv_path=f"cards/{statement_key}.csv",
                    source_pdf_path=f"cards/{statement_key}.pdf",
                    row_count=1,
                    inserted_transaction_count=1,
                    duplicate_transaction_count=0,
                )
                card_repository.upsert_transaction(
                    card_account_id=int(account_row["card_account_id"]),
                    first_seen_statement_id=statement_id,
                    fingerprint=f"fp-{index}",
                    core_fingerprint="salt-internet",
                    occurrence_index=index,
                    source_row_number=1,
                    issuer_name="Swisscard",
                    source_format="scinvoice",
                    account_number="4000",
                    card_account_identifier="test-account",
                    card_product="Test Card",
                    cardholder_name="Tester",
                    card_number_mask="****1234",
                    purchase_date=f"2026-{month:02d}-03",
                    booking_date=f"2026-{month:02d}-04",
                    description="salt.ch Renens VD CHE",
                    raw_description="salt.ch Renens VD CHE",
                    merchant="Salt",
                    amount="64.90",
                    signed_amount="-64.90",
                    currency="CHF",
                    original_currency=None,
                    original_amount=None,
                    exchange_rate=None,
                    debit_credit_indicator="D",
                    status="booked",
                    sector="telecom",
                    merchant_category="telecom",
                    registered_category="telecom",
                    row_type="purchase",
                    source_csv_path=f"cards/{statement_key}.csv",
                )
                categorization_repository.upsert_assignment(
                    {
                        "transaction_key": f"card-salt-{index}",
                        "batch_date": statement_key,
                        "source_row_number": 1,
                        "transaction_number": "****1234",
                        "raw_description": "salt.ch Renens VD CHE",
                        "canonical_merchant": "Salt",
                        "payment_type": "direct_debit",
                        "category": "Utilities",
                        "subcategory": "Telecom",
                        "category_confidence": "0.92",
                        "category_source": "local_rule",
                        "source_detail": "Salt Telecom",
                        "rule_id": 30,
                        "rule_name": "Salt Telecom",
                        "user_override": 0,
                        "needs_review": 0,
                        "excluded_from_categorization": 0,
                        "is_recurring_candidate": 0,
                        "enrichment_status": "not_applicable",
                        "enrichment_source": "",
                        "enrichment_confidence": None,
                        "inferred_website": "",
                        "inferred_business_type": "",
                    }
                )

            analysis = build_recurrence_analysis(tmpdir, account_id=1)
            salt_candidates = [
                item
                for item in analysis.candidates
                if item.card_occurrence_count >= 3 and item.average_amount == Decimal("64.90")
            ]

            self.assertTrue(salt_candidates)
            self.assertTrue(all(item.bank_occurrence_count == 0 for item in salt_candidates))
            self.assertTrue(any(item.suggested_frequency == "monthly" for item in salt_candidates))


if __name__ == "__main__":
    unittest.main()
