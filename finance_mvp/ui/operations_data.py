from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from finance_mvp.cards.categorization import categorize_cards
from finance_mvp.cards.service import get_available_card_statements, ingest_cards
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.domain.models import CategoryRule, MerchantCategoryMapping, RuleCondition
from finance_mvp.historical.service import (
    generate_financial_validation_report,
    get_financial_validation_report_path,
    list_import_history,
    list_monthly_financial_view,
)
from finance_mvp.services.batch_delete_service import BatchDeletePreview, BatchDeleteResult, BatchDeleteService
from finance_mvp.services.reconciliation_service import get_available_batches, process_batch, process_latest_batch
from finance_mvp.ui.audit_data import AuditDataService, GroupingRuleRecord


@dataclass(frozen=True)
class BankReconciliationTransactionRow:
    source_row_number: str
    booking_date: str
    value_date: str
    raw_description: str
    counterparty_guess: str
    debit: str
    credit: str
    signed_amount: str
    running_balance: str
    row_type: str
    reconciliation_status: str
    reconciliation_difference: str


@dataclass(frozen=True)
class BankReconciliationAnomalyRow:
    category: str
    severity: str
    source_row_number: str
    transaction_number: str
    message: str


@dataclass(frozen=True)
class BankReconciliationSnapshot:
    batch_date: str
    summary_text: str
    summary_metrics: dict[str, object]
    comparison: dict[str, object]
    transactions: tuple[BankReconciliationTransactionRow, ...]
    anomalies: tuple[BankReconciliationAnomalyRow, ...]


@dataclass(frozen=True)
class MerchantMappingGridRow:
    canonical_merchant: str
    alias_source: str
    default_category: str
    default_subcategory: str
    mapping_source: str
    enabled: bool
    last_used: str | None
    last_updated: str | None


@dataclass(frozen=True)
class GroupingRulePreviewMatch:
    source_system: str
    booking_date: str
    merchant: str
    raw_description: str
    amount: Decimal
    batch_reference: str
    category: str
    subcategory: str


@dataclass(frozen=True)
class GroupingRulePreview:
    source_scope: str
    total_matches: int
    bank_matches: int
    card_matches: int
    matched_rows: tuple[GroupingRulePreviewMatch, ...]


