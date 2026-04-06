from __future__ import annotations

import csv
import io
import sqlite3
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

from finance_mvp.historical.service import (
    apply_semantic_review_csv,
    export_semantic_review_candidates_template_csv,
    export_semantic_suspects_csv,
    get_semantic_override_impact_markdown_path,
    get_semantic_review_candidates_csv_path,
    get_semantic_review_candidates_template_csv_path,
    get_semantic_suspects_csv_path,
    persist_historical_ledger,
    report_semantic_override_impact,
    set_financial_role_override,
)
from main import main
from tests.support import repo_scratch_dir
from tests.test_historical_ledger import make_assignment, make_result, make_transaction, with_categorization


class SemanticSuspectsTests(unittest.TestCase):
    def test_export_semantic_suspects_csv_prioritizes_expected_flags(self) -> None:
        with repo_scratch_dir() as tmpdir:
            self._seed_suspicious_history(tmpdir)

            output_path = get_semantic_suspects_csv_path(tmpdir)
            generated_path = export_semantic_suspects_csv(tmpdir, output_path)
            review_candidates_path = get_semantic_review_candidates_csv_path(output_path)

            self.assertEqual(output_path, generated_path)
            with generated_path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            with review_candidates_path.open("r", encoding="utf-8", newline="") as handle:
                review_rows = list(csv.DictReader(handle))

            self.assertEqual(4, len(rows))
            priority_scores = [int(item["review_priority_score"]) for item in rows]
            self.assertEqual(sorted(priority_scores, reverse=True), priority_scores)

            structural_row = next(item for item in rows if item["review_bucket"] == "structural_non_review")
            unknown_row = next(
                item for item in rows if item["financial_role"] == "unknown" and item["review_bucket"] == "manual_review_required"
            )
            transfer_row = next(item for item in rows if item["financial_role"] == "transfer")
            investment_row = next(item for item in rows if item["financial_role"] == "investment")
            self.assertEqual("0", structural_row["review_priority_score"])
            self.assertEqual("structural_opening_balance_or_carry_forward", structural_row["exclusion_reason"])
            self.assertEqual("Balance brought forward", structural_row["description"])

            self.assertIn("categorized_but_financial_role_unknown", unknown_row["suspicion_flags"])
            self.assertIn("generic_or_empty_semantic_reason", unknown_row["suspicion_flags"])
            self.assertEqual("manual_review_required", unknown_row["review_bucket"])

            self.assertEqual("Housing", transfer_row["category"])
            self.assertIn("consumption_category_with_transfer_role", transfer_row["suspicion_flags"])
            self.assertIn("transfer_payment_external_counterparty_signal", transfer_row["suspicion_flags"])
            self.assertEqual("manual_review_required", transfer_row["review_bucket"])

            self.assertIn("pattern_ubs_investment_foundation", investment_row["suspicion_flags"])
            self.assertIn("high_amount_sensitive_role", investment_row["suspicion_flags"])
            self.assertEqual("CHF", investment_row["currency"])
            self.assertEqual("likely_ok_but_high_value", investment_row["review_bucket"])
            self.assertEqual(3, len(review_rows))
            self.assertTrue(all(item["review_bucket"] != "structural_non_review" for item in review_rows))
            self.assertEqual(
                ["manual_review_required", "manual_review_required", "likely_ok_but_high_value"],
                [item["review_bucket"] for item in review_rows],
            )

    def test_export_semantic_suspects_csv_does_not_overwrite_semantic_review_template(self) -> None:
        with repo_scratch_dir() as tmpdir:
            self._seed_suspicious_history(tmpdir)
            output_dir = tmpdir / "output" / "20260430"
            output_dir.mkdir(parents=True, exist_ok=True)
            review_template = output_dir / "semantic_review_template.csv"
            review_template.write_text("keep,this,file\n", encoding="utf-8")

            export_semantic_suspects_csv(tmpdir, output_dir / "semantic_suspects.csv")

            self.assertEqual("keep,this,file\n", review_template.read_text(encoding="utf-8"))
            self.assertTrue((output_dir / "semantic_suspects.csv").exists())
            self.assertTrue((output_dir / "semantic_review_candidates.csv").exists())

    def test_cli_export_semantic_suspects_csv_writes_latest_batch_output(self) -> None:
        with repo_scratch_dir() as tmpdir:
            self._seed_suspicious_history(tmpdir)

            stdout = io.StringIO()
            with patch("sys.argv", ["main.py", "--bank-root", str(tmpdir), "--export-semantic-suspects-csv"]):
                with redirect_stdout(stdout):
                    main()

            generated_path = tmpdir / "output" / "20260430" / "semantic_suspects.csv"
            self.assertTrue(generated_path.exists())
            self.assertTrue((tmpdir / "output" / "20260430" / "semantic_review_candidates.csv").exists())
            self.assertIn(str(generated_path), stdout.getvalue())

    def test_export_semantic_review_candidates_template_csv_includes_only_candidate_rows(self) -> None:
        with repo_scratch_dir() as tmpdir:
            self._seed_suspicious_history(tmpdir)

            output_path = get_semantic_review_candidates_template_csv_path(tmpdir)
            generated_path = export_semantic_review_candidates_template_csv(tmpdir, output_path)

            self.assertEqual(output_path, generated_path)
            with generated_path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))

            self.assertEqual(3, len(rows))
            self.assertEqual(
                [
                    "transaction_id",
                    "batch_id",
                    "posted_date",
                    "amount",
                    "currency",
                    "description",
                    "raw_description",
                    "payment_type",
                    "direction",
                    "category",
                    "subcategory",
                    "financial_role",
                    "planning_role",
                    "semantic_reason",
                    "semantic_detail",
                    "review_bucket",
                    "review_priority_score",
                    "review_priority_rank",
                    "review_financial_role",
                    "review_note",
                ],
                list(rows[0].keys()),
            )
            self.assertTrue(all(row["review_bucket"] != "structural_non_review" for row in rows))
            self.assertTrue(all(row["review_financial_role"] == "" for row in rows))
            self.assertTrue(all(row["review_note"] == "" for row in rows))
            self.assertEqual(
                ["manual_review_required", "manual_review_required", "likely_ok_but_high_value"],
                [row["review_bucket"] for row in rows],
            )

    def test_cli_export_semantic_review_candidates_template_writes_latest_batch_output(self) -> None:
        with repo_scratch_dir() as tmpdir:
            self._seed_suspicious_history(tmpdir)

            stdout = io.StringIO()
            with patch(
                "sys.argv",
                ["main.py", "--bank-root", str(tmpdir), "--export-semantic-review-candidates-template"],
            ):
                with redirect_stdout(stdout):
                    main()

            generated_path = tmpdir / "output" / "20260430" / "semantic_review_candidates_template.csv"
            self.assertTrue(generated_path.exists())
            with generated_path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(3, len(rows))
            self.assertIn(str(generated_path), stdout.getvalue())

    def test_apply_semantic_review_csv_ignores_blank_review_rows(self) -> None:
        with repo_scratch_dir() as tmpdir:
            self._seed_suspicious_history(tmpdir)
            template_path = get_semantic_review_candidates_template_csv_path(tmpdir)
            export_semantic_review_candidates_template_csv(tmpdir, template_path)

            summary = apply_semantic_review_csv(tmpdir, template_path)

            self.assertEqual(3, summary["total_rows"])
            self.assertEqual(3, summary["blank_review_rows"])
            self.assertEqual(0, summary["applied_rows"])
            self.assertEqual(0, summary["review_state_updated_rows"])
            self.assertEqual(0, summary["review_event_rows"])
            self.assertEqual([], summary["invalid_rows"])

            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                state_count = connection.execute("SELECT COUNT(*) AS count FROM semantic_review_state").fetchone()["count"]
                event_count = connection.execute("SELECT COUNT(*) AS count FROM semantic_review_events").fetchone()["count"]
            finally:
                connection.close()

            self.assertEqual(0, state_count)
            self.assertEqual(0, event_count)

    def test_apply_semantic_review_csv_applies_review_financial_role_override(self) -> None:
        with repo_scratch_dir() as tmpdir:
            self._seed_suspicious_history(tmpdir)
            template_path = get_semantic_review_candidates_template_csv_path(tmpdir)
            export_semantic_review_candidates_template_csv(tmpdir, template_path)

            with template_path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            target_row = next(row for row in rows if row["description"] == "Landlord AG")
            target_row["review_financial_role"] = "expense"
            target_row["review_note"] = "Reviewed as normal expense"
            with template_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)

            summary = apply_semantic_review_csv(tmpdir, template_path)

            self.assertEqual(1, summary["applied_rows"])
            self.assertEqual([2], summary["applied_transaction_ids"])
            self.assertEqual(1, summary["review_state_updated_rows"])
            self.assertEqual(1, summary["review_event_rows"])

            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                override_row = connection.execute(
                    """
                    SELECT financial_role, semantic_source, semantic_reason, semantic_detail
                    FROM transaction_financial_semantic_overrides
                    WHERE historical_transaction_id = 2
                    """
                ).fetchone()
                review_state = connection.execute(
                    """
                    SELECT status, current_note, last_review_financial_role, last_review_source, last_reviewed_at
                    FROM semantic_review_state
                    WHERE transaction_id = 2
                    """
                ).fetchone()
                review_events = connection.execute(
                    """
                    SELECT event_type, old_status, new_status, review_financial_role, note, source
                    FROM semantic_review_events
                    WHERE transaction_id = 2
                    ORDER BY semantic_review_event_id
                    """
                ).fetchall()
            finally:
                connection.close()

            self.assertEqual("expense", override_row["financial_role"])
            self.assertEqual("manual_override", override_row["semantic_source"])
            self.assertEqual("manual_financial_role_override", override_row["semantic_reason"])
            self.assertIn("from transfer to expense", override_row["semantic_detail"])
            self.assertEqual("reviewed", review_state["status"])
            self.assertEqual("Reviewed as normal expense", review_state["current_note"])
            self.assertEqual("expense", review_state["last_review_financial_role"])
            self.assertEqual("semantic_review_csv", review_state["last_review_source"])
            self.assertTrue(review_state["last_reviewed_at"])
            self.assertEqual(1, len(review_events))
            self.assertEqual("reviewed", review_events[0]["event_type"])
            self.assertIsNone(review_events[0]["old_status"])
            self.assertEqual("reviewed", review_events[0]["new_status"])
            self.assertEqual("expense", review_events[0]["review_financial_role"])
            self.assertEqual("Reviewed as normal expense", review_events[0]["note"])
            self.assertEqual("semantic_review_csv", review_events[0]["source"])

    def test_apply_semantic_review_csv_marks_same_role_rows_as_reviewed_without_override(self) -> None:
        with repo_scratch_dir() as tmpdir:
            self._seed_suspicious_history(tmpdir)
            template_path = get_semantic_review_candidates_template_csv_path(tmpdir)
            export_semantic_review_candidates_template_csv(tmpdir, template_path)

            with template_path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            target_row = next(row for row in rows if row["transaction_id"] == "3")
            target_row["review_financial_role"] = "unknown"
            target_row["review_note"] = "Confirmed unknown for now"
            with template_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)

            summary = apply_semantic_review_csv(tmpdir, template_path)

            self.assertEqual(0, summary["applied_rows"])
            self.assertEqual(1, summary["unchanged_rows"])
            self.assertEqual(1, summary["review_state_updated_rows"])
            self.assertEqual(1, summary["review_event_rows"])

            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                override_row = connection.execute(
                    """
                    SELECT *
                    FROM transaction_financial_semantic_overrides
                    WHERE historical_transaction_id = 3
                    """
                ).fetchone()
                review_state = connection.execute(
                    """
                    SELECT status, current_note, last_review_financial_role, last_review_source
                    FROM semantic_review_state
                    WHERE transaction_id = 3
                    """
                ).fetchone()
                review_event = connection.execute(
                    """
                    SELECT event_type, new_status, review_financial_role, note, source
                    FROM semantic_review_events
                    WHERE transaction_id = 3
                    ORDER BY semantic_review_event_id
                    """
                ).fetchone()
            finally:
                connection.close()

            self.assertIsNone(override_row)
            self.assertEqual("reviewed", review_state["status"])
            self.assertEqual("Confirmed unknown for now", review_state["current_note"])
            self.assertEqual("unknown", review_state["last_review_financial_role"])
            self.assertEqual("semantic_review_csv", review_state["last_review_source"])
            self.assertEqual("reviewed", review_event["event_type"])
            self.assertEqual("reviewed", review_event["new_status"])
            self.assertEqual("unknown", review_event["review_financial_role"])
            self.assertEqual("Confirmed unknown for now", review_event["note"])
            self.assertEqual("semantic_review_csv", review_event["source"])

    def test_repository_backfills_review_state_from_existing_semantic_override(self) -> None:
        with repo_scratch_dir() as tmpdir:
            self._seed_suspicious_history(tmpdir)
            set_financial_role_override(tmpdir, historical_transaction_id=2, financial_role="expense")

            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            try:
                connection.execute("DROP TABLE semantic_review_events")
                connection.execute("DROP TABLE semantic_review_state")
                connection.commit()
            finally:
                connection.close()

            from finance_mvp.historical.repository import HistoricalLedgerRepository

            HistoricalLedgerRepository(tmpdir / "categorization.sqlite3")

            connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                review_state = connection.execute(
                    """
                    SELECT status, current_note, last_review_financial_role, last_review_source
                    FROM semantic_review_state
                    WHERE transaction_id = 2
                    """
                ).fetchone()
                review_event = connection.execute(
                    """
                    SELECT event_type, old_status, new_status, review_financial_role, note, source
                    FROM semantic_review_events
                    WHERE transaction_id = 2
                    ORDER BY semantic_review_event_id
                    """
                ).fetchone()
            finally:
                connection.close()

            self.assertEqual("reviewed", review_state["status"])
            self.assertEqual("", review_state["current_note"])
            self.assertEqual("expense", review_state["last_review_financial_role"])
            self.assertEqual("override_backfill", review_state["last_review_source"])
            self.assertEqual("backfill_reviewed", review_event["event_type"])
            self.assertIsNone(review_event["old_status"])
            self.assertEqual("reviewed", review_event["new_status"])
            self.assertEqual("expense", review_event["review_financial_role"])
            self.assertEqual("", review_event["note"])
            self.assertEqual("override_backfill", review_event["source"])

    def test_cli_apply_semantic_review_csv_reports_summary(self) -> None:
        with repo_scratch_dir() as tmpdir:
            self._seed_suspicious_history(tmpdir)
            template_path = get_semantic_review_candidates_template_csv_path(tmpdir)
            export_semantic_review_candidates_template_csv(tmpdir, template_path)

            stdout = io.StringIO()
            with patch(
                "sys.argv",
                ["main.py", "--bank-root", str(tmpdir), "--apply-semantic-review-csv", str(template_path)],
            ):
                with redirect_stdout(stdout):
                    main()

            output = stdout.getvalue()
            self.assertIn("Semantic review CSV applied:", output)
            self.assertIn("applied_rows=0", output)

    def test_report_semantic_override_impact_compares_against_in_memory_baseline(self) -> None:
        with repo_scratch_dir() as tmpdir:
            transaction = make_transaction(
                1,
                "Swisscard credit card bill payment",
                "-900.00",
                "4480.00",
                booking_date=date(2026, 4, 4),
            )
            result = with_categorization(
                make_result(
                    batch_date="20260430",
                    transactions=(transaction,),
                    period_from=date(2026, 4, 1),
                    period_until=date(2026, 4, 30),
                ),
                (
                    make_assignment(
                        transaction,
                        canonical_merchant="Swisscard",
                        payment_type="transfer",
                        transaction_key="card-bill",
                        category="Transfers",
                        subcategory="Card Payment",
                    ),
                ),
            )
            persist_historical_ledger(result, tmpdir)
            set_financial_role_override(tmpdir, historical_transaction_id=1, financial_role="expense")

            markdown_path = get_semantic_override_impact_markdown_path(tmpdir)
            payload = report_semantic_override_impact(tmpdir, markdown_path)

            self.assertEqual(1, payload["summary"]["total_manual_overrides"])
            self.assertEqual(1, payload["summary"]["improved_suspicion_score_count"])
            self.assertEqual(1, len(payload["impact_rows"]))
            row = payload["impact_rows"][0]
            self.assertEqual("expense", row["current_financial_role"])
            self.assertEqual("expense", row["overridden_financial_role"])
            self.assertEqual("credit_card_payment", row["baseline_financial_role_without_override"])
            self.assertEqual("0", row["current_suspicion_score"])
            self.assertEqual("33", row["baseline_suspicion_score_without_override"])
            self.assertEqual("-33", row["suspicion_score_delta"])
            self.assertEqual("", row["current_review_priority_rank"])
            self.assertEqual("1", row["baseline_review_priority_rank_without_override"])
            self.assertTrue(str(payload["markdown_path"]).endswith("semantic_override_impact_report.md"))
            self.assertTrue(str(payload["csv_path"]).endswith("semantic_override_impact.csv"))
            self.assertTrue(payload["markdown_path"].exists())
            self.assertTrue(payload["csv_path"].exists())

    def test_cli_report_semantic_override_impact_writes_latest_batch_output(self) -> None:
        with repo_scratch_dir() as tmpdir:
            self._seed_suspicious_history(tmpdir)
            set_financial_role_override(tmpdir, historical_transaction_id=2, financial_role="expense")

            stdout = io.StringIO()
            with patch(
                "sys.argv",
                ["main.py", "--bank-root", str(tmpdir), "--report-semantic-override-impact"],
            ):
                with redirect_stdout(stdout):
                    main()

            markdown_path = tmpdir / "output" / "20260430" / "semantic_override_impact_report.md"
            csv_path = tmpdir / "output" / "20260430" / "semantic_override_impact.csv"
            self.assertTrue(markdown_path.exists())
            self.assertTrue(csv_path.exists())
            self.assertIn(str(markdown_path), stdout.getvalue())
            self.assertIn(str(csv_path), stdout.getvalue())

    @staticmethod
    def _seed_suspicious_history(tmpdir: Path) -> None:
        opening_balance = make_transaction(
            1,
            "Balance brought forward",
            "0.00",
            "5000.00",
            booking_date=date(2026, 4, 1),
            row_type="opening_balance",
            excluded_from_analytics=True,
        )
        housing_transfer = make_transaction(
            2,
            "Transfer to Landlord AG",
            "-1800.00",
            "3200.00",
            booking_date=date(2026, 4, 1),
        )
        unknown_groceries = make_transaction(
            3,
            "Mystery market purchase",
            "-275.00",
            "2925.00",
            booking_date=date(2026, 4, 2),
        )
        investment = make_transaction(
            4,
            "UBS Investment Foundation contribution",
            "-2500.00",
            "425.00",
            booking_date=date(2026, 4, 3),
        )
        result = with_categorization(
            make_result(
                batch_date="20260430",
                transactions=(opening_balance, housing_transfer, unknown_groceries, investment),
                period_from=date(2026, 4, 1),
                period_until=date(2026, 4, 30),
            ),
            (
                make_assignment(
                    opening_balance,
                    canonical_merchant="Balance brought forward",
                    payment_type="opening_balance",
                    transaction_key="opening-balance",
                    category="Transfers",
                    subcategory="Opening Balance",
                ),
                make_assignment(
                    housing_transfer,
                    canonical_merchant="Landlord AG",
                    payment_type="transfer",
                    transaction_key="housing-transfer",
                    category="Housing",
                ),
                make_assignment(
                    unknown_groceries,
                    canonical_merchant="Mystery Market",
                    payment_type="card",
                    transaction_key="unknown-groceries",
                    category="Groceries",
                ),
                make_assignment(
                    investment,
                    canonical_merchant="UBS Investment Foundation",
                    payment_type="transfer",
                    transaction_key="investment-transfer",
                    category="Investments",
                ),
            ),
        )
        persist_historical_ledger(result, tmpdir)

        connection = sqlite3.connect(tmpdir / "categorization.sqlite3")
        try:
            connection.execute(
                """
                UPDATE transaction_financial_semantics
                SET financial_role = ?, planning_role = ?, semantic_reason = ?, semantic_detail = ?
                WHERE historical_transaction_id = ?
                """,
                ("unknown", "unknown", "no_semantic_signal", "Manual test downgrade for suspect export", 3),
            )
            connection.commit()
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
