from __future__ import annotations

import json
from pathlib import Path

from finance_mvp.cards.categorization import categorize_cards
from finance_mvp.cards.service import get_available_card_statements, ingest_cards
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.domain.models import MerchantCategoryMapping
from finance_mvp.historical.service import (
    generate_financial_validation_report,
    get_financial_validation_report_path,
    list_import_history,
    list_monthly_financial_view,
)
from finance_mvp.services.reconciliation_service import get_available_batches, process_batch, process_latest_batch
from finance_mvp.ui.audit_data import AuditDataService


class OperationalDataService:
    def __init__(self, project_root: Path, *, bank_root: Path | None = None, cards_root: Path | None = None) -> None:
        self.project_root = Path(project_root)
        self.bank_root = Path(bank_root or (self.project_root / "bank"))
        self.cards_root = Path(cards_root or (self.project_root / "cards"))
        self.audit_service = AuditDataService(
            self.project_root,
            bank_root=self.bank_root,
            cards_root=self.cards_root,
        )

    def list_bank_batches(self):
        return get_available_batches(self.bank_root)

    def list_card_statements(self):
        return get_available_card_statements(self.cards_root)

    def list_card_output_keys(self) -> tuple[str, ...]:
        output_root = self.cards_root / "output"
        if not output_root.exists():
            return ()
        return tuple(sorted(item.name for item in output_root.iterdir() if item.is_dir()))

    def run_bank_reconciliation(self, batch_date: str | None = None):
        if batch_date:
            batch = next((item for item in self.list_bank_batches() if item.batch_date == batch_date), None)
            if batch is None:
                raise ValueError(f"Unknown bank batch: {batch_date}")
            return process_batch(batch, self.bank_root)
        return process_latest_batch(self.bank_root)

    def ingest_card_statements(self):
        return ingest_cards(self.cards_root)

    def categorize_card_statements(self):
        return categorize_cards(self.cards_root)

    def export_validation_workbook(self, batch_date: str | None = None) -> Path:
        output_path = get_financial_validation_report_path(self.bank_root, batch_date=batch_date)
        return generate_financial_validation_report(self.bank_root, output_path)

    def load_transactions(self):
        return self.audit_service.load_transaction_rows()

    def load_suggestions(self):
        return self.audit_service.load_suggestion_rows()

    def load_duplicates(self):
        return self.audit_service.load_duplicate_rows()

    def load_groups(self):
        return self.audit_service.load_group_rows()

    def load_summary_metrics(self) -> dict[str, object]:
        return self.audit_service.load_summary_metrics()

    def list_import_history(self):
        return list_import_history(self.bank_root)

    def list_monthly_view(self):
        return list_monthly_financial_view(self.bank_root)

    def category_choices(self):
        return self.audit_service.category_choices()

    def find_transaction(self, record_key: str):
        return next((row for row in self.load_transactions() if row.record_key == record_key), None)

    def save_transaction_category(self, record_keys: tuple[str, ...], *, category: str, subcategory: str) -> int:
        return self.audit_service.save_transaction_category(record_keys, category=category, subcategory=subcategory)

    def save_group_override(self, record_keys: tuple[str, ...], *, group_label: str) -> int:
        return self.audit_service.save_group_override(record_keys, group_label=group_label)

    def save_validation_state(self, record_keys: tuple[str, ...], *, validation_status: str, note: str = "") -> int:
        return self.audit_service.save_validation_state(
            record_keys,
            validation_status=validation_status,
            note=note,
        )

    def apply_suggestion_decision(
        self,
        suggestion_keys: tuple[str, ...],
        *,
        decision: str,
        note: str = "",
    ) -> dict[str, object]:
        selected = tuple(
            row
            for row in self.load_suggestions()
            if f"{row.source_system}:{row.suggestion_id}" in set(suggestion_keys)
        )
        return self.audit_service.apply_suggestion_decision(selected, decision=decision, note=note)

    def save_alias(
        self,
        source_system: str,
        *,
        alias: str,
        canonical_merchant: str,
        payment_type: str,
    ) -> None:
        repository = self._categorization_repository(source_system)
        repository.upsert_alias(alias.strip(), canonical_merchant.strip(), payment_type.strip())

    def save_mapping(
        self,
        source_system: str,
        *,
        canonical_merchant: str,
        category: str,
        subcategory: str,
        mapping_source: str = "operations_ui",
    ) -> None:
        repository = self._categorization_repository(source_system)
        repository.upsert_merchant_mapping(
            MerchantCategoryMapping(
                canonical_merchant=canonical_merchant.strip(),
                default_category=category.strip(),
                default_subcategory=subcategory.strip(),
                mapping_source=mapping_source,
                enabled=True,
            )
        )

    def list_rules(self, source_system: str):
        database_path = self._categorization_database(source_system)
        if not database_path.exists():
            return ()
        return CategorizationRepository(database_path).fetch_rules()

    def list_mappings(self, source_system: str):
        database_path = self._categorization_database(source_system)
        if not database_path.exists():
            return ()
        return CategorizationRepository(database_path).fetch_merchant_mappings()

    def set_mapping_enabled(self, source_system: str, canonical_merchant: str, enabled: bool) -> None:
        repository = self._categorization_repository(source_system)
        repository.set_merchant_mapping_enabled(canonical_merchant, enabled)

    def delete_mapping(self, source_system: str, canonical_merchant: str) -> None:
        repository = self._categorization_repository(source_system)
        repository.delete_merchant_mapping(canonical_merchant)

    def read_bank_output(self, name: str, *, batch_date: str | None = None) -> str:
        selected = batch_date or self._latest_bank_batch_date()
        if not selected:
            return "No bank batch available."
        return self._read_output(self.bank_root / "output" / selected / name)

    def read_card_output(self, name: str, *, statement_key: str | None = None) -> str:
        selected = statement_key or self._latest_card_output_key() or self._latest_card_statement_key()
        if not selected:
            return "No card statement available."
        output_path = self.cards_root / "output" / selected / name
        if not output_path.exists():
            fallback = self._match_card_output_key(selected)
            if fallback is not None:
                output_path = self.cards_root / "output" / fallback / name
        return self._read_output(output_path)

    def _latest_bank_batch_date(self) -> str | None:
        valid = [batch.batch_date for batch in self.list_bank_batches() if batch.is_valid and batch.batch_date]
        return max(valid) if valid else None

    def _latest_card_statement_key(self) -> str | None:
        valid = [item.statement_key for item in self.list_card_statements() if item.is_valid and item.statement_key]
        return max(valid) if valid else None

    def _latest_card_output_key(self) -> str | None:
        keys = self.list_card_output_keys()
        return keys[-1] if keys else None

    def _match_card_output_key(self, statement_key: str) -> str | None:
        matches = [key for key in self.list_card_output_keys() if key.startswith(statement_key)]
        if len(matches) == 1:
            return matches[0]
        return None

    def _categorization_database(self, source_system: str) -> Path:
        if source_system == "bank":
            return self.bank_root / "categorization.sqlite3"
        if source_system == "card":
            return self.cards_root / "card_categorization.sqlite3"
        raise ValueError(f"Unsupported source system: {source_system}")

    def _categorization_repository(self, source_system: str) -> CategorizationRepository:
        return CategorizationRepository(self._categorization_database(source_system))

    @staticmethod
    def _read_output(path: Path) -> str:
        if not path.exists():
            return f"Missing output: {path}"
        if path.suffix.lower() == ".json":
            try:
                return json.dumps(json.loads(path.read_text(encoding="utf-8")), indent=2, ensure_ascii=False)
            except json.JSONDecodeError:
                pass
        return path.read_text(encoding="utf-8")
