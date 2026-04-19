from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.categorization.web_review import (
    apply_bank_web_review_decisions,
    apply_card_web_review_decisions,
)
from finance_mvp.domain.models import CategoryDefinition
from finance_mvp.historical.repository import HistoricalLedgerRepository
from finance_mvp.historical.service import list_import_history, list_monthly_financial_view
from finance_mvp.recurrence.service import build_recurrence_analysis


ZERO = Decimal("0.00")


@dataclass(frozen=True)
class TransactionAuditRow:
    record_key: str
    source_system: str
    transaction_id: int
    account_scope: str
    issuer_name: str
    cardholder_name: str
    batch_reference: str
    source_csv_path: str
    source_pdf_path: str
    booking_date: str
    value_date: str
    amount: Decimal
    running_balance: Decimal | None
    row_type: str
    raw_description: str
    canonical_merchant: str
    payment_type: str
    category: str
    subcategory: str
    category_source: str
    knowledge_source: str
    confidence: Decimal
    source_detail: str
    rule_name: str
    needs_review: bool
    user_override: bool
    validation_status: str
    validation_note: str
    group_label: str
    group_override: str
    review_state: str
    semantic_source: str
    suspicious: bool
    duplicate_flag: bool
    seen_in_batches_count: int
    duplicate_import_flag: bool


@dataclass(frozen=True)
class SuggestionAuditRow:
    source_system: str
    suggestion_id: int
    batch_reference: str
    raw_description: str
    payment_type: str
    current_category: str
    current_subcategory: str
    current_category_source: str
    current_confidence: Decimal
    suggested_merchant: str
    suggested_category: str
    suggested_subcategory: str
    confidence_score: Decimal
    source_provider: str
    review_status: str
    review_note: str
    evidence_summary: str


@dataclass(frozen=True)
class DuplicateAuditRow:
    source_system: str
    severity: str
    record_key: str
    issue_type: str
    batch_reference: str
    description: str
    detail: str
    canonical_record_key: str


@dataclass(frozen=True)
class GroupingRuleRecord:
    grouping_rule_id: int
    source_scope: str
    template_key: str
    group_label: str
    category: str
    subcategory: str
    canonical_merchant: str
    description_contains: str
    amount_operator: str
    amount_value: Decimal | None
    created_at: str | None = None
    updated_at: str | None = None


