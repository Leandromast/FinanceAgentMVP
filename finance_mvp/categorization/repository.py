from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

from finance_mvp.domain.models import (
    CategoryDefinition,
    CategoryRule,
    MerchantCategoryMapping,
    RuleCondition,
    WebCategorizationSuggestion,
    WebEnrichmentResult,
)


DEFAULT_CATEGORIES: tuple[CategoryDefinition, ...] = (
    CategoryDefinition("Income", "Salary"),
    CategoryDefinition("Housing", "Standing Order"),
    CategoryDefinition("Utilities", "Telecom"),
    CategoryDefinition("Insurance", ""),
    CategoryDefinition("Transport", "Public Transport"),
    CategoryDefinition("Groceries", ""),
    CategoryDefinition("Dining", ""),
    CategoryDefinition("Health", ""),
    CategoryDefinition("Shopping", ""),
    CategoryDefinition("Cash", ""),
    CategoryDefinition("Taxes", ""),
    CategoryDefinition("Transfers", ""),
    CategoryDefinition("Transfers", "Opening Balance"),
    CategoryDefinition("Investments", ""),
    CategoryDefinition("Fees", ""),
    CategoryDefinition("Other", "Recurring"),
    CategoryDefinition("Other", "Uncategorized"),
)


DEFAULT_RULES: tuple[CategoryRule, ...] = (
    CategoryRule(None, 10, "Insurance", "", "contains", "concordia", payment_type="e_bill", confidence=Decimal("0.95"), name="Concordia eBill"),
    CategoryRule(None, 20, "Transport", "Public Transport", "contains", "sbb", confidence=Decimal("0.93"), name="Swiss Rail SBB"),
    CategoryRule(None, 30, "Utilities", "Telecom", "contains", "salt", confidence=Decimal("0.92"), name="Salt Telecom"),
    CategoryRule(None, 40, "Groceries", "", "contains", "migros", confidence=Decimal("0.90"), name="Migros Grocery"),
    CategoryRule(None, 41, "Groceries", "", "contains", "coop", confidence=Decimal("0.90"), name="Coop Grocery"),
    CategoryRule(None, 42, "Groceries", "", "contains", "lidl", confidence=Decimal("0.90"), name="Lidl Grocery"),
    CategoryRule(None, 50, "Taxes", "", "regex", r"(steuer|tax office|kanton|gemeinde)", confidence=Decimal("0.95"), name="Swiss Tax Office"),
    CategoryRule(None, 60, "Investments", "", "contains", "swissquote", confidence=Decimal("0.95"), name="Swissquote Investment"),
    CategoryRule(None, 70, "Cash", "", "payment_type", "cash", confidence=Decimal("0.95"), name="Cash Withdrawal"),
    CategoryRule(None, 80, "Income", "Salary", "payment_type", "salary", confidence=Decimal("0.94"), name="Salary Payment"),
    CategoryRule(None, 90, "Transfers", "", "contains", "credit card statement", confidence=Decimal("0.86"), name="Credit Card Statement"),
)

