from __future__ import annotations

import shutil
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from finance_mvp.cards.categorization import categorize_cards
from finance_mvp.cards.service import ingest_cards
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.categorization.web_enrichment import OptionalWebMerchantEnricher, normalize_enrichment_result
from finance_mvp.categorization.web_review import (
    generate_bank_web_review_candidates_from_result,
    generate_card_web_review_candidates_from_result,
)
from finance_mvp.services.reconciliation_service import get_available_batches
from finance_mvp.parser.batch_discovery import select_latest_valid_batch
from finance_mvp.services.reconciliation_service import process_batch
from finance_mvp.ui.audit_data import AuditStateRepository
from finance_mvp.ui.operations_data import OperationalDataService
from tests.support import repo_scratch_dir


class OperationalDataServiceTests(unittest.TestCase):
    def _prepare_operational_service(
        self,
        tmpdir: Path,
        *,
        include_bank: bool = True,
        include_cards: bool = True,
    ) -> tuple[OperationalDataService, Path, Path, object | None, tuple[object, ...]]:
        repo_root = Path(__file__).resolve().parents[1]
        bank_root = tmpdir / "bank"
        cards_root = tmpdir / "cards"
        bank_root.mkdir()
        cards_root.mkdir()

        bank_result = None
        card_results: tuple[object, ...] = ()

        if include_bank:
            shutil.copy(repo_root / "bank" / "20260403transactions.csv", bank_root / "20260403transactions.csv")
            shutil.copy(repo_root / "bank" / "20260403transactions.pdf", bank_root / "20260403transactions.pdf")
            bank_result = process_batch(select_latest_valid_batch(bank_root), bank_root)
        if include_cards:
            shutil.copy(repo_root / "cards" / "202603_SCinvoice.csv", cards_root / "202603_SCinvoice.csv")
            shutil.copy(repo_root / "cards" / "202603_SCinvoice.pdf", cards_root / "202603_SCinvoice.pdf")
            ingest_cards(cards_root)
            card_results = categorize_cards(cards_root)

        service = OperationalDataService(tmpdir, bank_root=bank_root, cards_root=cards_root)
        return service, bank_root, cards_root, bank_result, card_results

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

    def test_service_loads_bank_reconciliation_snapshot_from_existing_outputs(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, _, _, bank_result, _ = self._prepare_operational_service(tmpdir, include_cards=False)

            snapshot = service.load_bank_reconciliation_snapshot(bank_result.batch.batch_date if bank_result is not None else None)

            self.assertIsNotNone(snapshot)
            assert snapshot is not None
            self.assertEqual("20260403", snapshot.batch_date)
            self.assertEqual(len(bank_result.reconciliation_rows), len(snapshot.transactions))
            self.assertEqual(len(bank_result.anomalies), len(snapshot.anomalies))
            self.assertEqual(204, snapshot.summary_metrics["transaction_count"])
            self.assertTrue(snapshot.comparison["closing_balance_match"])
            self.assertIn("Lote: 20260403", snapshot.summary_text)
            self.assertEqual("11", snapshot.transactions[0].source_row_number)
            self.assertEqual("matched", snapshot.transactions[0].reconciliation_status)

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

    def test_service_can_create_narrow_local_rules_for_bank_and_card_rows(self) -> None:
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
            bank_row = next(row for row in service.load_transactions() if row.source_system == "bank")
            card_row = next(row for row in service.load_transactions() if row.source_system == "card")

            bank_rule_id = service.create_narrow_local_rule(
                bank_row.record_key,
                category=bank_row.category,
                subcategory=bank_row.subcategory,
            )
            card_rule_id = service.create_narrow_local_rule(
                card_row.record_key,
                category=card_row.category,
                subcategory=card_row.subcategory,
            )

            bank_repo = CategorizationRepository(bank_root / "categorization.sqlite3")
            card_repo = CategorizationRepository(cards_root / "card_categorization.sqlite3")

            bank_rule = next(rule for rule in bank_repo.fetch_rules() if rule.rule_id == bank_rule_id)
            card_rule = next(rule for rule in card_repo.fetch_rules() if rule.rule_id == card_rule_id)

            self.assertEqual("operations_ui", bank_rule.source)
            self.assertEqual("operations_ui", card_rule.source)
            self.assertTrue(
                any(
                    condition.field_name == "raw_description"
                    and condition.operator == "equals"
                    and condition.value == bank_row.raw_description
                    for condition in bank_rule.conditions
                )
            )
            self.assertTrue(
                any(
                    condition.field_name == "raw_description"
                    and condition.operator == "equals"
                    and condition.value == card_row.raw_description
                    for condition in card_rule.conditions
                )
            )

    def test_service_preview_grouping_rule_supports_both_scope_and_absolute_amount(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service = OperationalDataService(tmpdir, bank_root=tmpdir / "bank", cards_root=tmpdir / "cards")
            service.load_transactions = lambda: (
                SimpleNamespace(
                    source_system="bank",
                    canonical_merchant="Coffee Shop",
                    raw_description="Coffee Shop Basel",
                    amount=Decimal("-12.00"),
                    booking_date="2026-04-02",
                    value_date="2026-04-02",
                    batch_reference="20260403",
                ),
                SimpleNamespace(
                    source_system="card",
                    canonical_merchant="Coffee Shop",
                    raw_description="Coffee Shop Zurich",
                    amount=Decimal("-12.00"),
                    booking_date="2026-03-24",
                    value_date="2026-03-24",
                    batch_reference="202603_UBSCCinvoice",
                ),
                SimpleNamespace(
                    source_system="card",
                    canonical_merchant="Coffee Shop",
                    raw_description="Coffee Shop Geneva",
                    amount=Decimal("-8.00"),
                    booking_date="2026-03-25",
                    value_date="2026-03-25",
                    batch_reference="202603_UBSCCinvoice",
                ),
            )

            preview = service.preview_grouping_rule(
                source_scope="both",
                template_key="merchant_description_amount",
                canonical_merchant="Coffee Shop",
                description_contains="Coffee Shop",
                amount_operator="=",
                amount_value="12.00",
            )

            self.assertEqual(2, preview.total_matches)
            self.assertEqual(1, preview.bank_matches)
            self.assertEqual(1, preview.card_matches)
            self.assertEqual(2, len(preview.matched_rows))

    def test_service_preview_grouping_rule_supports_merchant_plus_amount_without_description(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service = OperationalDataService(tmpdir, bank_root=tmpdir / "bank", cards_root=tmpdir / "cards")
            service.load_transactions = lambda: (
                SimpleNamespace(
                    source_system="bank",
                    canonical_merchant="Coffee Shop",
                    raw_description="Coffee Shop Basel",
                    amount=Decimal("-12.00"),
                    booking_date="2026-04-02",
                    value_date="2026-04-02",
                    batch_reference="20260403",
                ),
                SimpleNamespace(
                    source_system="card",
                    canonical_merchant="Coffee Shop",
                    raw_description="Coffee Shop Zurich",
                    amount=Decimal("-12.00"),
                    booking_date="2026-03-24",
                    value_date="2026-03-24",
                    batch_reference="202603_UBSCCinvoice",
                ),
                SimpleNamespace(
                    source_system="card",
                    canonical_merchant="Coffee Shop",
                    raw_description="Coffee Shop Geneva",
                    amount=Decimal("-8.00"),
                    booking_date="2026-03-25",
                    value_date="2026-03-25",
                    batch_reference="202603_UBSCCinvoice",
                ),
            )

            preview = service.preview_grouping_rule(
                source_scope="both",
                template_key="merchant_amount",
                canonical_merchant="Coffee Shop",
                amount_operator="=",
                amount_value="12.00",
            )

            self.assertEqual(2, preview.total_matches)
            self.assertEqual(1, preview.bank_matches)
            self.assertEqual(1, preview.card_matches)
            self.assertEqual(2, len(preview.matched_rows))

    def test_service_save_grouping_rule_persists_and_applies_to_loaded_bank_rows(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, _, _, _, _ = self._prepare_operational_service(tmpdir, include_cards=False)

            target_row = next(row for row in service.load_transactions() if row.source_system == "bank")
            merchant = target_row.canonical_merchant or target_row.raw_description
            rule_id = service.save_grouping_rule(
                source_scope="bank",
                group_label="Operator Coffee Group",
                category="Dining",
                subcategory="Coffee",
                template_key="merchant",
                canonical_merchant=merchant,
            )

            grouping_rules = AuditStateRepository(tmpdir / "audit.sqlite3").list_grouping_rules()
            refreshed_row = next(row for row in service.load_transactions() if row.record_key == target_row.record_key)

            self.assertGreater(rule_id, 0)
            self.assertEqual(1, len(grouping_rules))
            self.assertEqual("bank", grouping_rules[0].source_scope)
            self.assertEqual("Operator Coffee Group", grouping_rules[0].group_label)
            self.assertEqual("Dining", grouping_rules[0].category)
            self.assertEqual("Coffee", grouping_rules[0].subcategory)
            self.assertEqual("Operator Coffee Group", refreshed_row.group_label)
            self.assertEqual("Dining", refreshed_row.category)
            self.assertEqual("Coffee", refreshed_row.subcategory)
            self.assertEqual("grouping_rule", refreshed_row.category_source)

    def test_service_save_grouping_rule_applies_category_and_subcategory_after_reload_for_bank_and_card(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, bank_root, cards_root, _, _ = self._prepare_operational_service(tmpdir)

            bank_row = next(row for row in service.load_transactions() if row.source_system == "bank" and row.canonical_merchant == "SBB")
            card_row = next(
                row
                for row in service.load_transactions()
                if row.source_system == "card" and row.canonical_merchant == "SBB"
            )

            service.save_grouping_rule(
                source_scope="both",
                group_label="Transit Routine",
                category="Transport",
                subcategory="Public Transport",
                template_key="merchant",
                canonical_merchant="SBB",
            )

            reloaded = OperationalDataService(tmpdir, bank_root=bank_root, cards_root=cards_root)
            refreshed_rows = {row.record_key: row for row in reloaded.load_transactions()}

            refreshed_bank = refreshed_rows[bank_row.record_key]
            refreshed_card = refreshed_rows[card_row.record_key]

            self.assertEqual("Transit Routine", refreshed_bank.group_label)
            self.assertEqual("Transport", refreshed_bank.category)
            self.assertEqual("Public Transport", refreshed_bank.subcategory)
            self.assertEqual("grouping_rule", refreshed_bank.category_source)

            self.assertEqual("Transit Routine", refreshed_card.group_label)
            self.assertEqual("Transport", refreshed_card.category)
            self.assertEqual("Public Transport", refreshed_card.subcategory)
            self.assertEqual("grouping_rule", refreshed_card.category_source)

    def test_service_grouping_rule_does_not_override_manual_category_override(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, _, _, _, _ = self._prepare_operational_service(tmpdir)

            target_row = next(row for row in service.load_transactions() if row.source_system == "bank" and row.canonical_merchant == "SBB")
            service.save_transaction_category((target_row.record_key,), category="Operator Manual", subcategory="Pinned")

            service.save_grouping_rule(
                source_scope="bank",
                group_label="Transit Routine",
                category="Transport",
                subcategory="Public Transport",
                template_key="merchant",
                canonical_merchant="SBB",
            )

            refreshed_row = next(row for row in service.load_transactions() if row.record_key == target_row.record_key)

            self.assertEqual("Transit Routine", refreshed_row.group_label)
            self.assertEqual("Operator Manual", refreshed_row.category)
            self.assertEqual("Pinned", refreshed_row.subcategory)
            self.assertEqual("manual_override", refreshed_row.category_source)
            self.assertTrue(refreshed_row.user_override)

    def test_service_save_grouping_rule_requires_category_and_subcategory(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service = OperationalDataService(tmpdir, bank_root=tmpdir / "bank", cards_root=tmpdir / "cards")

            with self.assertRaisesRegex(ValueError, "Category is required."):
                service.save_grouping_rule(
                    source_scope="bank",
                    group_label="Coffee Routine",
                    category="",
                    subcategory="Coffee",
                    template_key="merchant",
                    canonical_merchant="Coffee Shop",
                )

            with self.assertRaisesRegex(ValueError, "Subcategory is required."):
                service.save_grouping_rule(
                    source_scope="bank",
                    group_label="Coffee Routine",
                    category="Dining",
                    subcategory="",
                    template_key="merchant",
                    canonical_merchant="Coffee Shop",
                )

    def test_service_rule_governance_can_disable_clone_and_delete_rules(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, bank_root, _, _, _ = self._prepare_operational_service(tmpdir, include_cards=False)

            original_rule = next(rule for rule in service.list_rules("bank") if rule.rule_id is not None)
            assert original_rule.rule_id is not None

            service.set_rule_enabled("bank", original_rule.rule_id, False)
            disabled_rule = next(rule for rule in service.list_rules("bank") if rule.rule_id == original_rule.rule_id)
            self.assertFalse(disabled_rule.is_active)

            cloned_rule_id = service.clone_rule("bank", original_rule.rule_id)
            cloned_rule = next(rule for rule in service.list_rules("bank") if rule.rule_id == cloned_rule_id)
            self.assertFalse(cloned_rule.is_active)
            self.assertEqual(f"{original_rule.name} (copy)", cloned_rule.name)
            self.assertEqual(f"{original_rule.source}_clone", cloned_rule.source)
            self.assertEqual(original_rule.conditions, cloned_rule.conditions)

            service.delete_rule("bank", cloned_rule_id)
            remaining_rule_ids = {rule.rule_id for rule in service.list_rules("bank")}
            self.assertNotIn(cloned_rule_id, remaining_rule_ids)

            bank_repo = CategorizationRepository(bank_root / "categorization.sqlite3")
            self.assertIsNone(next((rule for rule in bank_repo.fetch_rules() if rule.rule_id == cloned_rule_id), None))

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
            target_row = next(row for row in duplicate_rows if row.source_system == "bank" and row.batch_reference == "20260404")
            self.assertTrue(target_row.canonical_record_key.startswith("bank:"))
            self.assertIsNotNone(service.find_transaction(target_row.canonical_record_key))

    def test_service_save_transaction_category_persists_manual_override_and_review_state(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, _, _, _, _ = self._prepare_operational_service(tmpdir)

            bank_row = next(
                row for row in service.load_transactions() if row.source_system == "bank" and row.category_source == "uncategorized"
            )
            card_row = next(
                row for row in service.load_transactions() if row.source_system == "card" and row.category_source == "uncategorized"
            )

            self.assertEqual(1, service.save_transaction_category((bank_row.record_key,), category="Shopping", subcategory="Manual"))
            self.assertEqual(1, service.save_transaction_category((card_row.record_key,), category="Health", subcategory="Manual"))

            refreshed_rows = {row.record_key: row for row in service.load_transactions()}
            refreshed_bank = refreshed_rows[bank_row.record_key]
            refreshed_card = refreshed_rows[card_row.record_key]
            audit_states = AuditStateRepository(tmpdir / "audit.sqlite3").list_states()

            self.assertEqual("Shopping", refreshed_bank.category)
            self.assertEqual("Manual", refreshed_bank.subcategory)
            self.assertEqual("manual_override", refreshed_bank.category_source)
            self.assertTrue(refreshed_bank.user_override)
            self.assertEqual("validated", refreshed_bank.validation_status)

            self.assertEqual("Health", refreshed_card.category)
            self.assertEqual("Manual", refreshed_card.subcategory)
            self.assertEqual("manual_override", refreshed_card.category_source)
            self.assertTrue(refreshed_card.user_override)
            self.assertEqual("validated", refreshed_card.validation_status)

            self.assertEqual("validated", str(audit_states[bank_row.record_key]["validation_status"]))
            self.assertEqual("validated", str(audit_states[card_row.record_key]["validation_status"]))

    def test_service_save_transaction_category_persists_new_category_definition(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, bank_root, cards_root, _, _ = self._prepare_operational_service(tmpdir)

            bank_row = next(row for row in service.load_transactions() if row.source_system == "bank")
            card_row = next(row for row in service.load_transactions() if row.source_system == "card")

            service.save_transaction_category((bank_row.record_key,), category="Operator New", subcategory="Bank Manual")
            service.save_transaction_category((card_row.record_key,), category="Operator New", subcategory="Card Manual")

            bank_repo = CategorizationRepository(bank_root / "categorization.sqlite3")
            card_repo = CategorizationRepository(cards_root / "card_categorization.sqlite3")

            self.assertIn(
                ("Operator New", "Bank Manual"),
                {(item.category, item.subcategory) for item in bank_repo.fetch_categories()},
            )
            self.assertIn(
                ("Operator New", "Card Manual"),
                {(item.category, item.subcategory) for item in card_repo.fetch_categories()},
            )

    def test_service_save_alias_and_mapping_persist_from_real_transaction_context(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, bank_root, cards_root, _, _ = self._prepare_operational_service(tmpdir)

            bank_row = next(
                row for row in service.load_transactions() if row.source_system == "bank" and row.category_source == "uncategorized"
            )
            card_row = next(
                row for row in service.load_transactions() if row.source_system == "card" and row.category_source == "uncategorized"
            )

            service.save_alias(
                bank_row.source_system,
                alias=bank_row.raw_description,
                canonical_merchant="Swisscard AECS GmbH",
                payment_type=bank_row.payment_type,
            )
            service.save_mapping(
                card_row.source_system,
                canonical_merchant="Claude.ai",
                category="Shopping",
                subcategory="Digital",
            )

            bank_repo = CategorizationRepository(bank_root / "categorization.sqlite3")
            card_repo = CategorizationRepository(cards_root / "card_categorization.sqlite3")
            mapping = card_repo.fetch_merchant_mapping("Claude.ai")

            self.assertEqual(("Swisscard AECS GmbH", bank_row.payment_type), bank_repo.fetch_alias(bank_row.raw_description))
            self.assertIsNotNone(mapping)
            self.assertEqual("Shopping", mapping.default_category)
            self.assertEqual("Digital", mapping.default_subcategory)
            self.assertEqual("operations_ui", mapping.mapping_source)

    def test_service_save_grouping_rule_persists_new_category_definition(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, bank_root, _, _, _ = self._prepare_operational_service(tmpdir, include_cards=False)

            service.save_grouping_rule(
                source_scope="bank",
                group_label="Operator Fresh Group",
                category="Operator New",
                subcategory="Grouping Manual",
                template_key="merchant",
                canonical_merchant="Coffee Shop",
            )

            bank_repo = CategorizationRepository(bank_root / "categorization.sqlite3")
            self.assertIn(
                ("Operator New", "Grouping Manual"),
                {(item.category, item.subcategory) for item in bank_repo.fetch_categories()},
            )

    def test_service_list_mappings_exposes_alias_source_and_mapping_source_for_grid(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, _, _, _, _ = self._prepare_operational_service(tmpdir, include_cards=False)

            target_row = next(
                row for row in service.load_transactions() if row.source_system == "bank" and row.category_source == "uncategorized"
            )
            service.save_alias(
                "bank",
                alias=target_row.raw_description,
                canonical_merchant="Swisscard AECS GmbH",
                payment_type=target_row.payment_type,
            )
            service.save_mapping(
                "bank",
                canonical_merchant="Swisscard AECS GmbH",
                category="Transfers",
                subcategory="Card Payment",
            )

            mappings = service.list_mappings("bank")

            self.assertEqual(1, len(mappings))
            mapping = mappings[0]
            self.assertEqual("Swisscard AECS GmbH", mapping.canonical_merchant)
            self.assertEqual(target_row.raw_description, mapping.alias_source)
            self.assertEqual("Transfers", mapping.default_category)
            self.assertEqual("Card Payment", mapping.default_subcategory)
            self.assertEqual("operations_ui", mapping.mapping_source)

    def test_service_apply_validated_card_suggestion_promotes_local_knowledge_and_refreshes_rows(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, _, cards_root, _, card_results = self._prepare_operational_service(tmpdir, include_bank=False)
            target_row = next(
                row
                for row in service.load_transactions()
                if row.source_system == "card" and row.raw_description == "CLAUDE.AI SUBSCRIPTION, SAN FRANCISCO"
            )

            generate_card_web_review_candidates_from_result(
                cards_root,
                card_results[0],
                web_enricher=OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: (
                        normalize_enrichment_result(
                            lookup_key=lookup_key,
                            canonical_merchant="Claude.ai",
                            payment_type=target_row.payment_type,
                            category="Shopping",
                            subcategory="",
                            confidence="0.88",
                            provider_name="test-web",
                        )
                        if raw_description == target_row.raw_description
                        else None
                    )
                ),
                allow_live_lookup=True,
            )

            suggestion = next(
                row for row in service.load_suggestions()
                if row.source_system == "card" and row.raw_description == target_row.raw_description
            )
            summary = service.apply_suggestion_decision(
                (f"card:{suggestion.suggestion_id}",),
                decision="validated",
                note="scratch-validated",
            )

            refreshed_suggestion = next(
                row for row in service.load_suggestions()
                if row.source_system == "card" and row.suggestion_id == suggestion.suggestion_id
            )
            refreshed_row = next(
                row for row in service.load_transactions()
                if row.source_system == "card" and row.raw_description == target_row.raw_description
            )
            card_repo = CategorizationRepository(cards_root / "card_categorization.sqlite3")

            self.assertIsNone(summary["bank"])
            self.assertEqual(1, summary["card"]["validated_rows"])
            self.assertEqual("validated", refreshed_suggestion.review_status)
            self.assertEqual("scratch-validated", refreshed_suggestion.review_note)
            self.assertEqual("Shopping", refreshed_row.category)
            self.assertEqual("", refreshed_row.subcategory)
            self.assertEqual("merchant_mapping", refreshed_row.category_source)
            self.assertEqual(("Claude.ai", target_row.payment_type), card_repo.fetch_alias(target_row.raw_description))
            mapping = card_repo.fetch_merchant_mapping("Claude.ai")
            self.assertIsNotNone(mapping)
            self.assertEqual("validated_web_suggestion", mapping.mapping_source)

    def test_service_apply_rejected_card_suggestion_persists_rejection(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, _, cards_root, _, card_results = self._prepare_operational_service(tmpdir, include_bank=False)
            target_row = next(
                row for row in service.load_transactions() if row.source_system == "card" and row.category_source == "uncategorized"
            )

            generate_card_web_review_candidates_from_result(
                cards_root,
                card_results[0],
                web_enricher=OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: (
                        normalize_enrichment_result(
                            lookup_key=lookup_key,
                            canonical_merchant="Claude.ai",
                            payment_type=target_row.payment_type,
                            category="Shopping",
                            subcategory="",
                            confidence="0.86",
                            provider_name="test-web",
                        )
                        if raw_description == target_row.raw_description
                        else None
                    )
                ),
                allow_live_lookup=True,
            )

            suggestion = next(
                row for row in service.load_suggestions()
                if row.source_system == "card" and row.raw_description == target_row.raw_description
            )
            summary = service.apply_suggestion_decision(
                (f"card:{suggestion.suggestion_id}",),
                decision="rejected",
                note="scratch-rejected",
            )

            refreshed = next(
                row for row in service.load_suggestions()
                if row.source_system == "card" and row.suggestion_id == suggestion.suggestion_id
            )

            self.assertIsNone(summary["bank"])
            self.assertEqual(1, summary["card"]["rejected_rows"])
            self.assertEqual("rejected", refreshed.review_status)
            self.assertEqual("scratch-rejected", refreshed.review_note)

    def test_service_apply_deferred_bank_suggestion_persists_deferred_status(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, bank_root, _, bank_result, _ = self._prepare_operational_service(tmpdir, include_cards=False)
            target_row = next(
                row for row in service.load_transactions() if row.source_system == "bank" and row.category_source == "uncategorized"
            )

            generate_bank_web_review_candidates_from_result(
                bank_root,
                bank_result,
                web_enricher=OptionalWebMerchantEnricher(
                    lambda lookup_key, raw_description: (
                        normalize_enrichment_result(
                            lookup_key=lookup_key,
                            canonical_merchant="Deferred Merchant",
                            payment_type=target_row.payment_type,
                            category="Shopping",
                            subcategory="",
                            confidence="0.82",
                            provider_name="test-web",
                        )
                        if raw_description == target_row.raw_description
                        else None
                    )
                ),
                allow_live_lookup=True,
            )

            suggestion = next(
                row for row in service.load_suggestions()
                if row.source_system == "bank" and row.raw_description == target_row.raw_description
            )
            summary = service.apply_suggestion_decision(
                (f"bank:{suggestion.suggestion_id}",),
                decision="deferred",
                note="scratch-deferred",
            )

            refreshed = next(
                row for row in service.load_suggestions()
                if row.source_system == "bank" and row.suggestion_id == suggestion.suggestion_id
            )

            self.assertEqual(0, summary["bank"]["validated_rows"])
            self.assertEqual(0, summary["bank"]["rejected_rows"])
            self.assertEqual("deferred", refreshed.review_status)
            self.assertEqual("scratch-deferred", refreshed.review_note)

    def test_service_can_preview_and_delete_bank_batch_with_rehomed_rows(self) -> None:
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
            preview = service.preview_batch_delete("bank", "20260403")

            self.assertEqual("bank", preview.source_system)
            self.assertEqual("20260403", preview.identifier)
            self.assertGreater(preview.affected_row_count, 0)
            self.assertGreater(preview.canonical_rows_rehomed, 0)

            result = service.delete_batch("bank", "20260403")

            self.assertEqual("bank", result.source_system)
            self.assertNotIn("20260403", service.list_delete_targets("bank"))
            bank_rows = tuple(row for row in service.load_transactions() if row.source_system == "bank")
            opus_rows = tuple(
                row
                for row in bank_rows
                if "Transaction no. 9934592LK9379782" in row.raw_description
            )
            self.assertEqual(1, len(opus_rows))
            self.assertEqual("20260404", opus_rows[0].batch_reference)
            self.assertEqual(1, opus_rows[0].seen_in_batches_count)
            self.assertFalse(opus_rows[0].duplicate_import_flag)

    def test_service_keeps_card_deletion_blocked_in_v1(self) -> None:
        with repo_scratch_dir() as tmpdir:
            service, _, _, _, _ = self._prepare_operational_service(tmpdir, include_bank=False)

            self.assertEqual((), service.list_delete_targets("card"))
            preview = service.preview_batch_delete("card", "202603_SCinvoice")

            self.assertFalse(preview.can_delete)
            self.assertIn("not yet supported safely", preview.block_reason)


if __name__ == "__main__":
    unittest.main()
