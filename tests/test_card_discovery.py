from __future__ import annotations

import unittest

from finance_mvp.cards.discovery import inspect_card_discovery
from tests.support import repo_scratch_dir


class CardDiscoveryTests(unittest.TestCase):
    def test_discovers_valid_card_statement_pairs_and_ignores_invalid_names(self) -> None:
        with repo_scratch_dir() as tmpdir:
            cards_root = tmpdir / "cards"
            cards_root.mkdir()
            (cards_root / "202603_SCinvoice.csv").write_text("", encoding="utf-8")
            (cards_root / "202603_SCinvoice.pdf").write_text("", encoding="utf-8")
            (cards_root / "202603_UBSCCinvoice.csv").write_text("", encoding="utf-8")
            (cards_root / "202603_UBSCCinvoice.pdf").write_text("", encoding="utf-8")
            (cards_root / "202603_SCinvoice.txt").write_text("", encoding="utf-8")
            (cards_root / "202603_missing.pdf").write_text("", encoding="utf-8")
            (cards_root / "output").mkdir()

            snapshot = inspect_card_discovery(cards_root)

            valid_keys = [statement.statement_key for statement in snapshot.valid_statements]
            self.assertEqual(["202603_SCinvoice", "202603_UBSCCinvoice"], valid_keys)
            ignored = {entry.name: entry.reason for entry in snapshot.ignored_entries}
            self.assertIn("202603_SCinvoice.txt", ignored)
            self.assertIn("extension is not supported", ignored["202603_SCinvoice.txt"])
            self.assertIn("202603_missing.pdf", ignored)
            self.assertIn("must end with", ignored["202603_missing.pdf"])
            self.assertIn("output", ignored)
            self.assertIn("directory entry", ignored["output"])

    def test_marks_incomplete_card_statement_invalid(self) -> None:
        with repo_scratch_dir() as tmpdir:
            cards_root = tmpdir / "cards"
            cards_root.mkdir()
            (cards_root / "202603_SCinvoice.csv").write_text("", encoding="utf-8")

            snapshot = inspect_card_discovery(cards_root)

            self.assertEqual(1, len(snapshot.statements))
            self.assertFalse(snapshot.statements[0].is_valid)
            self.assertIn("Expected exactly one PDF", snapshot.statements[0].issues[0])


if __name__ == "__main__":
    unittest.main()