class CategorizationRepository:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS categories (
                    category TEXT NOT NULL,
                    subcategory TEXT NOT NULL DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    PRIMARY KEY (category, subcategory)
                );

                CREATE TABLE IF NOT EXISTS category_rules (
                    rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL DEFAULT '',
                    priority INTEGER NOT NULL,
                    category TEXT NOT NULL,
                    subcategory TEXT NOT NULL DEFAULT '',
                    match_type TEXT NOT NULL,
                    pattern TEXT NOT NULL,
                    payment_type TEXT,
                    amount_min TEXT,
                    amount_max TEXT,
                    recurring_only INTEGER NOT NULL DEFAULT 0,
                    confidence TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    source TEXT NOT NULL DEFAULT 'local'
                );

                CREATE TABLE IF NOT EXISTS category_rule_conditions (
                    rule_condition_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rule_id INTEGER NOT NULL,
                    field_name TEXT NOT NULL,
                    operator TEXT NOT NULL,
                    value_text TEXT NOT NULL DEFAULT '',
                    value_min TEXT,
                    value_max TEXT,
                    FOREIGN KEY(rule_id) REFERENCES category_rules(rule_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS merchant_aliases (
                    alias TEXT PRIMARY KEY,
                    canonical_merchant TEXT NOT NULL,
                    payment_type TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS merchant_category_mappings (
                    canonical_merchant TEXT PRIMARY KEY,
                    default_category TEXT NOT NULL,
                    default_subcategory TEXT NOT NULL DEFAULT '',
                    mapping_source TEXT NOT NULL DEFAULT 'local',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_used TEXT,
                    last_updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS category_assignments (
                    transaction_key TEXT PRIMARY KEY,
                    batch_date TEXT NOT NULL,
                    source_row_number INTEGER NOT NULL,
                    transaction_number TEXT,
                    raw_description TEXT NOT NULL,
                    canonical_merchant TEXT NOT NULL,
                    payment_type TEXT NOT NULL,
                    category TEXT NOT NULL,
                    subcategory TEXT NOT NULL DEFAULT '',
                    category_confidence TEXT NOT NULL,
                    category_source TEXT NOT NULL,
                    source_detail TEXT NOT NULL DEFAULT '',
                    rule_id INTEGER,
                    rule_name TEXT NOT NULL DEFAULT '',
                    user_override INTEGER NOT NULL DEFAULT 0,
                    needs_review INTEGER NOT NULL DEFAULT 0,
                    excluded_from_categorization INTEGER NOT NULL DEFAULT 0,
                    is_recurring_candidate INTEGER NOT NULL DEFAULT 0,
                    enrichment_status TEXT NOT NULL DEFAULT 'not_applicable',
                    enrichment_source TEXT NOT NULL DEFAULT '',
                    enrichment_confidence TEXT,
                    inferred_website TEXT NOT NULL DEFAULT '',
                    inferred_business_type TEXT NOT NULL DEFAULT '',
                    assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS merchant_enrichment_cache (
                    lookup_key TEXT PRIMARY KEY,
                    canonical_merchant TEXT NOT NULL,
                    payment_type TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL,
                    subcategory TEXT NOT NULL DEFAULT '',
                    confidence TEXT NOT NULL,
                    provider_name TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'web_enrichment',
                    inferred_website TEXT NOT NULL DEFAULT '',
                    inferred_business_type TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS web_categorization_suggestions (
                    suggestion_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_domain TEXT NOT NULL,
                    transaction_key TEXT NOT NULL,
                    batch_reference TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    raw_description TEXT NOT NULL,
                    normalized_description TEXT NOT NULL DEFAULT '',
                    amount TEXT NOT NULL DEFAULT '0.00',
                    row_type TEXT NOT NULL DEFAULT '',
                    payment_type TEXT NOT NULL DEFAULT '',
                    current_category TEXT NOT NULL DEFAULT '',
                    current_subcategory TEXT NOT NULL DEFAULT '',
                    current_category_source TEXT NOT NULL DEFAULT '',
                    current_confidence TEXT NOT NULL DEFAULT '0.00',
                    lookup_key TEXT NOT NULL DEFAULT '',
                    suggested_merchant TEXT NOT NULL DEFAULT '',
                    suggested_category TEXT NOT NULL DEFAULT '',
                    suggested_subcategory TEXT NOT NULL DEFAULT '',
                    confidence_score TEXT NOT NULL DEFAULT '0.00',
                    confidence_reason TEXT NOT NULL DEFAULT '',
                    evidence_summary TEXT NOT NULL DEFAULT '',
                    source_provider TEXT NOT NULL DEFAULT '',
                    suggestion_fingerprint TEXT NOT NULL,
                    review_status TEXT NOT NULL DEFAULT 'pending',
                    review_decision TEXT NOT NULL DEFAULT '',
                    review_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    reviewed_at TEXT,
                    UNIQUE(source_domain, transaction_key, suggestion_fingerprint)
                );

                CREATE INDEX IF NOT EXISTS idx_web_categorization_suggestions_lookup
                ON web_categorization_suggestions(lookup_key, review_status);

                CREATE INDEX IF NOT EXISTS idx_web_categorization_suggestions_batch
                ON web_categorization_suggestions(source_domain, batch_reference, review_status);
                """
            )
            self._ensure_column(connection, "category_rules", "source", "TEXT NOT NULL DEFAULT 'local'")
            self._ensure_column(connection, "category_rules", "name", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "category_assignments", "source_detail", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "category_assignments", "rule_name", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(
                connection,
                "category_assignments",
                "enrichment_status",
                "TEXT NOT NULL DEFAULT 'not_applicable'",
            )
            self._ensure_column(connection, "category_assignments", "enrichment_source", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "category_assignments", "enrichment_confidence", "TEXT")
            self._ensure_column(connection, "category_assignments", "inferred_website", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(
                connection,
                "category_assignments",
                "inferred_business_type",
                "TEXT NOT NULL DEFAULT ''",
            )
            self._ensure_column(connection, "merchant_enrichment_cache", "inferred_website", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(
                connection,
                "merchant_enrichment_cache",
                "inferred_business_type",
                "TEXT NOT NULL DEFAULT ''",
            )
            self._ensure_column(
                connection,
                "web_categorization_suggestions",
                "source_domain",
                "TEXT NOT NULL DEFAULT 'bank'",
            )
            self._ensure_column(
                connection,
                "web_categorization_suggestions",
                "transaction_key",
                "TEXT NOT NULL DEFAULT ''",
            )
            self._ensure_column(
                connection,
                "web_categorization_suggestions",
                "batch_reference",
                "TEXT NOT NULL DEFAULT ''",
            )
            self._ensure_column(connection, "web_categorization_suggestions", "description", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "web_categorization_suggestions", "normalized_description", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "web_categorization_suggestions", "amount", "TEXT NOT NULL DEFAULT '0.00'")
            self._ensure_column(connection, "web_categorization_suggestions", "row_type", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "web_categorization_suggestions", "payment_type", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "web_categorization_suggestions", "current_category", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "web_categorization_suggestions", "current_subcategory", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(
                connection,
                "web_categorization_suggestions",
                "current_category_source",
                "TEXT NOT NULL DEFAULT ''",
            )
            self._ensure_column(
                connection,
                "web_categorization_suggestions",
                "current_confidence",
                "TEXT NOT NULL DEFAULT '0.00'",
            )
            self._ensure_column(connection, "web_categorization_suggestions", "lookup_key", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "web_categorization_suggestions", "suggested_merchant", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "web_categorization_suggestions", "suggested_category", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "web_categorization_suggestions", "suggested_subcategory", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(
                connection,
                "web_categorization_suggestions",
                "confidence_score",
                "TEXT NOT NULL DEFAULT '0.00'",
            )
            self._ensure_column(
                connection,
                "web_categorization_suggestions",
                "confidence_reason",
                "TEXT NOT NULL DEFAULT ''",
            )
            self._ensure_column(
                connection,
                "web_categorization_suggestions",
                "evidence_summary",
                "TEXT NOT NULL DEFAULT ''",
            )
            self._ensure_column(connection, "web_categorization_suggestions", "source_provider", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(
                connection,
                "web_categorization_suggestions",
                "suggestion_fingerprint",
                "TEXT NOT NULL DEFAULT ''",
            )
            self._ensure_column(connection, "web_categorization_suggestions", "review_status", "TEXT NOT NULL DEFAULT 'pending'")
            self._ensure_column(connection, "web_categorization_suggestions", "review_decision", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "web_categorization_suggestions", "review_note", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "web_categorization_suggestions", "reviewed_at", "TEXT")
            self._seed_defaults(connection)

    def _ensure_column(self, connection: sqlite3.Connection, table_name: str, column_name: str, definition: str) -> None:
        columns = {
            row["name"]
            for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()
        }
        if column_name not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")

    def _seed_defaults(self, connection: sqlite3.Connection) -> None:
        category_count = connection.execute("SELECT COUNT(*) AS count FROM categories").fetchone()["count"]
        if category_count == 0:
            connection.executemany(
                "INSERT INTO categories (category, subcategory, is_active) VALUES (?, ?, ?)",
                [(item.category, item.subcategory, 1 if item.is_active else 0) for item in DEFAULT_CATEGORIES],
            )

        rule_count = connection.execute("SELECT COUNT(*) AS count FROM category_rules").fetchone()["count"]
        if rule_count == 0:
            connection.executemany(
                """
                INSERT INTO category_rules (
                    name, priority, category, subcategory, match_type, pattern, payment_type,
                    amount_min, amount_max, recurring_only, confidence, is_active, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        rule.name,
                        rule.priority,
                        rule.category,
                        rule.subcategory,
                        rule.match_type,
                        rule.pattern,
                        rule.payment_type,
                        str(rule.amount_min) if rule.amount_min is not None else None,
                        str(rule.amount_max) if rule.amount_max is not None else None,
                        1 if rule.recurring_only else 0,
                        str(rule.confidence),
                        1 if rule.is_active else 0,
                        rule.source,
                    )
                    for rule in DEFAULT_RULES
                ],
            )
            rule_rows = connection.execute(
                """
                SELECT rule_id, match_type, pattern, payment_type, amount_min, amount_max
                FROM category_rules
                ORDER BY rule_id
                """
            ).fetchall()
            for row in rule_rows:
                self._seed_legacy_conditions(connection, row)

    def _seed_legacy_conditions(self, connection: sqlite3.Connection, row: sqlite3.Row) -> None:
        condition_count = connection.execute(
            "SELECT COUNT(*) AS count FROM category_rule_conditions WHERE rule_id = ?",
            (row["rule_id"],),
        ).fetchone()["count"]
        if condition_count:
            return

        conditions = self._legacy_conditions_from_values(
            match_type=row["match_type"],
            pattern=row["pattern"],
            payment_type=row["payment_type"],
            amount_min=Decimal(row["amount_min"]) if row["amount_min"] else None,
            amount_max=Decimal(row["amount_max"]) if row["amount_max"] else None,
        )
        if not conditions:
            return
        connection.executemany(
            """
            INSERT INTO category_rule_conditions (rule_id, field_name, operator, value_text, value_min, value_max)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    row["rule_id"],
                    condition.field_name,
                    condition.operator,
                    condition.value,
                    str(condition.value_min) if condition.value_min is not None else None,
                    str(condition.value_max) if condition.value_max is not None else None,
                )
                for condition in conditions
            ],
        )

    def _legacy_conditions_from_values(
        self,
        *,
        match_type: str,
        pattern: str,
        payment_type: str | None,
        amount_min: Decimal | None,
        amount_max: Decimal | None,
    ) -> tuple[RuleCondition, ...]:
        conditions: list[RuleCondition] = []
        if match_type == "exact":
            conditions.append(RuleCondition(field_name="canonical_merchant", operator="equals", value=pattern))
        elif match_type == "contains":
            conditions.append(RuleCondition(field_name="raw_description", operator="contains", value=pattern))
        elif match_type == "regex":
            conditions.append(RuleCondition(field_name="raw_description", operator="regex", value=pattern))
        elif match_type == "payment_type":
            conditions.append(RuleCondition(field_name="payment_type", operator="equals", value=pattern))
        if payment_type:
            conditions.append(RuleCondition(field_name="payment_type", operator="equals", value=payment_type))
        if amount_min is not None and amount_max is not None:
            conditions.append(
                RuleCondition(field_name="signed_amount", operator="between", value_min=amount_min, value_max=amount_max)
            )
        elif amount_min is not None:
            conditions.append(RuleCondition(field_name="signed_amount", operator="greater_or_equal", value_min=amount_min))
        elif amount_max is not None:
            conditions.append(RuleCondition(field_name="signed_amount", operator="less_or_equal", value_max=amount_max))
        return tuple(conditions)

    def fetch_categories(self) -> tuple[CategoryDefinition, ...]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT category, subcategory, is_active FROM categories ORDER BY category, subcategory"
            ).fetchall()
        return tuple(CategoryDefinition(row["category"], row["subcategory"], bool(row["is_active"])) for row in rows)

    def upsert_category_definition(
        self,
        category: str,
        subcategory: str = "",
        *,
        is_active: bool = True,
    ) -> None:
        category_value = str(category or "").strip()
        subcategory_value = str(subcategory or "").strip()
        if not category_value:
            raise ValueError("Category is required.")
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO categories (category, subcategory, is_active)
                VALUES (?, ?, ?)
                ON CONFLICT(category, subcategory) DO UPDATE SET
                    is_active = excluded.is_active
                """,
                (category_value, subcategory_value, 1 if is_active else 0),
            )

    def fetch_rules(self) -> tuple[CategoryRule, ...]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT rule_id, name, priority, category, subcategory, match_type, pattern, payment_type,
                       amount_min, amount_max, recurring_only, confidence, is_active, source
                FROM category_rules
                ORDER BY priority, rule_id
                """
            ).fetchall()
            conditions = self.fetch_rule_conditions()
        conditions_by_rule: dict[int, list[RuleCondition]] = {}
        for rule_id, condition in conditions:
            conditions_by_rule.setdefault(rule_id, []).append(condition)
        return tuple(
            CategoryRule(
                rule_id=row["rule_id"],
                name=row["name"] or "",
                priority=row["priority"],
                category=row["category"],
                subcategory=row["subcategory"],
                match_type=row["match_type"],
                pattern=row["pattern"],
                payment_type=row["payment_type"],
                amount_min=Decimal(row["amount_min"]) if row["amount_min"] else None,
                amount_max=Decimal(row["amount_max"]) if row["amount_max"] else None,
                recurring_only=bool(row["recurring_only"]),
                confidence=Decimal(row["confidence"]),
                is_active=bool(row["is_active"]),
                source=row["source"] or "local",
                conditions=tuple(conditions_by_rule.get(row["rule_id"], [])),
            )
            for row in rows
        )

    def fetch_rule_conditions(self) -> tuple[tuple[int, RuleCondition], ...]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT rule_id, field_name, operator, value_text, value_min, value_max
                FROM category_rule_conditions
                ORDER BY rule_id, rule_condition_id
                """
            ).fetchall()
        return tuple(
            (
                row["rule_id"],
                RuleCondition(
                    field_name=row["field_name"],
                    operator=row["operator"],
                    value=row["value_text"],
                    value_min=Decimal(row["value_min"]) if row["value_min"] else None,
                    value_max=Decimal(row["value_max"]) if row["value_max"] else None,
                ),
            )
            for row in rows
        )

    def fetch_alias(self, alias: str) -> tuple[str, str] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT canonical_merchant, payment_type FROM merchant_aliases WHERE alias = ?",
                (alias.lower(),),
            ).fetchone()
        if row is None:
            return None
        return (row["canonical_merchant"], row["payment_type"])

    def fetch_latest_alias_for_canonical_merchant(self, canonical_merchant: str) -> str | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT alias
                FROM merchant_aliases
                WHERE canonical_merchant = ?
                ORDER BY updated_at DESC, alias
                LIMIT 1
                """,
                (canonical_merchant,),
            ).fetchone()
        if row is None:
            return None
        return str(row["alias"] or "")

    def upsert_alias(self, alias: str, canonical_merchant: str, payment_type: str) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO merchant_aliases (alias, canonical_merchant, payment_type)
                VALUES (?, ?, ?)
                ON CONFLICT(alias) DO UPDATE SET
                    canonical_merchant = excluded.canonical_merchant,
                    payment_type = excluded.payment_type,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (alias.lower(), canonical_merchant, payment_type),
            )

    def fetch_merchant_mapping(self, canonical_merchant: str) -> MerchantCategoryMapping | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT canonical_merchant, default_category, default_subcategory, mapping_source,
                       enabled, last_used, last_updated
                FROM merchant_category_mappings
                WHERE canonical_merchant = ?
                """,
                (canonical_merchant,),
            ).fetchone()
        if row is None:
            return None
        linked_rule_count = self._linked_rule_count_for_merchant(canonical_merchant)
        return MerchantCategoryMapping(
            canonical_merchant=row["canonical_merchant"],
            default_category=row["default_category"],
            default_subcategory=row["default_subcategory"],
            mapping_source=row["mapping_source"],
            enabled=bool(row["enabled"]),
            last_used=row["last_used"],
            last_updated=row["last_updated"],
            linked_rule_count=linked_rule_count,
        )

    def fetch_merchant_mappings(self) -> tuple[MerchantCategoryMapping, ...]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT canonical_merchant, default_category, default_subcategory, mapping_source,
                       enabled, last_used, last_updated
                FROM merchant_category_mappings
                ORDER BY canonical_merchant
                """
            ).fetchall()
        return tuple(
            MerchantCategoryMapping(
                canonical_merchant=row["canonical_merchant"],
                default_category=row["default_category"],
                default_subcategory=row["default_subcategory"],
                mapping_source=row["mapping_source"],
                enabled=bool(row["enabled"]),
                last_used=row["last_used"],
                last_updated=row["last_updated"],
                linked_rule_count=self._linked_rule_count_for_merchant(row["canonical_merchant"]),
            )
            for row in rows
        )

    def upsert_merchant_mapping(self, mapping: MerchantCategoryMapping) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO merchant_category_mappings (
                    canonical_merchant, default_category, default_subcategory, mapping_source, enabled, last_used
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(canonical_merchant) DO UPDATE SET
                    default_category = excluded.default_category,
                    default_subcategory = excluded.default_subcategory,
                    mapping_source = excluded.mapping_source,
                    enabled = excluded.enabled,
                    last_used = COALESCE(excluded.last_used, merchant_category_mappings.last_used),
                    last_updated = CURRENT_TIMESTAMP
                """,
                (
                    mapping.canonical_merchant,
                    mapping.default_category,
                    mapping.default_subcategory,
                    mapping.mapping_source,
                    1 if mapping.enabled else 0,
                    mapping.last_used,
                ),
            )

    def delete_merchant_mapping(self, canonical_merchant: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "DELETE FROM merchant_category_mappings WHERE canonical_merchant = ?",
                (canonical_merchant,),
            )

    def set_merchant_mapping_enabled(self, canonical_merchant: str, enabled: bool) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE merchant_category_mappings
                SET enabled = ?, last_updated = CURRENT_TIMESTAMP
                WHERE canonical_merchant = ?
                """,
                (1 if enabled else 0, canonical_merchant),
            )

    def touch_merchant_mapping_usage(self, canonical_merchant: str) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE merchant_category_mappings
                SET last_used = CURRENT_TIMESTAMP
                WHERE canonical_merchant = ?
                """,
                (canonical_merchant,),
            )

    def _linked_rule_count_for_merchant(self, canonical_merchant: str) -> int:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) AS count
                FROM category_rule_conditions
                WHERE field_name = 'canonical_merchant'
                  AND operator = 'equals'
                  AND LOWER(value_text) = LOWER(?)
                """,
                (canonical_merchant,),
            ).fetchone()
        return int(row["count"]) if row is not None else 0

    def fetch_assignment(self, transaction_key: str) -> sqlite3.Row | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM category_assignments WHERE transaction_key = ?",
                (transaction_key,),
            ).fetchone()
        return row

    def upsert_assignment(self, payload: dict[str, object]) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO category_assignments (
                    transaction_key, batch_date, source_row_number, transaction_number, raw_description,
                    canonical_merchant, payment_type, category, subcategory, category_confidence,
                    category_source, source_detail, rule_id, rule_name, user_override, needs_review,
                    excluded_from_categorization, is_recurring_candidate, enrichment_status, enrichment_source,
                    enrichment_confidence, inferred_website, inferred_business_type
                ) VALUES (
                    :transaction_key, :batch_date, :source_row_number, :transaction_number, :raw_description,
                    :canonical_merchant, :payment_type, :category, :subcategory, :category_confidence,
                    :category_source, :source_detail, :rule_id, :rule_name, :user_override, :needs_review,
                    :excluded_from_categorization, :is_recurring_candidate, :enrichment_status, :enrichment_source,
                    :enrichment_confidence, :inferred_website, :inferred_business_type
                )
                ON CONFLICT(transaction_key) DO UPDATE SET
                    canonical_merchant = excluded.canonical_merchant,
                    payment_type = excluded.payment_type,
                    category = excluded.category,
                    subcategory = excluded.subcategory,
                    category_confidence = excluded.category_confidence,
                    category_source = excluded.category_source,
                    source_detail = excluded.source_detail,
                    rule_id = excluded.rule_id,
                    rule_name = excluded.rule_name,
                    user_override = excluded.user_override,
                    needs_review = excluded.needs_review,
                    excluded_from_categorization = excluded.excluded_from_categorization,
                    is_recurring_candidate = excluded.is_recurring_candidate,
                    enrichment_status = excluded.enrichment_status,
                    enrichment_source = excluded.enrichment_source,
                    enrichment_confidence = excluded.enrichment_confidence,
                    inferred_website = excluded.inferred_website,
                    inferred_business_type = excluded.inferred_business_type,
                    assigned_at = CURRENT_TIMESTAMP
                """,
                payload,
            )

    def create_rule(self, rule: CategoryRule) -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO category_rules (
                    name, priority, category, subcategory, match_type, pattern, payment_type,
                    amount_min, amount_max, recurring_only, confidence, is_active, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rule.name,
                    rule.priority,
                    rule.category,
                    rule.subcategory,
                    rule.match_type,
                    rule.pattern,
                    rule.payment_type,
                    str(rule.amount_min) if rule.amount_min is not None else None,
                    str(rule.amount_max) if rule.amount_max is not None else None,
                    1 if rule.recurring_only else 0,
                    str(rule.confidence),
                    1 if rule.is_active else 0,
                    rule.source,
                ),
            )
            rule_id = int(cursor.lastrowid)
            self._replace_rule_conditions(connection, rule_id, self._rule_conditions_for_storage(rule))
            return rule_id

    def update_rule(self, rule: CategoryRule) -> None:
        if rule.rule_id is None:
            raise ValueError("Cannot update rule without a rule_id.")
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE category_rules
                SET name = ?, priority = ?, category = ?, subcategory = ?, match_type = ?, pattern = ?,
                    payment_type = ?, amount_min = ?, amount_max = ?, recurring_only = ?,
                    confidence = ?, is_active = ?, source = ?
                WHERE rule_id = ?
                """,
                (
                    rule.name,
                    rule.priority,
                    rule.category,
                    rule.subcategory,
                    rule.match_type,
                    rule.pattern,
                    rule.payment_type,
                    str(rule.amount_min) if rule.amount_min is not None else None,
                    str(rule.amount_max) if rule.amount_max is not None else None,
                    1 if rule.recurring_only else 0,
                    str(rule.confidence),
                    1 if rule.is_active else 0,
                    rule.source,
                    rule.rule_id,
                ),
            )
            self._replace_rule_conditions(connection, rule.rule_id, self._rule_conditions_for_storage(rule))

    def set_rule_enabled(self, rule_id: int, enabled: bool) -> None:
        with self._connection() as connection:
            connection.execute(
                "UPDATE category_rules SET is_active = ? WHERE rule_id = ?",
                (1 if enabled else 0, rule_id),
            )

    def delete_rule(self, rule_id: int) -> None:
        with self._connection() as connection:
            connection.execute("DELETE FROM category_rule_conditions WHERE rule_id = ?", (rule_id,))
            connection.execute("DELETE FROM category_rules WHERE rule_id = ?", (rule_id,))

    def _rule_conditions_for_storage(self, rule: CategoryRule) -> tuple[RuleCondition, ...]:
        return rule.conditions or self._legacy_conditions_from_values(
            match_type=rule.match_type,
            pattern=rule.pattern,
            payment_type=rule.payment_type,
            amount_min=rule.amount_min,
            amount_max=rule.amount_max,
        )

    def _replace_rule_conditions(
        self,
        connection: sqlite3.Connection,
        rule_id: int,
        conditions: tuple[RuleCondition, ...],
    ) -> None:
        connection.execute("DELETE FROM category_rule_conditions WHERE rule_id = ?", (rule_id,))
        if not conditions:
            return
        connection.executemany(
            """
            INSERT INTO category_rule_conditions (rule_id, field_name, operator, value_text, value_min, value_max)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    rule_id,
                    condition.field_name,
                    condition.operator,
                    condition.value,
                    str(condition.value_min) if condition.value_min is not None else None,
                    str(condition.value_max) if condition.value_max is not None else None,
                )
                for condition in conditions
            ],
        )

    def fetch_web_enrichment(self, lookup_key: str) -> WebEnrichmentResult | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT lookup_key, canonical_merchant, payment_type, category, subcategory, confidence,
                       provider_name, source, inferred_website, inferred_business_type
                FROM merchant_enrichment_cache
                WHERE lookup_key = ?
                """,
                (lookup_key,),
            ).fetchone()
        if row is None:
            return None
        return WebEnrichmentResult(
            lookup_key=row["lookup_key"],
            canonical_merchant=row["canonical_merchant"],
            payment_type=row["payment_type"],
            category=row["category"],
            subcategory=row["subcategory"],
            confidence=Decimal(row["confidence"]),
            provider_name=row["provider_name"],
            source=row["source"],
            inferred_website=row["inferred_website"] or "",
            inferred_business_type=row["inferred_business_type"] or "",
        )

    def upsert_web_enrichment(self, enrichment: WebEnrichmentResult) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO merchant_enrichment_cache (
                    lookup_key, canonical_merchant, payment_type, category, subcategory, confidence, provider_name,
                    source, inferred_website, inferred_business_type
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(lookup_key) DO UPDATE SET
                    canonical_merchant = excluded.canonical_merchant,
                    payment_type = excluded.payment_type,
                    category = excluded.category,
                    subcategory = excluded.subcategory,
                    confidence = excluded.confidence,
                    provider_name = excluded.provider_name,
                    source = excluded.source,
                    inferred_website = excluded.inferred_website,
                    inferred_business_type = excluded.inferred_business_type,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    enrichment.lookup_key,
                    enrichment.canonical_merchant,
                    enrichment.payment_type,
                    enrichment.category,
                    enrichment.subcategory,
                    str(enrichment.confidence),
                    enrichment.provider_name,
                    enrichment.source,
                    enrichment.inferred_website,
                    enrichment.inferred_business_type,
                ),
            )

    def fetch_web_suggestion(self, suggestion_id: int) -> WebCategorizationSuggestion | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM web_categorization_suggestions WHERE suggestion_id = ?",
                (suggestion_id,),
            ).fetchone()
        return self._web_suggestion_from_row(row)

    def fetch_pending_web_suggestion(
        self,
        *,
        source_domain: str,
        transaction_key: str,
        suggestion_fingerprint: str,
    ) -> WebCategorizationSuggestion | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM web_categorization_suggestions
                WHERE source_domain = ?
                  AND transaction_key = ?
                  AND suggestion_fingerprint = ?
                ORDER BY suggestion_id DESC
                LIMIT 1
                """,
                (source_domain, transaction_key, suggestion_fingerprint),
            ).fetchone()
        return self._web_suggestion_from_row(row)

    def list_web_suggestions(
        self,
        *,
        source_domain: str | None = None,
        batch_reference: str | None = None,
        review_status: str | None = None,
    ) -> tuple[WebCategorizationSuggestion, ...]:
        query = "SELECT * FROM web_categorization_suggestions WHERE 1=1"
        params: list[object] = []
        if source_domain is not None:
            query += " AND source_domain = ?"
            params.append(source_domain)
        if batch_reference is not None:
            query += " AND batch_reference = ?"
            params.append(batch_reference)
        if review_status is not None:
            query += " AND review_status = ?"
            params.append(review_status)
        query += " ORDER BY CASE review_status WHEN 'pending' THEN 0 WHEN 'validated' THEN 1 ELSE 2 END, suggestion_id"
        with self._connection() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()
        return tuple(self._web_suggestion_from_row(row) for row in rows if row is not None)

    def has_rejected_web_suggestion(self, *, lookup_key: str, suggestion_fingerprint: str) -> bool:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT 1
                FROM web_categorization_suggestions
                WHERE lookup_key = ?
                  AND suggestion_fingerprint = ?
                  AND review_status = 'rejected'
                LIMIT 1
                """,
                (lookup_key, suggestion_fingerprint),
            ).fetchone()
        return row is not None

    def upsert_web_suggestion(self, payload: dict[str, object]) -> int:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO web_categorization_suggestions (
                    source_domain,
                    transaction_key,
                    batch_reference,
                    description,
                    raw_description,
                    normalized_description,
                    amount,
                    row_type,
                    payment_type,
                    current_category,
                    current_subcategory,
                    current_category_source,
                    current_confidence,
                    lookup_key,
                    suggested_merchant,
                    suggested_category,
                    suggested_subcategory,
                    confidence_score,
                    confidence_reason,
                    evidence_summary,
                    source_provider,
                    suggestion_fingerprint,
                    review_status,
                    review_decision,
                    review_note
                ) VALUES (
                    :source_domain,
                    :transaction_key,
                    :batch_reference,
                    :description,
                    :raw_description,
                    :normalized_description,
                    :amount,
                    :row_type,
                    :payment_type,
                    :current_category,
                    :current_subcategory,
                    :current_category_source,
                    :current_confidence,
                    :lookup_key,
                    :suggested_merchant,
                    :suggested_category,
                    :suggested_subcategory,
                    :confidence_score,
                    :confidence_reason,
                    :evidence_summary,
                    :source_provider,
                    :suggestion_fingerprint,
                    :review_status,
                    :review_decision,
                    :review_note
                )
                ON CONFLICT(source_domain, transaction_key, suggestion_fingerprint) DO UPDATE SET
                    batch_reference = excluded.batch_reference,
                    description = excluded.description,
                    raw_description = excluded.raw_description,
                    normalized_description = excluded.normalized_description,
                    amount = excluded.amount,
                    row_type = excluded.row_type,
                    payment_type = excluded.payment_type,
                    current_category = excluded.current_category,
                    current_subcategory = excluded.current_subcategory,
                    current_category_source = excluded.current_category_source,
                    current_confidence = excluded.current_confidence,
                    lookup_key = excluded.lookup_key,
                    suggested_merchant = excluded.suggested_merchant,
                    suggested_category = excluded.suggested_category,
                    suggested_subcategory = excluded.suggested_subcategory,
                    confidence_score = excluded.confidence_score,
                    confidence_reason = excluded.confidence_reason,
                    evidence_summary = excluded.evidence_summary,
                    source_provider = excluded.source_provider
                """,
                payload,
            )
            row = connection.execute(
                """
                SELECT suggestion_id
                FROM web_categorization_suggestions
                WHERE source_domain = ?
                  AND transaction_key = ?
                  AND suggestion_fingerprint = ?
                """,
                (
                    payload["source_domain"],
                    payload["transaction_key"],
                    payload["suggestion_fingerprint"],
                ),
            ).fetchone()
        if row is None:
            raise RuntimeError("Failed to persist web categorization suggestion.")
        return int(row["suggestion_id"])

    def review_web_suggestion(
        self,
        *,
        suggestion_id: int,
        review_status: str,
        review_decision: str,
        review_note: str,
    ) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE web_categorization_suggestions
                SET
                    review_status = ?,
                    review_decision = ?,
                    review_note = ?,
                    reviewed_at = CURRENT_TIMESTAMP
                WHERE suggestion_id = ?
                """,
                (review_status, review_decision, review_note, suggestion_id),
            )

    def has_exact_merchant_rule(
        self,
        *,
        canonical_merchant: str,
        category: str,
        subcategory: str,
        payment_type: str,
    ) -> bool:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT 1
                FROM category_rules r
                JOIN category_rule_conditions c
                    ON c.rule_id = r.rule_id
                WHERE r.is_active = 1
                  AND r.category = ?
                  AND r.subcategory = ?
                  AND LOWER(c.field_name) = 'canonical_merchant'
                  AND LOWER(c.operator) = 'equals'
                  AND LOWER(c.value_text) = LOWER(?)
                  AND (r.payment_type IS NULL OR r.payment_type = '' OR r.payment_type = ?)
                LIMIT 1
                """,
                (category, subcategory, canonical_merchant, payment_type),
            ).fetchone()
        return row is not None

    def _web_suggestion_from_row(self, row: sqlite3.Row | None) -> WebCategorizationSuggestion | None:
        if row is None:
            return None
        return WebCategorizationSuggestion(
            suggestion_id=int(row["suggestion_id"]),
            source_domain=str(row["source_domain"]),
            transaction_key=str(row["transaction_key"]),
            batch_reference=str(row["batch_reference"] or ""),
            description=str(row["description"] or ""),
            raw_description=str(row["raw_description"] or ""),
            normalized_description=str(row["normalized_description"] or ""),
            amount=Decimal(str(row["amount"] or "0.00")),
            row_type=str(row["row_type"] or ""),
            payment_type=str(row["payment_type"] or ""),
            current_category=str(row["current_category"] or ""),
            current_subcategory=str(row["current_subcategory"] or ""),
            current_category_source=str(row["current_category_source"] or ""),
            current_confidence=Decimal(str(row["current_confidence"] or "0.00")),
            lookup_key=str(row["lookup_key"] or ""),
            suggested_merchant=str(row["suggested_merchant"] or ""),
            suggested_category=str(row["suggested_category"] or ""),
            suggested_subcategory=str(row["suggested_subcategory"] or ""),
            confidence_score=Decimal(str(row["confidence_score"] or "0.00")),
            confidence_reason=str(row["confidence_reason"] or ""),
            evidence_summary=str(row["evidence_summary"] or ""),
            source_provider=str(row["source_provider"] or ""),
            review_status=str(row["review_status"] or "pending"),
            review_decision=str(row["review_decision"] or ""),
            review_note=str(row["review_note"] or ""),
            created_at=row["created_at"],
            reviewed_at=row["reviewed_at"],
        )
