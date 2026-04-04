from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from finance_mvp.parser.batch_discovery import discover_batches, select_latest_valid_batch
from finance_mvp.services.batch_discovery_service import get_batch_discovery_report_path, get_batch_discovery_snapshot
from finance_mvp.services.reconciliation_service import process_batch
from tests.support import repo_scratch_dir


class BatchDiscoveryTests(unittest.TestCase):
    def test_discovers_latest_valid_batch(self) -> None:
        with repo_scratch_dir() as bank_root:
            (bank_root / "20260101transactions.csv").write_text("", encoding="utf-8")
            (bank_root / "20260101transactions.pdf").write_text("", encoding="utf-8")
            (bank_root / "20260201transactions.csv").write_text("", encoding="utf-8")
            (bank_root / "20260201transactions.pdf").write_text("", encoding="utf-8")

            selected = select_latest_valid_batch(bank_root)

            self.assertEqual("20260201", selected.batch_date)

    def test_marks_incomplete_batch_invalid(self) -> None:
        with repo_scratch_dir() as bank_root:
            (bank_root / "20260101transactions.csv").write_text("", encoding="utf-8")

            batches = discover_batches(bank_root)

            self.assertEqual(1, len(batches))
            self.assertFalse(batches[0].is_valid)
            self.assertIn("Expected exactly one PDF", batches[0].issues[0])

    def test_refresh_scan_picks_up_new_latest_valid_batch(self) -> None:
        with repo_scratch_dir() as bank_root:
            (bank_root / "20260403transactions.csv").write_text("", encoding="utf-8")
            (bank_root / "20260403transactions.pdf").write_text("", encoding="utf-8")

            first_snapshot = get_batch_discovery_snapshot(bank_root)
            self.assertEqual("20260403", first_snapshot.latest_valid_batch.batch_date)

            (bank_root / "20260404transactions.csv").write_text("", encoding="utf-8")
            (bank_root / "20260404transactions.pdf").write_text("", encoding="utf-8")

            refreshed_snapshot = get_batch_discovery_snapshot(bank_root)

            self.assertEqual("20260404", refreshed_snapshot.latest_valid_batch.batch_date)
            self.assertEqual(["20260404", "20260403"], [batch.batch_date for batch in refreshed_snapshot.valid_batches])

    def test_invalid_file_names_are_ignored_with_clear_reason_and_report(self) -> None:
        with repo_scratch_dir() as bank_root:
            (bank_root / "20260403transactions.csv").write_text("", encoding="utf-8")
            (bank_root / "20260403transactions.pdf").write_text("", encoding="utf-8")
            (bank_root / "20260404_transactions.csv").write_text("", encoding="utf-8")
            (bank_root / "20260405transactions.txt").write_text("", encoding="utf-8")
            (bank_root / "notes.md").write_text("", encoding="utf-8")
            (bank_root / "output").mkdir()

            snapshot = get_batch_discovery_snapshot(bank_root)

            ignored_by_name = {entry.name: entry.reason for entry in snapshot.ignored_entries}
            self.assertIn("20260404_transactions.csv", ignored_by_name)
            self.assertIn("must end with transactions.csv or transactions.pdf", ignored_by_name["20260404_transactions.csv"])
            self.assertIn("20260405transactions.txt", ignored_by_name)
            self.assertIn("extension is not supported", ignored_by_name["20260405transactions.txt"])
            self.assertIn("notes.md", ignored_by_name)
            self.assertIn("does not match YYYYMMDDtransactions.csv or YYYYMMDDtransactions.pdf", ignored_by_name["notes.md"])
            self.assertIn("output", ignored_by_name)
            self.assertIn("directory entry", ignored_by_name["output"])

            report_path = get_batch_discovery_report_path(bank_root)
            report_text = report_path.read_text(encoding="utf-8")
            self.assertIn(str(bank_root.resolve()), report_text)
            self.assertIn("20260405transactions.txt", report_text)
            self.assertIn("Files Ignored And Why", report_text)

    def test_batch_discovery_refresh_does_not_change_reconciliation_fields(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        with repo_scratch_dir() as tmpdir:
            bank_root = tmpdir / "bank"
            bank_root.mkdir()
            shutil.copy(repo_root / "bank" / "20260403transactions.csv", bank_root / "20260403transactions.csv")
            shutil.copy(repo_root / "bank" / "20260403transactions.pdf", bank_root / "20260403transactions.pdf")

            initial_batch = select_latest_valid_batch(bank_root)
            initial_result = process_batch(initial_batch, bank_root)
            initial_rows = [
                (
                    row.transaction.source_row_number,
                    row.transaction.signed_amount,
                    row.transaction.running_balance,
                    row.transaction.row_type,
                    row.reconciliation_status,
                    row.reconciliation_difference,
                )
                for row in initial_result.reconciliation_rows
            ]

            get_batch_discovery_snapshot(bank_root)
            refreshed_batch = select_latest_valid_batch(bank_root)
            refreshed_result = process_batch(refreshed_batch, bank_root)
            refreshed_rows = [
                (
                    row.transaction.source_row_number,
                    row.transaction.signed_amount,
                    row.transaction.running_balance,
                    row.transaction.row_type,
                    row.reconciliation_status,
                    row.reconciliation_difference,
                )
                for row in refreshed_result.reconciliation_rows
            ]

            self.assertEqual(initial_rows, refreshed_rows)


if __name__ == "__main__":
    unittest.main()