class AuditStateRepository:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        connection = self._connect()
        try:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS transaction_review_state (
                    record_key TEXT PRIMARY KEY,
                    source_system TEXT NOT NULL,
                    validation_status TEXT NOT NULL DEFAULT '',
                    note TEXT NOT NULL DEFAULT '',
                    group_override TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS grouping_rules (
                    grouping_rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_scope TEXT NOT NULL,
                    template_key TEXT NOT NULL,
                    group_label TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT '',
                    subcategory TEXT NOT NULL DEFAULT '',
                    canonical_merchant TEXT NOT NULL,
                    description_contains TEXT NOT NULL DEFAULT '',
                    amount_operator TEXT NOT NULL DEFAULT '',
                    amount_value TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            grouping_rule_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(grouping_rules)").fetchall()
            }
            if "category" not in grouping_rule_columns:
                connection.execute(
                    "ALTER TABLE grouping_rules ADD COLUMN category TEXT NOT NULL DEFAULT ''"
                )
            if "subcategory" not in grouping_rule_columns:
                connection.execute(
                    "ALTER TABLE grouping_rules ADD COLUMN subcategory TEXT NOT NULL DEFAULT ''"
                )
            connection.commit()
        finally:
            connection.close()

    def list_states(self) -> dict[str, sqlite3.Row]:
        connection = self._connect()
        try:
            rows = connection.execute("SELECT * FROM transaction_review_state").fetchall()
            return {str(row["record_key"]): row for row in rows}
        finally:
            connection.close()

    def upsert_review_state(
        self,
        *,
        record_key: str,
        source_system: str,
        validation_status: str | None = None,
        note: str | None = None,
        group_override: str | None = None,
    ) -> None:
        existing = self.list_states().get(record_key)
        status_value = str(validation_status) if validation_status is not None else ("" if existing is None else str(existing["validation_status"] or ""))
        note_value = str(note) if note is not None else ("" if existing is None else str(existing["note"] or ""))
        group_value = str(group_override) if group_override is not None else ("" if existing is None else str(existing["group_override"] or ""))
        connection = self._connect()
        try:
            connection.execute(
                """
                INSERT INTO transaction_review_state (
                    record_key,
                    source_system,
                    validation_status,
                    note,
                    group_override
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(record_key) DO UPDATE SET
                    source_system = excluded.source_system,
                    validation_status = excluded.validation_status,
                    note = excluded.note,
                    group_override = excluded.group_override,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (record_key, source_system, status_value, note_value, group_value),
            )
            connection.commit()
        finally:
            connection.close()

    def list_grouping_rules(self) -> tuple[GroupingRuleRecord, ...]:
        connection = self._connect()
        try:
            rows = connection.execute(
                """
                SELECT
                    grouping_rule_id,
                    source_scope,
                    template_key,
                    group_label,
                    category,
                    subcategory,
                    canonical_merchant,
                    description_contains,
                    amount_operator,
                    amount_value,
                    created_at,
                    updated_at
                FROM grouping_rules
                ORDER BY grouping_rule_id ASC
                """
            ).fetchall()
        finally:
            connection.close()
        return tuple(
            GroupingRuleRecord(
                grouping_rule_id=int(row["grouping_rule_id"]),
                source_scope=str(row["source_scope"] or ""),
                template_key=str(row["template_key"] or ""),
                group_label=str(row["group_label"] or ""),
                category=str(row["category"] or ""),
                subcategory=str(row["subcategory"] or ""),
                canonical_merchant=str(row["canonical_merchant"] or ""),
                description_contains=str(row["description_contains"] or ""),
                amount_operator=str(row["amount_operator"] or ""),
                amount_value=None if row["amount_value"] in (None, "") else Decimal(str(row["amount_value"])),
                created_at=str(row["created_at"] or ""),
                updated_at=str(row["updated_at"] or ""),
            )
            for row in rows
        )

    def create_grouping_rule(
        self,
        *,
        source_scope: str,
        template_key: str,
        group_label: str,
        category: str,
        subcategory: str,
        canonical_merchant: str,
        description_contains: str = "",
        amount_operator: str = "",
        amount_value: Decimal | None = None,
    ) -> int:
        connection = self._connect()
        try:
            cursor = connection.execute(
                """
                INSERT INTO grouping_rules (
                    source_scope,
                    template_key,
                    group_label,
                    category,
                    subcategory,
                    canonical_merchant,
                    description_contains,
                    amount_operator,
                    amount_value
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_scope,
                    template_key,
                    group_label,
                    category,
                    subcategory,
                    canonical_merchant,
                    description_contains,
                    amount_operator,
                    None if amount_value is None else str(amount_value),
                ),
            )
            connection.commit()
            return int(cursor.lastrowid)
        finally:
            connection.close()


class AuditDataService:
    def __init__(self, project_root: Path, *, bank_root: Path | None = None, cards_root: Path | None = None) -> None:
        self.project_root = Path(project_root)
        self.bank_root = Path(bank_root or (self.project_root / "bank"))
        self.cards_root = Path(cards_root or (self.project_root / "cards"))
        self.audit_state = AuditStateRepository(self.project_root / "audit.sqlite3")

    def category_choices(self) -> tuple[str, ...]:
        labels = []
        for item in self.category_definitions():
            labels.append(item.category if not item.subcategory else f"{item.category} / {item.subcategory}")
        return tuple(sorted(set(labels)))

    def category_definitions(self) -> tuple[CategoryDefinition, ...]:
        definitions: dict[tuple[str, str], CategoryDefinition] = {}
        for database_path in (
            self.bank_root / "categorization.sqlite3",
            self.cards_root / "card_categorization.sqlite3",
        ):
            if not database_path.exists():
                continue
            repository = CategorizationRepository(database_path)
            for item in repository.fetch_categories():
                definitions[(item.category, item.subcategory)] = item
        return tuple(sorted(definitions.values(), key=lambda item: (item.category, item.subcategory)))

    def list_grouping_rules(self) -> tuple[GroupingRuleRecord, ...]:
        return self.audit_state.list_grouping_rules()

    def create_grouping_rule(
        self,
        *,
        source_scope: str,
        template_key: str,
        group_label: str,
        category: str,
        subcategory: str,
        canonical_merchant: str,
        description_contains: str = "",
        amount_operator: str = "",
        amount_value: Decimal | None = None,
    ) -> int:
        self._persist_category_definition(
            source_scope=source_scope,
            category=category,
            subcategory=subcategory,
        )
        return self.audit_state.create_grouping_rule(
            source_scope=source_scope,
            template_key=template_key,
            group_label=group_label,
            category=category,
            subcategory=subcategory,
            canonical_merchant=canonical_merchant,
            description_contains=description_contains,
            amount_operator=amount_operator,
            amount_value=amount_value,
        )

    def load_summary_metrics(self) -> dict[str, object]:
        transactions = self.load_transaction_rows()
        suggestions = self.load_suggestion_rows()
        duplicates = self.load_duplicate_rows()
        monthly_rows = list_monthly_financial_view(self.bank_root) if (self.bank_root / "categorization.sqlite3").exists() else ()
        return {
            "transaction_count": len(transactions),
            "bank_transaction_count": sum(1 for row in transactions if row.source_system == "bank"),
            "card_transaction_count": sum(1 for row in transactions if row.source_system == "card"),
            "needs_review_count": sum(1 for row in transactions if row.needs_review),
            "pending_validation_count": sum(1 for row in transactions if row.validation_status != "validated"),
            "pending_suggestion_count": sum(1 for row in suggestions if row.review_status == "pending"),
            "duplicate_count": len(duplicates),
            "monthly_row_count": len(monthly_rows),
        }

    def load_transaction_rows(self) -> tuple[TransactionAuditRow, ...]:
        audit_states = self.audit_state.list_states()
        grouping_matches = self._build_grouping_matches()
        rows = list(self._load_bank_transaction_rows(audit_states, grouping_matches))
        rows.extend(self._load_card_transaction_rows(audit_states, grouping_matches))
        rows.sort(key=lambda item: (item.booking_date or item.value_date, item.record_key), reverse=True)
        return tuple(rows)

    def load_suggestion_rows(self) -> tuple[SuggestionAuditRow, ...]:
        rows: list[SuggestionAuditRow] = []
        for source_system, database_path in (
            ("bank", self.bank_root / "categorization.sqlite3"),
            ("card", self.cards_root / "card_categorization.sqlite3"),
        ):
            if not database_path.exists():
                continue
            repository = CategorizationRepository(database_path)
            for item in repository.list_web_suggestions():
                rows.append(
                    SuggestionAuditRow(
                        source_system=source_system,
                        suggestion_id=int(item.suggestion_id or 0),
                        batch_reference=item.batch_reference,
                        raw_description=item.raw_description,
                        payment_type=item.payment_type,
                        current_category=item.current_category,
                        current_subcategory=item.current_subcategory,
                        current_category_source=item.current_category_source,
                        current_confidence=item.current_confidence,
                        suggested_merchant=item.suggested_merchant,
                        suggested_category=item.suggested_category,
                        suggested_subcategory=item.suggested_subcategory,
                        confidence_score=item.confidence_score,
                        source_provider=item.source_provider,
                        review_status=item.review_status,
                        review_note=item.review_note,
                        evidence_summary=item.evidence_summary,
                    )
                )
        rows.sort(key=lambda item: (item.review_status != "pending", item.batch_reference, item.suggestion_id))
        return tuple(rows)

    def load_duplicate_rows(self) -> tuple[DuplicateAuditRow, ...]:
        rows: list[DuplicateAuditRow] = []
        if (self.bank_root / "categorization.sqlite3").exists():
            repository = HistoricalLedgerRepository(self.bank_root / "categorization.sqlite3")
            connection = sqlite3.connect(self.bank_root / "categorization.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                for history in list_import_history(self.bank_root):
                    if history["duplicate_transaction_count"] > 0 or history["overlap_warning"]:
                        rows.append(
                            DuplicateAuditRow(
                                source_system="bank",
                                severity="high" if history["duplicate_transaction_count"] else "warning",
                                record_key=f"bank-batch:{history['batch_id']}",
                                issue_type="batch_overlap",
                                batch_reference=str(history["batch_date"]),
                                description=f"Bank batch {history['batch_date']}",
                                detail=f"duplicates={history['duplicate_transaction_count']} | overlap_status={history['overlap_status']}",
                                canonical_record_key=self._find_bank_duplicate_canonical_record_key(
                                    connection,
                                    int(history["batch_id"]),
                                ),
                            ),
                        )
                for repair in repository.list_transaction_repairs():
                    rows.append(
                        DuplicateAuditRow(
                            source_system="bank",
                            severity="high",
                            record_key=f"bank-repair:{int(repair['repair_id'])}",
                            issue_type="repair",
                            batch_reference=str(repair["repaired_batch_id"] or ""),
                            description=f"Duplicate repair {int(repair['repair_id'])}",
                            detail=f"canonical={repair['canonical_historical_transaction_id']} | duplicate={repair['duplicate_historical_transaction_id']} | reason={repair['reason']}",
                            canonical_record_key=f"bank:{int(repair['canonical_historical_transaction_id'])}",
                        )
                    )
            finally:
                connection.close()
        if (self.cards_root / "cards.sqlite3").exists():
            connection = sqlite3.connect(self.cards_root / "cards.sqlite3")
            connection.row_factory = sqlite3.Row
            try:
                imports = connection.execute(
                    """
                    SELECT *
                    FROM card_import_runs
                    WHERE duplicate_transaction_count > 0 OR duplicate_status <> 'ingested'
                    ORDER BY imported_at DESC, card_import_run_id DESC
                    """
                ).fetchall()
                for item in imports:
                    rows.append(
                        DuplicateAuditRow(
                            source_system="card",
                            severity="high" if int(item["duplicate_transaction_count"] or 0) else "warning",
                            record_key=f"card-run:{int(item['card_import_run_id'])}",
                            issue_type="import_run",
                            batch_reference=str(item["statement_key"] or ""),
                            description=f"Card import {item['statement_key']}",
                            detail=f"duplicate_status={item['duplicate_status']} | duplicates={int(item['duplicate_transaction_count'] or 0)}",
                            canonical_record_key=self._find_card_duplicate_canonical_record_key(
                                connection,
                                int(item["card_import_run_id"]),
                            ),
                        ),
                    )
            finally:
                connection.close()
        rows.sort(key=lambda item: (item.source_system, item.batch_reference, item.record_key))
        return tuple(rows)

    @staticmethod
    def _find_bank_duplicate_canonical_record_key(connection: sqlite3.Connection, batch_id: int) -> str:
        row = connection.execute(
            """
            SELECT l.historical_transaction_id
            FROM batch_transaction_links l
            JOIN historical_transactions h ON h.historical_transaction_id = l.historical_transaction_id
            WHERE l.import_batch_id = ?
              AND l.link_status = 'duplicate'
              AND l.historical_transaction_id IS NOT NULL
              AND h.record_status = 'active'
            ORDER BY l.source_row_number, l.historical_transaction_id
            LIMIT 1
            """,
            (batch_id,),
        ).fetchone()
        if row is None:
            return ""
        return f"bank:{int(row['historical_transaction_id'])}"

    @staticmethod
    def _find_card_duplicate_canonical_record_key(connection: sqlite3.Connection, import_run_id: int) -> str:
        row = connection.execute(
            """
            SELECT l.card_transaction_id
            FROM card_transaction_links l
            WHERE l.card_import_run_id = ?
              AND l.link_status = 'duplicate'
              AND l.card_transaction_id IS NOT NULL
            ORDER BY l.source_row_number, l.card_transaction_id
            LIMIT 1
            """,
            (import_run_id,),
        ).fetchone()
        if row is None:
            return ""
        return f"card:{int(row['card_transaction_id'])}"

    def load_group_rows(self) -> tuple[dict[str, object], ...]:
        database_path = self.bank_root / "categorization.sqlite3"
        if not database_path.exists():
            return ()
        repository = HistoricalLedgerRepository(database_path)
        account_ids = sorted({int(row["account_id"]) for row in repository.list_import_history()})
        payload = []
        for account_id in account_ids:
            analysis = build_recurrence_analysis(self.bank_root, account_id=account_id)
            for candidate in analysis.candidates:
                payload.append(
                    {
                        "recurrence_group_id": candidate.recurrence_group_id,
                        "account_id": account_id,
                        "merchant": self._recurrence_candidate_merchant(candidate.recurrence_key),
                        "description": candidate.representative_description,
                        "category": candidate.category,
                        "subcategory": candidate.subcategory,
                        "financial_role": candidate.financial_role,
                        "direction": candidate.direction,
                        "occurrence_count": candidate.occurrence_count,
                        "average_amount": f"{candidate.average_amount:.2f}",
                        "frequency": candidate.suggested_frequency,
                        "confidence_score": f"{candidate.confidence_score:.2f}",
                        "bank_occurrence_count": candidate.bank_occurrence_count,
                        "card_occurrence_count": candidate.card_occurrence_count,
                        "notes": " | ".join(candidate.confidence_reasons),
                    }
                )
        payload.sort(key=lambda item: (item["confidence_score"], item["occurrence_count"]), reverse=True)
        return tuple(payload)

    @staticmethod
    def _recurrence_candidate_merchant(recurrence_key: str) -> str:
        parts = str(recurrence_key or "").split("|")
        return parts[4] if len(parts) >= 5 else ""

    def save_transaction_category(self, record_keys: tuple[str, ...], *, category: str, subcategory: str) -> int:
        updated = 0
        for record_key in record_keys:
            source_system, identifier = self._split_record_key(record_key)
            row_updated = False
            if source_system == "bank" and self._save_bank_transaction_category(int(identifier), category, subcategory):
                self._persist_category_definition(
                    source_scope="bank",
                    category=category,
                    subcategory=subcategory,
                )
                row_updated = True
            if source_system == "card" and self._save_card_transaction_category(int(identifier), category, subcategory):
                self._persist_category_definition(
                    source_scope="card",
                    category=category,
                    subcategory=subcategory,
                )
                row_updated = True
            if row_updated:
                self.audit_state.upsert_review_state(
                    record_key=record_key,
                    source_system=source_system,
                    validation_status="validated",
                )
                updated += 1
        return updated

    def save_validation_state(self, record_keys: tuple[str, ...], *, validation_status: str, note: str = "") -> int:
        updated = 0
        for record_key in record_keys:
            source_system, _ = self._split_record_key(record_key)
            self.audit_state.upsert_review_state(
                record_key=record_key,
                source_system=source_system,
                validation_status=validation_status,
                note=note,
            )
            updated += 1
        return updated

    def save_group_override(self, record_keys: tuple[str, ...], *, group_label: str) -> int:
        updated = 0
        for record_key in record_keys:
            source_system, _ = self._split_record_key(record_key)
            self.audit_state.upsert_review_state(
                record_key=record_key,
                source_system=source_system,
                group_override=group_label.strip(),
            )
            updated += 1
        return updated

    def apply_suggestion_decision(
        self,
        suggestion_rows: tuple[SuggestionAuditRow, ...],
        *,
        decision: str,
        note: str = "",
    ) -> dict[str, object]:
        bank_decisions = tuple((row.suggestion_id, decision, note) for row in suggestion_rows if row.source_system == "bank")
        card_decisions = tuple((row.suggestion_id, decision, note) for row in suggestion_rows if row.source_system == "card")
        return {
            "bank": None if not bank_decisions else apply_bank_web_review_decisions(self.bank_root, bank_decisions),
            "card": None if not card_decisions else apply_card_web_review_decisions(self.cards_root, card_decisions),
        }

    def _load_bank_transaction_rows(
        self,
        audit_states: dict[str, sqlite3.Row],
        grouping_matches: dict[str, GroupingRuleRecord],
    ) -> tuple[TransactionAuditRow, ...]:
        database_path = self.bank_root / "categorization.sqlite3"
        if not database_path.exists():
            return ()
        connection = sqlite3.connect(database_path)
        connection.row_factory = sqlite3.Row
        try:
            rows = connection.execute(
                """
                SELECT
                    h.historical_transaction_id,
                    h.account_id,
                    h.raw_description,
                    h.signed_amount,
                    h.row_type,
                    h.category,
                    h.subcategory,
                    h.category_source,
                    h.category_confidence,
                    h.canonical_merchant,
                    h.payment_type,
                    h.reconciliation_status,
                    h.record_status,
                    h.booking_date,
                    h.value_date,
                    h.running_balance,
                    ca.source_detail,
                    ca.rule_name,
                    ca.needs_review,
                    ca.user_override,
                    ca.excluded_from_categorization,
                    m.mapping_source,
                    r.source AS rule_source,
                    b.batch_date,
                    b.csv_path,
                    b.pdf_path,
                    rs.status AS review_state,
                    s.semantic_source,
                    (
                        SELECT COUNT(DISTINCT l.import_batch_id)
                        FROM batch_transaction_links l
                        WHERE l.historical_transaction_id = h.historical_transaction_id
                    ) AS seen_in_batches_count,
                    EXISTS(
                        SELECT 1
                        FROM batch_transaction_links l
                        WHERE l.historical_transaction_id = h.historical_transaction_id
                          AND l.link_status = 'duplicate'
                    ) AS duplicate_import_flag
                FROM historical_transactions h
                JOIN import_batches b ON b.import_batch_id = h.first_seen_batch_id
                LEFT JOIN category_assignments ca ON ca.transaction_key = h.categorization_transaction_key
                LEFT JOIN merchant_category_mappings m ON m.canonical_merchant = COALESCE(ca.canonical_merchant, h.canonical_merchant)
                LEFT JOIN category_rules r ON r.rule_id = ca.rule_id
                LEFT JOIN semantic_review_state rs ON rs.transaction_id = h.historical_transaction_id
                LEFT JOIN transaction_financial_semantics s ON s.historical_transaction_id = h.historical_transaction_id
                WHERE h.record_status = 'active'
                ORDER BY COALESCE(h.booking_date, h.value_date) DESC, h.historical_transaction_id DESC
                """
            ).fetchall()
        finally:
            connection.close()

        payload = []
        for row in rows:
            record_key = f"bank:{int(row['historical_transaction_id'])}"
            audit_state = audit_states.get(record_key)
            category_source = str(row["category_source"] or "")
            knowledge_source = str(row["mapping_source"] or "") if category_source == "merchant_mapping" else str(row["rule_source"] or "")
            payload.append(
                self._build_transaction_row(
                    record_key=record_key,
                    source_system="bank",
                    transaction_id=int(row["historical_transaction_id"]),
                    account_scope=f"bank-account-{int(row['account_id'])}",
                    issuer_name="bank",
                    cardholder_name="",
                    batch_reference=str(row["batch_date"] or ""),
                    source_csv_path=str(row["csv_path"] or ""),
                    source_pdf_path=str(row["pdf_path"] or ""),
                    booking_date=str(row["booking_date"] or ""),
                    value_date=str(row["value_date"] or ""),
                    amount=Decimal(str(row["signed_amount"] or "0.00")),
                    running_balance=None if row["running_balance"] in (None, "") else Decimal(str(row["running_balance"])),
                    row_type=str(row["row_type"] or ""),
                    raw_description=str(row["raw_description"] or ""),
                    canonical_merchant=str(row["canonical_merchant"] or ""),
                    payment_type=str(row["payment_type"] or ""),
                    category=str(row["category"] or ""),
                    subcategory=str(row["subcategory"] or ""),
                    category_source=category_source,
                    knowledge_source=knowledge_source,
                    confidence=Decimal(str(row["category_confidence"] or "0.00")),
                    source_detail=str(row["source_detail"] or ""),
                    rule_name=str(row["rule_name"] or ""),
                    needs_review=bool(row["needs_review"]),
                    user_override=bool(row["user_override"]),
                    review_state=str(row["review_state"] or ""),
                    semantic_source=str(row["semantic_source"] or ""),
                    duplicate_flag=str(row["record_status"] or "") != "active",
                    seen_in_batches_count=int(row["seen_in_batches_count"] or 0),
                    duplicate_import_flag=bool(row["duplicate_import_flag"]),
                    audit_state=audit_state,
                    grouping_rule=grouping_matches.get(record_key),
                )
            )
        return tuple(payload)

    def _load_card_transaction_rows(
        self,
        audit_states: dict[str, sqlite3.Row],
        grouping_matches: dict[str, GroupingRuleRecord],
    ) -> tuple[TransactionAuditRow, ...]:
        ledger_path = self.cards_root / "cards.sqlite3"
        categorization_path = self.cards_root / "card_categorization.sqlite3"
        if not ledger_path.exists() or not categorization_path.exists():
            return ()
        connection = sqlite3.connect(ledger_path)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("ATTACH DATABASE ? AS card_cat", (categorization_path.as_posix(),))
            rows = connection.execute(
                """
                SELECT
                    ct.card_transaction_id,
                    ct.raw_description,
                    ct.signed_amount,
                    ct.row_type,
                    ct.booking_date,
                    ct.purchase_date,
                    ct.cardholder_name,
                    ct.issuer_name,
                    ct.source_csv_path,
                    cs.source_pdf_path,
                    cs.statement_key,
                    cs.card_account_id,
                    ca.category,
                    ca.subcategory,
                    ca.category_source,
                    ca.category_confidence,
                    ca.canonical_merchant,
                    ca.payment_type,
                    ca.source_detail,
                    ca.rule_name,
                    ca.needs_review,
                    ca.user_override,
                    m.mapping_source,
                    r.source AS rule_source
                FROM card_transactions ct
                JOIN card_statements cs ON cs.card_statement_id = ct.first_seen_statement_id
                LEFT JOIN card_cat.category_assignments ca
                    ON ca.batch_date = cs.statement_key
                   AND ca.source_row_number = ct.source_row_number
                LEFT JOIN card_cat.merchant_category_mappings m ON m.canonical_merchant = ca.canonical_merchant
                LEFT JOIN card_cat.category_rules r ON r.rule_id = ca.rule_id
                ORDER BY COALESCE(ct.booking_date, ct.purchase_date) DESC, ct.card_transaction_id DESC
                """
            ).fetchall()
        finally:
            connection.close()

        payload = []
        for row in rows:
            record_key = f"card:{int(row['card_transaction_id'])}"
            audit_state = audit_states.get(record_key)
            category_source = str(row["category_source"] or "")
            knowledge_source = str(row["mapping_source"] or "") if category_source == "merchant_mapping" else str(row["rule_source"] or "")
            payload.append(
                self._build_transaction_row(
                    record_key=record_key,
                    source_system="card",
                    transaction_id=int(row["card_transaction_id"]),
                    account_scope=f"card-account-{int(row['card_account_id'])}",
                    issuer_name=str(row["issuer_name"] or ""),
                    cardholder_name=str(row["cardholder_name"] or ""),
                    batch_reference=str(row["statement_key"] or ""),
                    source_csv_path=str(row["source_csv_path"] or ""),
                    source_pdf_path=str(row["source_pdf_path"] or ""),
                    booking_date=str(row["booking_date"] or ""),
                    value_date=str(row["purchase_date"] or ""),
                    amount=Decimal(str(row["signed_amount"] or "0.00")),
                    running_balance=None,
                    row_type=str(row["row_type"] or ""),
                    raw_description=str(row["raw_description"] or ""),
                    canonical_merchant=str(row["canonical_merchant"] or ""),
                    payment_type=str(row["payment_type"] or ""),
                    category=str(row["category"] or ""),
                    subcategory=str(row["subcategory"] or ""),
                    category_source=category_source,
                    knowledge_source=knowledge_source,
                    confidence=Decimal(str(row["category_confidence"] or "0.00")),
                    source_detail=str(row["source_detail"] or ""),
                    rule_name=str(row["rule_name"] or ""),
                    needs_review=bool(row["needs_review"]),
                    user_override=bool(row["user_override"]),
                    review_state="",
                    semantic_source="",
                    duplicate_flag=False,
                    seen_in_batches_count=1,
                    duplicate_import_flag=False,
                    audit_state=audit_state,
                    grouping_rule=grouping_matches.get(record_key),
                )
            )
        return tuple(payload)

    def _build_transaction_row(
        self,
        *,
        record_key: str,
        source_system: str,
        transaction_id: int,
        account_scope: str,
        issuer_name: str,
        cardholder_name: str,
        batch_reference: str,
        source_csv_path: str,
        source_pdf_path: str,
        booking_date: str,
        value_date: str,
        amount: Decimal,
        running_balance: Decimal | None,
        row_type: str,
        raw_description: str,
        canonical_merchant: str,
        payment_type: str,
        category: str,
        subcategory: str,
        category_source: str,
        knowledge_source: str,
        confidence: Decimal,
        source_detail: str,
        rule_name: str,
        needs_review: bool,
        user_override: bool,
        review_state: str,
        semantic_source: str,
        duplicate_flag: bool,
        seen_in_batches_count: int,
        duplicate_import_flag: bool,
        audit_state: sqlite3.Row | None,
        grouping_rule: GroupingRuleRecord | None,
    ) -> TransactionAuditRow:
        validation_status = "" if audit_state is None else str(audit_state["validation_status"] or "")
        validation_note = "" if audit_state is None else str(audit_state["note"] or "")
        group_override = "" if audit_state is None else str(audit_state["group_override"] or "")
        group_label = "" if grouping_rule is None else str(grouping_rule.group_label or "")
        has_grouping_category = grouping_rule is not None and bool(str(grouping_rule.category or "").strip())
        if has_grouping_category and not user_override and category_source != "manual_override":
            category = str(grouping_rule.category or "")
            subcategory = str(grouping_rule.subcategory or "")
            category_source = "grouping_rule"
            knowledge_source = f"operator_grouping_rule:{grouping_rule.grouping_rule_id}"
            confidence = Decimal("1.00")
        suspicious = needs_review or category_source == "uncategorized" or duplicate_flag or review_state in {"queued", "pending"}
        return TransactionAuditRow(
            record_key=record_key,
            source_system=source_system,
            transaction_id=transaction_id,
            account_scope=account_scope,
            issuer_name=issuer_name,
            cardholder_name=cardholder_name,
            batch_reference=batch_reference,
            source_csv_path=source_csv_path,
            source_pdf_path=source_pdf_path,
            booking_date=booking_date,
            value_date=value_date,
            amount=amount,
            running_balance=running_balance,
            row_type=row_type,
            raw_description=raw_description,
            canonical_merchant=canonical_merchant,
            payment_type=payment_type,
            category=category,
            subcategory=subcategory,
            category_source=category_source,
            knowledge_source=knowledge_source,
            confidence=confidence,
            source_detail=source_detail,
            rule_name=rule_name,
            needs_review=needs_review,
            user_override=user_override,
            validation_status=validation_status,
            validation_note=validation_note,
            group_label=group_label,
            group_override=group_override,
            review_state=review_state,
            semantic_source=semantic_source,
            suspicious=suspicious,
            duplicate_flag=duplicate_flag,
            seen_in_batches_count=seen_in_batches_count,
            duplicate_import_flag=duplicate_import_flag,
        )

    def _build_grouping_matches(self) -> dict[str, GroupingRuleRecord]:
        database_path = self.bank_root / "categorization.sqlite3"
        matches: dict[str, GroupingRuleRecord] = {}
        operator_rules = self.audit_state.list_grouping_rules()
        if operator_rules:
            grouped_rows = self._load_operator_group_match_rows()
            for item in grouped_rows:
                matched_rule = self._match_grouping_rule(item, operator_rules)
                if matched_rule is not None:
                    matches[str(item["record_key"])] = matched_rule

        recurrence_labels = self._build_recurrence_group_labels(database_path)
        for record_key, label in recurrence_labels.items():
            if record_key in matches:
                continue
            matches[record_key] = GroupingRuleRecord(
                grouping_rule_id=0,
                source_scope="bank",
                template_key="recurrence",
                group_label=label,
                category="",
                subcategory="",
                canonical_merchant="",
                description_contains="",
                amount_operator="",
                amount_value=None,
            )
        return matches

    def _build_recurrence_group_labels(self, database_path: Path) -> dict[str, str]:
        if not database_path.exists():
            return {}
        repository = HistoricalLedgerRepository(database_path)
        account_ids = sorted({int(row["account_id"]) for row in repository.list_import_history()})
        candidates: list[tuple[int, object]] = []
        for account_id in account_ids:
            analysis = build_recurrence_analysis(self.bank_root, account_id=account_id)
            for candidate in analysis.candidates:
                candidates.append((account_id, candidate))

        labels: dict[str, str] = {}
        for item in self._load_group_match_rows():
            matched = self._match_candidate(item, candidates)
            if matched is not None:
                labels[str(item["record_key"])] = matched.recurrence_group_id
        return labels

    def _load_group_match_rows(self) -> tuple[dict[str, object], ...]:
        rows: list[dict[str, object]] = []
        database_path = self.bank_root / "categorization.sqlite3"
        if database_path.exists():
            connection = sqlite3.connect(database_path)
            connection.row_factory = sqlite3.Row
            try:
                bank_rows = connection.execute(
                    """
                    SELECT
                        h.historical_transaction_id,
                        h.account_id,
                        h.raw_description,
                        h.canonical_merchant,
                        h.payment_type,
                        h.category,
                        h.subcategory,
                        h.signed_amount,
                        s.financial_role
                    FROM historical_transactions h
                    LEFT JOIN transaction_financial_semantics s ON s.historical_transaction_id = h.historical_transaction_id
                    WHERE h.record_status = 'active'
                    """
                ).fetchall()
            finally:
                connection.close()
            for row in bank_rows:
                amount = Decimal(str(row["signed_amount"] or "0.00"))
                rows.append(
                    {
                        "record_key": f"bank:{int(row['historical_transaction_id'])}",
                        "account_id": int(row["account_id"]),
                        "merchant_basis": self._merchant_basis(str(row["canonical_merchant"] or ""), str(row["raw_description"] or "")),
                        "payment_context": self._payment_context(str(row["raw_description"] or ""), str(row["payment_type"] or "")),
                        "category": str(row["category"] or "").lower(),
                        "subcategory": str(row["subcategory"] or "").lower(),
                        "financial_role": str(row["financial_role"] or ""),
                        "direction": "inflow" if amount > ZERO else "outflow",
                        "amount_abs": abs(amount),
                    }
                )
        return tuple(rows)

    def _load_operator_group_match_rows(self) -> tuple[dict[str, object], ...]:
        rows: list[dict[str, object]] = []
        database_path = self.bank_root / "categorization.sqlite3"
        if database_path.exists():
            connection = sqlite3.connect(database_path)
            connection.row_factory = sqlite3.Row
            try:
                bank_rows = connection.execute(
                    """
                    SELECT
                        h.historical_transaction_id,
                        COALESCE(h.canonical_merchant, h.raw_description) AS merchant_value,
                        h.raw_description,
                        h.signed_amount
                    FROM historical_transactions h
                    WHERE h.record_status = 'active'
                    """
                ).fetchall()
            finally:
                connection.close()
            for row in bank_rows:
                rows.append(
                    {
                        "record_key": f"bank:{int(row['historical_transaction_id'])}",
                        "source_system": "bank",
                        "merchant_value": str(row["merchant_value"] or ""),
                        "raw_description": str(row["raw_description"] or ""),
                        "amount_abs": abs(Decimal(str(row["signed_amount"] or "0.00"))),
                    }
                )

        ledger_path = self.cards_root / "cards.sqlite3"
        categorization_path = self.cards_root / "card_categorization.sqlite3"
        if ledger_path.exists():
            connection = sqlite3.connect(ledger_path)
            connection.row_factory = sqlite3.Row
            try:
                if categorization_path.exists():
                    connection.execute("ATTACH DATABASE ? AS card_cat", (categorization_path.as_posix(),))
                    card_rows = connection.execute(
                        """
                        SELECT
                            ct.card_transaction_id,
                            COALESCE(card_cat.category_assignments.canonical_merchant, ct.merchant, ct.raw_description)
                                AS merchant_value,
                            ct.raw_description,
                            ct.signed_amount
                        FROM card_transactions ct
                        LEFT JOIN card_statements cs ON cs.card_statement_id = ct.first_seen_statement_id
                        LEFT JOIN card_cat.category_assignments
                            ON card_cat.category_assignments.batch_date = cs.statement_key
                           AND card_cat.category_assignments.source_row_number = ct.source_row_number
                        """
                    ).fetchall()
                else:
                    card_rows = connection.execute(
                        """
                        SELECT
                            ct.card_transaction_id,
                            COALESCE(ct.merchant, ct.raw_description) AS merchant_value,
                            ct.raw_description,
                            ct.signed_amount
                        FROM card_transactions ct
                        """
                    ).fetchall()
            finally:
                connection.close()
            for row in card_rows:
                rows.append(
                    {
                        "record_key": f"card:{int(row['card_transaction_id'])}",
                        "source_system": "card",
                        "merchant_value": str(row["merchant_value"] or ""),
                        "raw_description": str(row["raw_description"] or ""),
                        "amount_abs": abs(Decimal(str(row["signed_amount"] or "0.00"))),
                    }
                )
        return tuple(rows)

    def _match_grouping_rule(
        self,
        item: dict[str, object],
        rules: tuple[GroupingRuleRecord, ...],
    ) -> GroupingRuleRecord | None:
        sorted_rules = sorted(
            rules,
            key=lambda rule: (
                -self._grouping_rule_specificity(rule),
                -(0 if rule.source_scope == "both" else 1),
                -rule.grouping_rule_id,
            ),
        )
        for rule in sorted_rules:
            if not self._grouping_rule_scope_matches(rule.source_scope, str(item["source_system"] or "")):
                continue
            if self._normalize_text(rule.canonical_merchant) != self._normalize_text(str(item["merchant_value"] or "")):
                continue
            description_contains = self._normalize_text(rule.description_contains)
            raw_description = self._normalize_text(str(item["raw_description"] or ""))
            if description_contains and description_contains not in raw_description:
                continue
            amount_operator = str(rule.amount_operator or "").strip()
            if amount_operator:
                amount_abs = Decimal(str(item["amount_abs"] or "0.00"))
                if rule.amount_value is None:
                    continue
                if amount_operator == "=" and amount_abs != rule.amount_value:
                    continue
                if amount_operator == ">=" and amount_abs < rule.amount_value:
                    continue
                if amount_operator == "<=" and amount_abs > rule.amount_value:
                    continue
            return rule
        return None

    @staticmethod
    def _grouping_rule_scope_matches(source_scope: str, source_system: str) -> bool:
        normalized_scope = str(source_scope or "").strip().lower()
        normalized_source = str(source_system or "").strip().lower()
        return normalized_scope == "both" or normalized_scope == normalized_source

    @staticmethod
    def _grouping_rule_specificity(rule: GroupingRuleRecord) -> int:
        score = 1
        if str(rule.description_contains or "").strip():
            score += 1
        if str(rule.amount_operator or "").strip():
            score += 1
        return score

    @staticmethod
    def _normalize_text(value: str) -> str:
        return " ".join(str(value or "").strip().lower().split())

    def _match_candidate(self, item: dict[str, object], candidates: list[tuple[int, object]]):
        for account_id, candidate in candidates:
            if int(item["account_id"]) != account_id:
                continue
            role, direction, category, subcategory, merchant_basis, context = str(candidate.recurrence_key).split("|", 5)
            if str(item["financial_role"] or "") != role:
                continue
            if str(item["direction"] or "") != direction:
                continue
            if str(item["category"] or "") != category:
                continue
            if str(item["subcategory"] or "") != subcategory:
                continue
            if str(item["merchant_basis"] or "") != merchant_basis:
                continue
            if str(item["payment_context"] or "") != context:
                continue
            tolerance = max(Decimal("5.00"), candidate.average_amount * Decimal("0.08"))
            if abs(Decimal(str(item["amount_abs"])) - candidate.average_amount) > tolerance:
                continue
            return candidate
        return None

    def _save_bank_transaction_category(self, transaction_id: int, category: str, subcategory: str) -> bool:
        database_path = self.bank_root / "categorization.sqlite3"
        repository = CategorizationRepository(database_path)
        historical_repository = HistoricalLedgerRepository(database_path)
        historical_row = historical_repository.fetch_historical_transaction(transaction_id)
        if historical_row is None or not historical_row["categorization_transaction_key"]:
            return False
        assignment = repository.fetch_assignment(str(historical_row["categorization_transaction_key"]))
        if assignment is None:
            return False
        payload = dict(assignment)
        payload.update(
            {
                "category": category,
                "subcategory": subcategory,
                "category_confidence": "1.00",
                "category_source": "manual_override",
                "source_detail": "Audit review manual category override",
                "rule_id": None,
                "rule_name": "",
                "user_override": 1,
                "needs_review": 0,
            }
        )
        repository.upsert_assignment(payload)
        with historical_repository.connection() as connection:
            connection.execute(
                """
                UPDATE historical_transactions
                SET
                    category = ?,
                    subcategory = ?,
                    category_confidence = '1.00',
                    category_source = 'manual_override',
                    updated_at = CURRENT_TIMESTAMP
                WHERE historical_transaction_id = ?
                """,
                (category, subcategory, transaction_id),
            )
        return True

    def _save_card_transaction_category(self, transaction_id: int, category: str, subcategory: str) -> bool:
        ledger_path = self.cards_root / "cards.sqlite3"
        categorization_path = self.cards_root / "card_categorization.sqlite3"
        repository = CategorizationRepository(categorization_path)
        connection = sqlite3.connect(ledger_path)
        connection.row_factory = sqlite3.Row
        try:
            row = connection.execute(
                """
                SELECT source_row_number, first_seen_statement_id
                FROM card_transactions
                WHERE card_transaction_id = ?
                """,
                (transaction_id,),
            ).fetchone()
            if row is None:
                return False
            statement = connection.execute(
                "SELECT statement_key FROM card_statements WHERE card_statement_id = ?",
                (int(row["first_seen_statement_id"]),),
            ).fetchone()
        finally:
            connection.close()
        if statement is None:
            return False
        direct = sqlite3.connect(categorization_path)
        direct.row_factory = sqlite3.Row
        try:
            assignment = direct.execute(
                """
                SELECT *
                FROM category_assignments
                WHERE batch_date = ? AND source_row_number = ?
                LIMIT 1
                """,
                (str(statement["statement_key"]), int(row["source_row_number"])),
            ).fetchone()
        finally:
            direct.close()
        if assignment is None:
            return False
        payload = dict(assignment)
        payload.update(
            {
                "category": category,
                "subcategory": subcategory,
                "category_confidence": "1.00",
                "category_source": "manual_override",
                "source_detail": "Audit review manual category override",
                "rule_id": None,
                "rule_name": "",
                "user_override": 1,
                "needs_review": 0,
            }
        )
        repository.upsert_assignment(payload)
        return True

    @staticmethod
    def _split_record_key(record_key: str) -> tuple[str, str]:
        source_system, identifier = record_key.split(":", 1)
        return source_system, identifier

    @staticmethod
    def _merchant_basis(canonical_merchant: str, raw_description: str) -> str:
        value = canonical_merchant or raw_description
        return " ".join("".join(ch if ch.isalnum() else " " for ch in value.lower()).split())

    def _persist_category_definition(self, *, source_scope: str, category: str, subcategory: str) -> None:
        category_value = str(category or "").strip()
        if not category_value:
            raise ValueError("Category is required.")
        subcategory_value = str(subcategory or "").strip()
        normalized_scope = str(source_scope or "").strip().lower()
        if normalized_scope not in {"bank", "card", "both"}:
            raise ValueError(f"Unsupported source scope: {source_scope}")
        targets: list[Path] = []
        if normalized_scope in {"bank", "both"}:
            targets.append(self.bank_root / "categorization.sqlite3")
        if normalized_scope in {"card", "both"}:
            targets.append(self.cards_root / "card_categorization.sqlite3")
        for database_path in targets:
            CategorizationRepository(database_path).upsert_category_definition(
                category_value,
                subcategory_value,
            )

    @staticmethod
    def _payment_context(raw_description: str, payment_type: str) -> str:
        lowered = " ".join(raw_description.lower().split())
        if payment_type.strip().lower() == "salary":
            return "salary"
        for needle, label in (
            ("standing order", "standing_order"),
            ("e-bill", "e_bill"),
            ("direct debit", "direct_debit"),
            ("instant payment", "instant_payment"),
            ("credit", "credit"),
            ("payment order", "payment_order"),
        ):
            if needle in lowered:
                return label
        return payment_type.strip().lower() or "other"
