from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from finance_mvp.cards.categorization import categorize_cards
from finance_mvp.cards.service import ingest_cards
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.services.reconciliation_service import get_available_batches
from finance_mvp.parser.batch_discovery import select_latest_valid_batch
from finance_mvp.services.reconciliation_service import process_batch
from finance_mvp.ui.operations_data import OperationalDataService
from tests.support import repo_scratch_dir


class OperationalDataServiceTests(unittest.TestCase):
    def test_service_aggregates_bank_and_card_operational_data(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        with repo_scratch_dir() as tmpdir:
            bank_root = tmpdir / "bank"
            cards_root = tmpdir / "cards"
            bank_root.mkdir()
            cards_root.mkdir()

            shutil.copy(repo_root / "bank" / "20260403transactions.csv", bank_root / "20260403transactions.csv")
            shutil.copy(repo_root / "bank" / "20260403transactions.pdf", bank_root / "20260403transactions.pdf")
            shutil.copy(repo_root / "cards" / "202603_SCinvoice.csv", cards_root / "202603_SCinvoice.csv")
            shutil.copy(repo_root / "cards" / "202603_SCinvoice.pdf", cards_root / "202603_SCinvoice.pdf")

            process_batch(select_latest_valid_batch(bank_root), bank_root)
            ingest_cards(cards_root)
            categorize_cards(cards_root)

            service = OperationalDataService(tmpdir, bank_root=bank_root, cards_root=cards_root)

            self.assertEqual("20260403", service.list_bank_batches()[-1].batch_date)
            self.assertEqual("202603_SCinvoice", service.list_card_statements()[-1].statement_key)
            self.assertTrue(any(row.source_system == "bank" for row in service.load_transactions()))
            self.assertTrue(any(row.source_system == "card" for row in service.load_transactions()))
            self.assertGreater(len(service.list_rules("bank")), 0)
            self.assertIn("20260403", service.read_bank_output("audit_summary.txt"))
            self.assertIn("Swisscard", service.read_card_output("card_statement_report.json"))

    def test_service_can_save_alias_and_mapping(self) -> None:
        with repo_scratch_dir() as tmpdir:
            bank_root = tmpdir / "bank"
            cards_root = tmpdir / "cards"
            bank_root.mkdir()
            cards_root.mkdir()

            service = OperationalDataService(tmpdir, bank_root=bank_root, cards_root=cards_root)
            service.save_alias("bank", alias="Mystery Vendor AG", canonical_merchant="Mystery Vendor", payment_type="card")
            service.save_mapping("card", canonical_merchant="PureGym AG", category="Health", subcategory="")

            bank_repo = CategorizationRepository(bank_root / "categorization.sqlite3")
            card_repo = CategorizationRepository(cards_root / "card_categorization.sqlite3")

            self.assertEqual(("Mystery Vendor", "card"), bank_repo.fetch_alias("Mystery Vendor AG"))
            mapping = card_repo.fetch_merchant_mapping("PureGym AG")
            self.assertIsNotNone(mapping)
            self.assertEqual("Health", mapping.default_category)

    def test_bank_transactions_use_canonical_historical_rows_without_duplicate_batches(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        with repo_scratch_dir() as tmpdir:
            bank_root = tmpdir / "bank"
            cards_root = tmpdir / "cards"
            bank_root.mkdir()
            cards_root.mkdir()

            for batch_date in ("20260403", "20260404"):
                shutil.copy(repo_root / "bank" / f"{batch_date}transactions.csv", bank_root / f"{batch_date}transactions.csv")
                shutil.copy(repo_root / "bank" / f"{batch_date}transactions.pdf", bank_root / f"{batch_date}transactions.pdf")

            process_batch(next(batch for batch in get_available_batches(bank_root) if batch.batch_date == "20260403"), bank_root)
            process_batch(next(batch for batch in get_available_batches(bank_root) if batch.batch_date == "20260404"), bank_root)

            service = OperationalDataService(tmpdir, bank_root=bank_root, cards_root=cards_root)
            bank_rows = tuple(row for row in service.load_transactions() if row.source_system == "bank")

            opus_rows = tuple(
                row
                for row in bank_rows
                if "Transaction no. 9934592LK9379782" in row.raw_description
            )
            self.assertEqual(1, len(opus_rows))
            self.assertEqual("20260403", opus_rows[0].batch_reference)
            self.assertEqual(2, opus_rows[0].seen_in_batches_count)
            self.assertTrue(opus_rows[0].duplicate_import_flag)
            self.assertTrue(all(not row.duplicate_flag for row in bank_rows))

            duplicate_rows = service.load_duplicates()
            self.assertTrue(any(row.source_system == "bank" and row.batch_reference == "20260404" for row in duplicate_rows))


if __name__ == "__main__":
    unittest.main()
