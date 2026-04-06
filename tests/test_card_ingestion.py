from __future__ import annotations

import shutil
import sqlite3
import unittest
from decimal import Decimal
from pathlib import Path

from finance_mvp.cards.discovery import inspect_card_discovery
from finance_mvp.cards.service import ingest_cards, process_card_statement
from tests.support import repo_scratch_dir


class CardIngestionTests(unittest.TestCase):
    def _copy_statement_pair(self, cards_root: Path, stem: str) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        shutil.copy(repo_root / "cards" / f"{stem}.csv", cards_root / f"{stem}.csv")
        shutil.copy(repo_root / "cards" / f"{stem}.pdf", cards_root / f"{stem}.pdf")

    def test_swisscard_ingestion_writes_outputs_and_classifies_rows(self) -> None:
        with repo_scratch_dir() as tmpdir:
            cards_root = tmpdir / "cards"
            cards_root.mkdir()
            self._copy_statement_pair(cards_root, "202603_SCinvoice")

            statement = inspect_card_discovery(cards_root).valid_statements[0]
            result = process_card_statement(statement, cards_root)

            row_type_counts: dict[str, int] = {}
            for row in result.transactions:
                row_type_counts[row.row_type] = row_type_counts.get(row.row_type, 0) + 1

            self.assertEqual("Swisscard", result.metadata.issuer_name)
            self.assertEqual("2026-03-04", result.metadata.statement_date.isoformat())
            self.assertEqual(Decimal("1371.70"), result.metadata.payment_amount)
            self.assertEqual(Decimal("1747.30"), result.metadata.new_transactions_total)
            self.assertEqual(Decimal("1747.30"), result.metadata.statement_total_amount)
            self.assertGreater(row_type_counts.get("purchase", 0), 0)
            self.assertEqual(1, row_type_counts.get("payment", 0))
            self.assertGreaterEqual(row_type_counts.get("refund", 0), 1)
            self.assertTrue((result.output_directory / "normalized_card_transactions.csv").exists())
            self.assertTrue((result.output_directory / "card_statement_report.json").exists())

    def test_ubs_ingestion_preserves_multi_cardholder_context(self) -> None:
        with repo_scratch_dir() as tmpdir:
            cards_root = tmpdir / "cards"
            cards_root.mkdir()
            self._copy_statement_pair(cards_root, "202603_UBSCCinvoice")

            statement = inspect_card_discovery(cards_root).valid_statements[0]
            result = process_card_statement(statement, cards_root)

            cardholder_totals = dict(result.metadata.cardholder_totals)
            row_type_counts: dict[str, int] = {}
            cardholder_counts: dict[str, int] = {}
            for row in result.transactions:
                row_type_counts[row.row_type] = row_type_counts.get(row.row_type, 0) + 1
                if row.cardholder_name:
                    cardholder_counts[row.cardholder_name] = cardholder_counts.get(row.cardholder_name, 0) + 1

            self.assertEqual("UBS Credit Cards", result.metadata.issuer_name)
            self.assertEqual("2026-03-26", result.metadata.debit_date.isoformat())
            self.assertEqual(Decimal("4124.70"), result.metadata.statement_total_amount)
            self.assertEqual(Decimal("2989.29"), cardholder_totals["LEANDRO DE SOUZA MASTANTUONO"])
            self.assertEqual(Decimal("1135.39"), cardholder_totals["CAROLINA NUNES ALMEIDA"])
            self.assertEqual(1, row_type_counts.get("opening_balance", 0))
            self.assertEqual(1, row_type_counts.get("payment", 0))
            self.assertGreaterEqual(cardholder_counts.get("LEANDRO DE", 0), 1)
            self.assertGreaterEqual(cardholder_counts.get("C. NUNES ALMEIDA", 0), 1)
            self.assertAlmostEqual(
                float(result.document_comparison.csv_statement_total_amount),
                4124.70,
                places=1,
            )

    def test_reimport_keeps_card_transaction_count_stable_and_reports_duplicates(self) -> None:
        with repo_scratch_dir() as tmpdir:
            cards_root = tmpdir / "cards"
            cards_root.mkdir()
            self._copy_statement_pair(cards_root, "202603_SCinvoice")

            results_first = ingest_cards(cards_root)
            results_second = ingest_cards(cards_root)

            self.assertEqual(1, len(results_first))
            self.assertEqual(1, len(results_second))
            self.assertEqual(len(results_first[0].transactions), results_first[0].import_result.inserted_transactions)
            self.assertEqual(0, results_first[0].import_result.duplicate_transactions)
            self.assertEqual(0, results_second[0].import_result.inserted_transactions)
            self.assertEqual(len(results_second[0].transactions), results_second[0].import_result.duplicate_transactions)
            self.assertEqual("full_duplicate_statement", results_second[0].import_result.duplicate_status)

            connection = sqlite3.connect(cards_root / "cards.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                transaction_count = connection.execute("SELECT COUNT(*) AS count FROM card_transactions").fetchone()["count"]
                import_run_count = connection.execute("SELECT COUNT(*) AS count FROM card_import_runs").fetchone()["count"]
            finally:
                connection.close()

            self.assertEqual(len(results_first[0].transactions), int(transaction_count))
            self.assertEqual(2, int(import_run_count))


if __name__ == "__main__":
    unittest.main()