class OperationalDataService:
    def __init__(self, project_root: Path, *, bank_root: Path | None = None, cards_root: Path | None = None) -> None:
        self.project_root = Path(project_root)
        self.bank_root = Path(bank_root or (self.project_root / "bank"))
        self.cards_root = Path(cards_root or (self.project_root / "cards"))
        self.batch_delete_service = BatchDeleteService(
            self.project_root,
            bank_root=self.bank_root,
            cards_root=self.cards_root,
        )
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

    def list_delete_targets(self, source_system: str) -> tuple[str, ...]:
        if source_system == "bank":
            return self.batch_delete_service.list_bank_delete_targets()
        if source_system == "card":
            return ()
        raise ValueError(f"Unsupported source system: {source_system}")

    def preview_batch_delete(self, source_system: str, identifier: str) -> BatchDeletePreview:
        return self.batch_delete_service.preview(source_system, identifier)

    def delete_batch(self, source_system: str, identifier: str) -> BatchDeleteResult:
        return self.batch_delete_service.delete(source_system, identifier)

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

    def category_names(self) -> tuple[str, ...]:
        names = {item.category for item in self.audit_service.category_definitions() if item.category}
        return tuple(sorted(names))

    def subcategory_names(self) -> tuple[str, ...]:
        names = {item.subcategory for item in self.audit_service.category_definitions() if item.subcategory}
        return tuple(sorted(names))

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

    def create_narrow_local_rule(
        self,
        record_key: str,
        *,
        category: str,
        subcategory: str,
    ) -> int:
        row = self.find_transaction(record_key)
        if row is None:
            raise ValueError(f"Unknown transaction: {record_key}")
        source_system = str(row.source_system or "").strip().lower()
        repository = self._categorization_repository(source_system)
        category_value = category.strip()
        subcategory_value = subcategory.strip()
        canonical_merchant = (row.canonical_merchant or "").strip() or row.raw_description.strip()
        payment_type = (row.payment_type or "").strip()
        raw_description = row.raw_description.strip()

        existing_rule_id = self._find_matching_narrow_rule(
            repository,
            canonical_merchant=canonical_merchant,
            raw_description=raw_description,
            payment_type=payment_type,
            category=category_value,
            subcategory=subcategory_value,
        )
        if existing_rule_id is not None:
            return existing_rule_id

        rule = CategoryRule(
            rule_id=None,
            priority=25,
            category=category_value,
            subcategory=subcategory_value,
            match_type="exact",
            pattern=canonical_merchant,
            payment_type=payment_type or None,
            confidence=Decimal("0.96"),
            source="operations_ui",
            name=f"Operations narrow rule for {canonical_merchant}",
            conditions=(
                RuleCondition(field_name="canonical_merchant", operator="equals", value=canonical_merchant),
                RuleCondition(field_name="raw_description", operator="equals", value=raw_description),
                *(
                    (RuleCondition(field_name="payment_type", operator="equals", value=payment_type),)
                    if payment_type
                    else ()
                ),
            ),
        )
        return repository.create_rule(rule)

    def list_rules(self, source_system: str):
        database_path = self._categorization_database(source_system)
        if not database_path.exists():
            return ()
        return CategorizationRepository(database_path).fetch_rules()

    def list_mappings(self, source_system: str):
        database_path = self._categorization_database(source_system)
        if not database_path.exists():
            return ()
        repository = CategorizationRepository(database_path)
        alias_sources = self._mapping_alias_sources_from_transactions(source_system)
        raw_descriptions = self._transaction_raw_description_lookup(source_system)
        rows: list[MerchantMappingGridRow] = []
        for mapping in repository.fetch_merchant_mappings():
            saved_alias = repository.fetch_latest_alias_for_canonical_merchant(mapping.canonical_merchant)
            alias_source = (
                alias_sources.get(mapping.canonical_merchant)
                or (raw_descriptions.get(saved_alias.lower()) if saved_alias else "")
                or saved_alias
                or ""
            )
            rows.append(
                MerchantMappingGridRow(
                    canonical_merchant=mapping.canonical_merchant,
                    alias_source=alias_source,
                    default_category=mapping.default_category,
                    default_subcategory=mapping.default_subcategory,
                    mapping_source=mapping.mapping_source,
                    enabled=mapping.enabled,
                    last_used=mapping.last_used,
                    last_updated=mapping.last_updated,
                )
            )
        return tuple(rows)

    def set_rule_enabled(self, source_system: str, rule_id: int, enabled: bool) -> None:
        repository = self._categorization_repository(source_system)
        repository.set_rule_enabled(rule_id, enabled)

    def delete_rule(self, source_system: str, rule_id: int) -> None:
        repository = self._categorization_repository(source_system)
        repository.delete_rule(rule_id)

    def clone_rule(self, source_system: str, rule_id: int) -> int:
        repository = self._categorization_repository(source_system)
        rule = next((item for item in repository.fetch_rules() if item.rule_id == rule_id), None)
        if rule is None:
            raise ValueError(f"Unknown rule: {rule_id}")
        clone = CategoryRule(
            rule_id=None,
            priority=rule.priority,
            category=rule.category,
            subcategory=rule.subcategory,
            match_type=rule.match_type,
            pattern=rule.pattern,
            payment_type=rule.payment_type,
            amount_min=rule.amount_min,
            amount_max=rule.amount_max,
            recurring_only=rule.recurring_only,
            confidence=rule.confidence,
            is_active=False,
            source=f"{(rule.source or 'local').strip() or 'local'}_clone",
            conditions=rule.conditions,
            name=self._cloned_rule_name(rule),
        )
        return repository.create_rule(clone)

    def set_mapping_enabled(self, source_system: str, canonical_merchant: str, enabled: bool) -> None:
        repository = self._categorization_repository(source_system)
        repository.set_merchant_mapping_enabled(canonical_merchant, enabled)

    def delete_mapping(self, source_system: str, canonical_merchant: str) -> None:
        repository = self._categorization_repository(source_system)
        repository.delete_merchant_mapping(canonical_merchant)

    def list_grouping_rules(self) -> tuple[GroupingRuleRecord, ...]:
        return self.audit_service.list_grouping_rules()

    def preview_grouping_rule(
        self,
        *,
        source_scope: str,
        template_key: str,
        canonical_merchant: str,
        description_contains: str = "",
        amount_operator: str = "",
        amount_value: str = "",
    ) -> GroupingRulePreview:
        normalized_scope = self._normalize_grouping_scope(source_scope)
        normalized_template = self._normalize_grouping_template(template_key)
        merchant = self._require_grouping_merchant(canonical_merchant)
        description = self._normalize_grouping_description(normalized_template, description_contains)
        operator, parsed_amount = self._normalize_grouping_amount(normalized_template, amount_operator, amount_value)

        matched_rows = tuple(
            row
            for row in self.load_transactions()
            if self._grouping_row_matches(
                row,
                source_scope=normalized_scope,
                canonical_merchant=merchant,
                description_contains=description,
                amount_operator=operator,
                amount_value=parsed_amount,
            )
        )
        matched_rows = tuple(
            GroupingRulePreviewMatch(
                source_system=row.source_system,
                booking_date=row.booking_date or row.value_date,
                merchant=self._grouping_row_merchant(row),
                raw_description=row.raw_description,
                amount=row.amount,
                batch_reference=row.batch_reference,
                category=getattr(row, "category", ""),
                subcategory=getattr(row, "subcategory", ""),
            )
            for row in matched_rows
        )
        return GroupingRulePreview(
            source_scope=normalized_scope,
            total_matches=len(matched_rows),
            bank_matches=sum(1 for row in matched_rows if row.source_system == "bank"),
            card_matches=sum(1 for row in matched_rows if row.source_system == "card"),
            matched_rows=matched_rows,
        )

    def save_grouping_rule(
        self,
        *,
        source_scope: str,
        group_label: str,
        category: str,
        subcategory: str,
        template_key: str,
        canonical_merchant: str,
        description_contains: str = "",
        amount_operator: str = "",
        amount_value: str = "",
    ) -> int:
        normalized_scope = self._normalize_grouping_scope(source_scope)
        label = str(group_label or "").strip()
        if not label:
            raise ValueError("Group label is required.")
        category_value = str(category or "").strip()
        if not category_value:
            raise ValueError("Category is required.")
        subcategory_value = str(subcategory or "").strip()
        if not subcategory_value:
            raise ValueError("Subcategory is required.")
        normalized_template = self._normalize_grouping_template(template_key)
        merchant = self._require_grouping_merchant(canonical_merchant)
        description = self._normalize_grouping_description(normalized_template, description_contains)
        operator, parsed_amount = self._normalize_grouping_amount(normalized_template, amount_operator, amount_value)
        return self.audit_service.create_grouping_rule(
            source_scope=normalized_scope,
            template_key=normalized_template,
            group_label=label,
            category=category_value,
            subcategory=subcategory_value,
            canonical_merchant=merchant,
            description_contains=description,
            amount_operator=operator,
            amount_value=parsed_amount,
        )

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

    def load_bank_reconciliation_snapshot(self, batch_date: str | None = None) -> BankReconciliationSnapshot | None:
        selected = batch_date or self._latest_bank_batch_date()
        if not selected:
            return None
        output_root = self.bank_root / "output" / selected
        report = self._read_json_output(output_root / "reconciliation_report.json")
        comparison = self._read_json_output(output_root / "document_comparison.json")
        summary_text = self.read_bank_output("audit_summary.txt", batch_date=selected)
        return BankReconciliationSnapshot(
            batch_date=selected,
            summary_text=summary_text,
            summary_metrics=dict(report.get("summary", {})) if isinstance(report, dict) else {},
            comparison=comparison,
            transactions=self._load_bank_reconciliation_transactions(report),
            anomalies=self._load_bank_reconciliation_anomalies(output_root / "anomalies.csv"),
        )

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
    def _cloned_rule_name(rule: CategoryRule) -> str:
        base_name = (rule.name or "").strip()
        if base_name:
            return f"{base_name} (copy)"
        base_pattern = (rule.pattern or "").strip()
        if base_pattern:
            return f"Rule for {base_pattern} (copy)"
        return "Copied rule"

    @staticmethod
    def _find_matching_narrow_rule(
        repository: CategorizationRepository,
        *,
        canonical_merchant: str,
        raw_description: str,
        payment_type: str,
        category: str,
        subcategory: str,
    ) -> int | None:
        target_conditions = {
            ("canonical_merchant", "equals", canonical_merchant.strip().lower()),
            ("raw_description", "equals", raw_description.strip().lower()),
        }
        if payment_type.strip():
            target_conditions.add(("payment_type", "equals", payment_type.strip().lower()))

        for rule in repository.fetch_rules():
            if not rule.is_active:
                continue
            if rule.category != category or rule.subcategory != subcategory:
                continue
            rule_conditions = {
                (
                    str(condition.field_name or "").strip().lower(),
                    str(condition.operator or "").strip().lower(),
                    str(condition.value or "").strip().lower(),
                )
                for condition in rule.conditions
                if condition.operator == "equals"
            }
            if target_conditions.issubset(rule_conditions):
                return rule.rule_id
        return None

    def _mapping_alias_sources_from_transactions(self, source_system: str) -> dict[str, str]:
        alias_sources: dict[str, str] = {}
        for row in self.load_transactions():
            if row.source_system != source_system:
                continue
            canonical_merchant = str(row.canonical_merchant or "").strip()
            raw_description = str(row.raw_description or "").strip()
            if not canonical_merchant or not raw_description:
                continue
            alias_sources.setdefault(canonical_merchant, raw_description)
        return alias_sources

    def _transaction_raw_description_lookup(self, source_system: str) -> dict[str, str]:
        descriptions: dict[str, str] = {}
        for row in self.load_transactions():
            if row.source_system != source_system:
                continue
            raw_description = str(row.raw_description or "").strip()
            if not raw_description:
                continue
            descriptions.setdefault(raw_description.lower(), raw_description)
        return descriptions

    @staticmethod
    def _normalize_grouping_scope(source_scope: str) -> str:
        normalized = str(source_scope or "").strip().lower()
        if normalized not in {"bank", "card", "both"}:
            raise ValueError("Grouping scope must be bank, card, or both.")
        return normalized

    @staticmethod
    def _normalize_grouping_template(template_key: str) -> str:
        normalized = str(template_key or "").strip().lower().replace(" ", "_")
        if normalized not in {"merchant", "merchant_amount", "merchant_description", "merchant_description_amount"}:
            raise ValueError("Unsupported grouping template.")
        return normalized

    @staticmethod
    def _require_grouping_merchant(canonical_merchant: str) -> str:
        merchant = str(canonical_merchant or "").strip()
        if not merchant:
            raise ValueError("Merchant is required.")
        return merchant

    @staticmethod
    def _normalize_grouping_description(template_key: str, description_contains: str) -> str:
        description = str(description_contains or "").strip()
        if template_key in {"merchant_description", "merchant_description_amount"} and not description:
            raise ValueError("Raw description contains is required for the selected grouping template.")
        return description

    @staticmethod
    def _normalize_grouping_amount(
        template_key: str,
        amount_operator: str,
        amount_value: str,
    ) -> tuple[str, Decimal | None]:
        if template_key not in {"merchant_amount", "merchant_description_amount"}:
            return "", None
        operator = str(amount_operator or "").strip()
        if operator not in {"=", ">=", "<="}:
            raise ValueError("Amount operator must be one of =, >=, <=.")
        raw_value = str(amount_value or "").strip()
        if not raw_value:
            raise ValueError("Amount value is required for the selected grouping template.")
        try:
            parsed = abs(Decimal(raw_value))
        except Exception as exc:
            raise ValueError("Amount value must be a decimal number.") from exc
        return operator, parsed

    @staticmethod
    def _grouping_row_merchant(row) -> str:
        return (str(row.canonical_merchant or "").strip() or str(row.raw_description or "").strip())

    def _grouping_row_matches(
        self,
        row,
        *,
        source_scope: str,
        canonical_merchant: str,
        description_contains: str,
        amount_operator: str,
        amount_value: Decimal | None,
    ) -> bool:
        if source_scope != "both" and row.source_system != source_scope:
            return False
        if self._normalize_text(self._grouping_row_merchant(row)) != self._normalize_text(canonical_merchant):
            return False
        if description_contains and self._normalize_text(description_contains) not in self._normalize_text(row.raw_description):
            return False
        if amount_operator and amount_value is not None:
            absolute_amount = abs(Decimal(str(row.amount)))
            if amount_operator == "=" and absolute_amount != amount_value:
                return False
            if amount_operator == ">=" and absolute_amount < amount_value:
                return False
            if amount_operator == "<=" and absolute_amount > amount_value:
                return False
        return True

    @staticmethod
    def _normalize_text(value: str) -> str:
        return " ".join(str(value or "").strip().lower().split())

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

    @staticmethod
    def _read_json_output(path: Path) -> dict[str, object]:
        if not path.exists():
            return {}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
        return payload if isinstance(payload, dict) else {}

    @staticmethod
    def _load_bank_reconciliation_transactions(report: dict[str, object]) -> tuple[BankReconciliationTransactionRow, ...]:
        rows = report.get("rows", [])
        if not isinstance(rows, list):
            return ()
        payload: list[BankReconciliationTransactionRow] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            payload.append(
                BankReconciliationTransactionRow(
                    source_row_number=str(row.get("source_row_number", "")),
                    booking_date=str(row.get("booking_date", "")),
                    value_date=str(row.get("value_date", "")),
                    raw_description=str(row.get("raw_description", "")),
                    counterparty_guess=str(row.get("counterparty_guess", "")),
                    debit=str(row.get("debit", "")),
                    credit=str(row.get("credit", "")),
                    signed_amount=str(row.get("signed_amount", "")),
                    running_balance=str(row.get("running_balance", "")),
                    row_type=str(row.get("row_type", "")),
                    reconciliation_status=str(row.get("reconciliation_status", "")),
                    reconciliation_difference=str(row.get("reconciliation_difference", "")),
                )
            )
        return tuple(payload)

    @staticmethod
    def _load_bank_reconciliation_anomalies(path: Path) -> tuple[BankReconciliationAnomalyRow, ...]:
        if not path.exists():
            return ()
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            return tuple(
                BankReconciliationAnomalyRow(
                    category=str(row.get("category", "")),
                    severity=str(row.get("severity", "")),
                    source_row_number=str(row.get("source_row_number", "")),
                    transaction_number=str(row.get("transaction_number", "")),
                    message=str(row.get("message", "")),
                )
                for row in reader
            )
