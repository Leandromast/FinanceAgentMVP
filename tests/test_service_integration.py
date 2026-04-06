from __future__ import annotations

import shutil
import unittest
from decimal import Decimal
from pathlib import Path

from finance_mvp.categorization.web_enrichment import OptionalWebMerchantEnricher, normalize_enrichment_result
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.parser.batch_discovery import select_latest_valid_batch
from finance_mvp.services.reconciliation_service import process_batch
from tests.support import repo_scratch_dir


class ServiceIntegrationTests(unittest.TestCase):
    def test_process_batch_writes_required_outputs(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        with repo_scratch_dir() as tmpdir:
            bank_root = tmpdir / "bank"
            bank_root.mkdir()
            shutil.copy(repo_root / "bank" / "20260403transactions.csv", bank_root / "20260403transactions.csv")
            shutil.copy(repo_root / "bank" / "20260403transactions.pdf", bank_root / "20260403transactions.pdf")

            batch = select_latest_valid_batch(bank_root)
            result = process_batch(batch, bank_root)

            self.assertEqual("20260403", result.batch.batch_date)
            self.assertTrue((bank_root / "output" / "20260403" / "normalized_transactions.csv").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "reconciliation_report.json").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "anomalies.csv").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "audit_summary.txt").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "document_comparison.json").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "categorized_transactions.csv").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "categorization_rules_export.json").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "merchant_aliases_export.json").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "historical_import_report.json").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "import_overlap_report.json").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "financial_semantics_report.json").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "monthly_summary.json").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "monthly_financial_view.json").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "monthly_category_summary.csv").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "recurrence_candidates.json").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "recurrence_candidates.csv").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "recurrence_expected_comparison.csv").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "recurrence_expected_comparison.md").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "financial_validation_report.xlsx").exists())
            self.assertTrue((bank_root / "output" / "20260403" / "categorization_review_queue.csv").exists())
            self.assertIsNotNone(result.historical_import_result)

    def test_process_batch_can_run_live_web_enrichment_when_explicitly_enabled(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        with repo_scratch_dir() as tmpdir:
            bank_root = tmpdir / "bank"
            bank_root.mkdir()
            shutil.copy(repo_root / "bank" / "20260403transactions.csv", bank_root / "20260403transactions.csv")
            shutil.copy(repo_root / "bank" / "20260403transactions.pdf", bank_root / "20260403transactions.pdf")

            calls: list[str] = []

            def fake_lookup(lookup_key: str, raw_description: str):
                calls.append(raw_description)
                return normalize_enrichment_result(
                    lookup_key=lookup_key,
                    canonical_merchant="Mystery Vendor AG",
                    payment_type="card",
                    category="Shopping",
                    subcategory="",
                    confidence=Decimal("0.82"),
                    provider_name="fake-web",
                )

            batch = select_latest_valid_batch(bank_root)
            result = process_batch(
                batch,
                bank_root,
                web_enricher=OptionalWebMerchantEnricher(fake_lookup),
                allow_live_web_review_lookup=True,
            )

            self.assertGreaterEqual(len(calls), 1)
            repository = CategorizationRepository(bank_root / "categorization.sqlite3")
            suggestions = repository.list_web_suggestions(source_domain="bank", batch_reference="20260403")
            self.assertGreaterEqual(len(suggestions), 1)
            self.assertTrue((bank_root / "output" / "20260403" / "categorization_review_queue.csv").exists())


if __name__ == "__main__":
    unittest.main()
