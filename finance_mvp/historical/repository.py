from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from finance_mvp.domain.models import FinancialSemanticsRecord, HistoricalAccount, MonthlyAccountSummary


class HistoricalLedgerRepository:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def connection(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self.connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    account_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_key TEXT NOT NULL UNIQUE,
                    identity_source TEXT NOT NULL,
                    iban TEXT,
                    account_number TEXT,
                    account_owner_marker TEXT,
                    currency TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS import_batches (
                    import_batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    batch_date TEXT NOT NULL,
                    csv_path TEXT NOT NULL,
                    pdf_path TEXT NOT NULL,
                    period_start TEXT,
                    period_end TEXT,
                    account_id INTEGER NOT NULL,
                    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    processing_status TEXT NOT NULL DEFAULT 'pending',
                    row_count INTEGER NOT NULL DEFAULT 0,
                    inserted_transaction_count INTEGER NOT NULL DEFAULT 0,
                    duplicate_transaction_count INTEGER NOT NULL DEFAULT 0,
                    overlap_warning INTEGER NOT NULL DEFAULT 0,
                    overlap_status TEXT NOT NULL DEFAULT 'not_checked',
                    overlap_summary_json TEXT NOT NULL DEFAULT '{}',
                    UNIQUE(batch_date, csv_path, pdf_path),
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id)
                );

                CREATE TABLE IF NOT EXISTS historical_transactions (
                    historical_transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    first_seen_batch_id INTEGER NOT NULL,
                    fingerprint TEXT NOT NULL,
                    categorization_transaction_key TEXT,
                    source_row_number INTEGER NOT NULL,
                    transaction_number TEXT,
                    booking_date TEXT,
                    value_date TEXT,
                    trade_date TEXT,
                    raw_description TEXT NOT NULL,
                    counterparty_guess TEXT NOT NULL DEFAULT '',
                    debit TEXT NOT NULL,
                    credit TEXT NOT NULL,
                    signed_amount TEXT NOT NULL,
                    running_balance TEXT,
                    row_type TEXT NOT NULL,
                    reconciliation_status TEXT NOT NULL,
                    reconciliation_difference TEXT,
                    excluded_from_analytics INTEGER NOT NULL DEFAULT 0,
                    canonical_merchant TEXT,
                    payment_type TEXT,
                    category TEXT,
                    subcategory TEXT,
                    category_confidence TEXT,
                    category_source TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(account_id, fingerprint),
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id),
                    FOREIGN KEY(first_seen_batch_id) REFERENCES import_batches(import_batch_id)
                );

                CREATE TABLE IF NOT EXISTS transaction_fingerprints (
                    fingerprint_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    fingerprint TEXT NOT NULL,
                    historical_transaction_id INTEGER NOT NULL,
                    fingerprint_version TEXT NOT NULL DEFAULT 'v1',
                    duplicate_reason TEXT NOT NULL DEFAULT 'fingerprint_match_existing_transaction',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(account_id, fingerprint),
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id),
                    FOREIGN KEY(historical_transaction_id) REFERENCES historical_transactions(historical_transaction_id)
                );

                CREATE TABLE IF NOT EXISTS batch_transaction_links (
                    batch_transaction_link_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    import_batch_id INTEGER NOT NULL,
                    source_row_number INTEGER NOT NULL,
                    transaction_number TEXT,
                    fingerprint TEXT NOT NULL,
                    historical_transaction_id INTEGER,
                    categorization_transaction_key TEXT,
                    link_status TEXT NOT NULL,
                    duplicate_reason TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(import_batch_id, source_row_number),
                    FOREIGN KEY(import_batch_id) REFERENCES import_batches(import_batch_id) ON DELETE CASCADE,
                    FOREIGN KEY(historical_transaction_id) REFERENCES historical_transactions(historical_transaction_id)
                );

                CREATE TABLE IF NOT EXISTS historical_transaction_repairs (
                    repair_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    canonical_historical_transaction_id INTEGER NOT NULL,
                    duplicate_historical_transaction_id INTEGER NOT NULL,
                    repaired_batch_id INTEGER,
                    fingerprint TEXT NOT NULL,
                    fingerprint_version TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(duplicate_historical_transaction_id, fingerprint, fingerprint_version, reason),
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id),
                    FOREIGN KEY(canonical_historical_transaction_id) REFERENCES historical_transactions(historical_transaction_id),
                    FOREIGN KEY(duplicate_historical_transaction_id) REFERENCES historical_transactions(historical_transaction_id),
                    FOREIGN KEY(repaired_batch_id) REFERENCES import_batches(import_batch_id)
                );

                CREATE TABLE IF NOT EXISTS transaction_financial_semantics (
                    historical_transaction_id INTEGER PRIMARY KEY,
                    account_id INTEGER NOT NULL,
                    financial_role TEXT NOT NULL,
                    planning_role TEXT NOT NULL,
                    semantic_source TEXT NOT NULL,
                    semantic_reason TEXT NOT NULL,
                    semantic_detail TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id),
                    FOREIGN KEY(historical_transaction_id) REFERENCES historical_transactions(historical_transaction_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS transaction_financial_semantic_overrides (
                    historical_transaction_id INTEGER PRIMARY KEY,
                    account_id INTEGER NOT NULL,
                    financial_role TEXT NOT NULL,
                    semantic_source TEXT NOT NULL DEFAULT 'manual_override',
                    semantic_reason TEXT NOT NULL,
                    semantic_detail TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id),
                    FOREIGN KEY(historical_transaction_id) REFERENCES historical_transactions(historical_transaction_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS semantic_review_state (
                    transaction_id INTEGER PRIMARY KEY,
                    account_id INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    current_note TEXT NOT NULL DEFAULT '',
                    last_review_financial_role TEXT,
                    last_review_source TEXT NOT NULL DEFAULT '',
                    last_reviewed_at TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id),
                    FOREIGN KEY(transaction_id) REFERENCES historical_transactions(historical_transaction_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS semantic_review_events (
                    semantic_review_event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transaction_id INTEGER NOT NULL,
                    account_id INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    old_status TEXT,
                    new_status TEXT NOT NULL,
                    review_financial_role TEXT,
                    note TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id),
                    FOREIGN KEY(transaction_id) REFERENCES historical_transactions(historical_transaction_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS monthly_account_summary (
                    monthly_account_summary_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    month TEXT NOT NULL,
                    currency TEXT,
                    total_income TEXT NOT NULL,
                    total_expense TEXT NOT NULL,
                    total_transfers TEXT NOT NULL,
                    total_credit_card_payments TEXT NOT NULL,
                    total_investments TEXT NOT NULL,
                    total_fees TEXT NOT NULL,
                    total_taxes TEXT NOT NULL,
                    total_cash_withdrawals TEXT NOT NULL,
                    total_refunds TEXT NOT NULL DEFAULT '0.00',
                    net_operating_cashflow TEXT NOT NULL,
                    transaction_count INTEGER NOT NULL DEFAULT 0,
                    top_categories_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(account_id, month),
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_semantic_review_state_account_status
                ON semantic_review_state(account_id, status);

                CREATE INDEX IF NOT EXISTS idx_semantic_review_events_transaction_id
                ON semantic_review_events(transaction_id, created_at);
                """
            )
            self._ensure_column(
                connection,
                table_name="historical_transactions",
                column_name="record_status",
                definition="TEXT NOT NULL DEFAULT 'active'",
            )
            self._ensure_column(
                connection,
                table_name="historical_transactions",
                column_name="replacement_historical_transaction_id",
                definition="INTEGER",
            )
            self._ensure_column(
                connection,
                table_name="historical_transactions",
                column_name="invalidated_reason",
                definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="historical_transactions",
                column_name="invalidated_at",
                definition="TEXT",
            )
            self._backfill_semantic_review_workflow(connection)

    def _ensure_column(
        self,
        connection: sqlite3.Connection,
        *,
        table_name: str,
        column_name: str,
        definition: str,
    ) -> None:
        rows = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
        existing = {row["name"] for row in rows}
        if column_name in existing:
            return
        connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")

    def _backfill_semantic_review_workflow(self, connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            INSERT INTO semantic_review_state (
                transaction_id,
                account_id,
                status,
                current_note,
                last_review_financial_role,
                last_review_source,
                last_reviewed_at,
                created_at,
                updated_at
            )
            SELECT
                o.historical_transaction_id,
                o.account_id,
                'reviewed',
                '',
                o.financial_role,
                'override_backfill',
                COALESCE(o.updated_at, o.created_at, CURRENT_TIMESTAMP),
                COALESCE(o.created_at, CURRENT_TIMESTAMP),
                COALESCE(o.updated_at, o.created_at, CURRENT_TIMESTAMP)
            FROM transaction_financial_semantic_overrides o
            LEFT JOIN semantic_review_state s
                ON s.transaction_id = o.historical_transaction_id
            WHERE s.transaction_id IS NULL
            """
        )
        connection.execute(
            """
            INSERT INTO semantic_review_events (
                transaction_id,
                account_id,
                event_type,
                old_status,
                new_status,
                review_financial_role,
                note,
                source,
                created_at
            )
            SELECT
                s.transaction_id,
                s.account_id,
                'backfill_reviewed',
                NULL,
                s.status,
                s.last_review_financial_role,
                s.current_note,
                s.last_review_source,
                COALESCE(s.last_reviewed_at, s.updated_at, s.created_at, CURRENT_TIMESTAMP)
            FROM semantic_review_state s
            LEFT JOIN semantic_review_events e
                ON e.transaction_id = s.transaction_id
                AND e.event_type = 'backfill_reviewed'
            WHERE s.last_review_source = 'override_backfill'
              AND e.semantic_review_event_id IS NULL
            """
        )

    def fetch_account_by_key(self, account_key: str) -> HistoricalAccount | None:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT account_id, account_key, identity_source, iban, account_number, account_owner_marker, currency
                FROM accounts
                WHERE account_key = ?
                """,
                (account_key,),
            ).fetchone()
        return self._account_from_row(row)

    def fetch_account_by_id(self, account_id: int) -> HistoricalAccount | None:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT account_id, account_key, identity_source, iban, account_number, account_owner_marker, currency
                FROM accounts
                WHERE account_id = ?
                """,
                (account_id,),
            ).fetchone()
        return self._account_from_row(row)

    def upsert_account(
        self,
        *,
        account_key: str,
        identity_source: str,
        iban: str | None,
        account_number: str | None,
        account_owner_marker: str | None,
        currency: str | None,
    ) -> HistoricalAccount:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO accounts (
                    account_key, identity_source, iban, account_number, account_owner_marker, currency
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_key) DO UPDATE SET
                    identity_source = excluded.identity_source,
                    iban = COALESCE(excluded.iban, accounts.iban),
                    account_number = COALESCE(excluded.account_number, accounts.account_number),
                    account_owner_marker = COALESCE(excluded.account_owner_marker, accounts.account_owner_marker),
                    currency = COALESCE(excluded.currency, accounts.currency),
                    updated_at = CURRENT_TIMESTAMP
                """,
                (account_key, identity_source, iban, account_number, account_owner_marker, currency),
            )
            row = connection.execute(
                """
                SELECT account_id, account_key, identity_source, iban, account_number, account_owner_marker, currency
                FROM accounts
                WHERE account_key = ?
                """,
                (account_key,),
            ).fetchone()
        account = self._account_from_row(row)
        if account is None:
            raise RuntimeError("Failed to persist account.")
        return account

    def upsert_import_batch(
        self,
        *,
        batch_date: str,
        csv_path: str,
        pdf_path: str,
        period_start: str | None,
        period_end: str | None,
        account_id: int,
        processing_status: str,
        row_count: int,
        inserted_transaction_count: int,
        duplicate_transaction_count: int,
        overlap_warning: bool,
        overlap_status: str,
        overlap_summary: dict[str, object],
    ) -> tuple[int, str | None]:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO import_batches (
                    batch_date, csv_path, pdf_path, period_start, period_end, account_id, processing_status,
                    row_count, inserted_transaction_count, duplicate_transaction_count, overlap_warning,
                    overlap_status, overlap_summary_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(batch_date, csv_path, pdf_path) DO UPDATE SET
                    period_start = excluded.period_start,
                    period_end = excluded.period_end,
                    account_id = excluded.account_id,
                    processing_status = excluded.processing_status,
                    row_count = excluded.row_count,
                    inserted_transaction_count = excluded.inserted_transaction_count,
                    duplicate_transaction_count = excluded.duplicate_transaction_count,
                    overlap_warning = excluded.overlap_warning,
                    overlap_status = excluded.overlap_status,
                    overlap_summary_json = excluded.overlap_summary_json
                """,
                (
                    batch_date,
                    csv_path,
                    pdf_path,
                    period_start,
                    period_end,
                    account_id,
                    processing_status,
                    row_count,
                    inserted_transaction_count,
                    duplicate_transaction_count,
                    1 if overlap_warning else 0,
                    overlap_status,
                    json.dumps(overlap_summary),
                ),
            )
            row = connection.execute(
                """
                SELECT import_batch_id, imported_at
                FROM import_batches
                WHERE batch_date = ? AND csv_path = ? AND pdf_path = ?
                """,
                (batch_date, csv_path, pdf_path),
            ).fetchone()
        if row is None:
            raise RuntimeError("Failed to persist import batch.")
        return int(row["import_batch_id"]), row["imported_at"]

    def fetch_batch(self, *, batch_date: str, csv_path: str, pdf_path: str):
        with self.connection() as connection:
            return connection.execute(
                """
                SELECT *
                FROM import_batches
                WHERE batch_date = ? AND csv_path = ? AND pdf_path = ?
                """,
                (batch_date, csv_path, pdf_path),
            ).fetchone()

    def fetch_batch_links(self, import_batch_id: int) -> dict[int, sqlite3.Row]:
        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM batch_transaction_links
                WHERE import_batch_id = ?
                """,
                (import_batch_id,),
            ).fetchall()
        return {int(row["source_row_number"]): row for row in rows}

    def fetch_account_batches(self, account_id: int, *, exclude_batch_id: int | None = None) -> tuple[sqlite3.Row, ...]:
        query = """
            SELECT *
            FROM import_batches
            WHERE account_id = ?
        """
        params: list[object] = [account_id]
        if exclude_batch_id is not None:
            query += " AND import_batch_id <> ?"
            params.append(exclude_batch_id)
        query += " ORDER BY COALESCE(period_start, batch_date), batch_date"
        with self.connection() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()
        return tuple(rows)

    def fetch_fingerprint(
        self,
        account_id: int,
        fingerprint: str,
        *,
        preferred_versions: tuple[str, ...] = ("v2", "v1"),
    ):
        order_case = " ".join(
            f"WHEN ? THEN {index}" for index, _version in enumerate(preferred_versions)
        )
        params: list[object] = [account_id, fingerprint]
        params.extend(preferred_versions)
        with self.connection() as connection:
            return connection.execute(
                """
                SELECT
                    tf.fingerprint_id,
                    tf.account_id,
                    tf.fingerprint,
                    tf.historical_transaction_id,
                    tf.fingerprint_version,
                    tf.duplicate_reason
                FROM transaction_fingerprints tf
                JOIN historical_transactions h
                    ON h.historical_transaction_id = tf.historical_transaction_id
                WHERE tf.account_id = ? AND tf.fingerprint = ? AND h.record_status = 'active'
                ORDER BY CASE tf.fingerprint_version
                    """
                + order_case
                + """
                    ELSE 999
                END,
                tf.fingerprint_id
                LIMIT 1
                """,
                tuple(params),
            ).fetchone()

    def fetch_historical_transaction(self, historical_transaction_id: int):
        with self.connection() as connection:
            return connection.execute(
                "SELECT * FROM historical_transactions WHERE historical_transaction_id = ?",
                (historical_transaction_id,),
            ).fetchone()

    def fetch_historical_transaction_by_fingerprint(self, account_id: int, fingerprint: str):
        with self.connection() as connection:
            return connection.execute(
                """
                SELECT *
                FROM historical_transactions
                WHERE account_id = ? AND fingerprint = ?
                """,
                (account_id, fingerprint),
            ).fetchone()

    def list_account_historical_transactions(
        self,
        account_id: int,
        *,
        active_only: bool = True,
    ) -> tuple[sqlite3.Row, ...]:
        query = """
            SELECT h.*, b.batch_date AS first_seen_batch_date
            FROM historical_transactions h
            JOIN import_batches b ON b.import_batch_id = h.first_seen_batch_id
            WHERE h.account_id = ?
        """
        params: list[object] = [account_id]
        if active_only:
            query += " AND h.record_status = 'active'"
        query += " ORDER BY b.batch_date, h.first_seen_batch_id, h.historical_transaction_id"
        with self.connection() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()
        return tuple(rows)

    def list_transaction_financial_semantics(
        self,
        account_id: int,
    ) -> tuple[sqlite3.Row, ...]:
        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM transaction_financial_semantics
                WHERE account_id = ?
                ORDER BY historical_transaction_id
                """,
                (account_id,),
            ).fetchall()
        return tuple(rows)

    def list_transaction_financial_semantic_overrides(
        self,
        account_id: int,
    ) -> tuple[sqlite3.Row, ...]:
        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM transaction_financial_semantic_overrides
                WHERE account_id = ?
                ORDER BY historical_transaction_id
                """,
                (account_id,),
            ).fetchall()
        return tuple(rows)

    def fetch_semantic_review_state(self, transaction_id: int):
        with self.connection() as connection:
            return connection.execute(
                """
                SELECT *
                FROM semantic_review_state
                WHERE transaction_id = ?
                """,
                (transaction_id,),
            ).fetchone()

    def list_semantic_review_events(
        self,
        *,
        transaction_id: int | None = None,
        account_id: int | None = None,
    ) -> tuple[sqlite3.Row, ...]:
        query = """
            SELECT *
            FROM semantic_review_events
            WHERE 1 = 1
        """
        params: list[object] = []
        if transaction_id is not None:
            query += " AND transaction_id = ?"
            params.append(transaction_id)
        if account_id is not None:
            query += " AND account_id = ?"
            params.append(account_id)
        query += " ORDER BY semantic_review_event_id"
        with self.connection() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()
        return tuple(rows)

    def list_monthly_account_summaries(
        self,
        *,
        account_id: int | None = None,
    ) -> tuple[sqlite3.Row, ...]:
        query = """
            SELECT
                m.*,
                a.account_key,
                a.identity_source,
                a.iban,
                a.account_number,
                a.account_owner_marker
            FROM monthly_account_summary m
            JOIN accounts a ON a.account_id = m.account_id
        """
        params: list[object] = []
        if account_id is not None:
            query += " WHERE m.account_id = ?"
            params.append(account_id)
        query += " ORDER BY m.month DESC, m.account_id"
        with self.connection() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()
        return tuple(rows)

    def list_transaction_repairs(
        self,
        *,
        account_id: int | None = None,
        repaired_batch_id: int | None = None,
    ) -> tuple[sqlite3.Row, ...]:
        query = """
            SELECT *
            FROM historical_transaction_repairs
            WHERE 1 = 1
        """
        params: list[object] = []
        if account_id is not None:
            query += " AND account_id = ?"
            params.append(account_id)
        if repaired_batch_id is not None:
            query += " AND repaired_batch_id = ?"
            params.append(repaired_batch_id)
        query += " ORDER BY repair_id"
        with self.connection() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()
        return tuple(rows)

    def upsert_historical_transaction(
        self,
        *,
        account_id: int,
        historical_transaction_id: int | None,
        first_seen_batch_id: int,
        fingerprint: str,
        categorization_transaction_key: str | None,
        source_row_number: int,
        transaction_number: str | None,
        booking_date: str | None,
        value_date: str | None,
        trade_date: str | None,
        raw_description: str,
        counterparty_guess: str,
        debit: str,
        credit: str,
        signed_amount: str,
        running_balance: str | None,
        row_type: str,
        reconciliation_status: str,
        reconciliation_difference: str | None,
        excluded_from_analytics: bool,
        canonical_merchant: str | None,
        payment_type: str | None,
        category: str | None,
        subcategory: str | None,
        category_confidence: str | None,
        category_source: str | None,
    ) -> int:
        with self.connection() as connection:
            payload = (
                account_id,
                first_seen_batch_id,
                fingerprint,
                categorization_transaction_key,
                source_row_number,
                transaction_number,
                booking_date,
                value_date,
                trade_date,
                raw_description,
                counterparty_guess,
                debit,
                credit,
                signed_amount,
                running_balance,
                row_type,
                reconciliation_status,
                reconciliation_difference,
                1 if excluded_from_analytics else 0,
                canonical_merchant,
                payment_type,
                category,
                subcategory,
                category_confidence,
                category_source,
            )
            if historical_transaction_id is not None:
                connection.execute(
                    """
                    UPDATE historical_transactions
                    SET
                        fingerprint = ?,
                        categorization_transaction_key = ?,
                        source_row_number = ?,
                        transaction_number = COALESCE(?, transaction_number),
                        booking_date = ?,
                        value_date = ?,
                        trade_date = ?,
                        raw_description = ?,
                        counterparty_guess = ?,
                        debit = ?,
                        credit = ?,
                        signed_amount = ?,
                        running_balance = ?,
                        row_type = ?,
                        reconciliation_status = ?,
                        reconciliation_difference = ?,
                        excluded_from_analytics = ?,
                        canonical_merchant = ?,
                        payment_type = ?,
                        category = ?,
                        subcategory = ?,
                        category_confidence = ?,
                        category_source = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE historical_transaction_id = ? AND account_id = ?
                    """,
                    (
                        fingerprint,
                        categorization_transaction_key,
                        source_row_number,
                        transaction_number,
                        booking_date,
                        value_date,
                        trade_date,
                        raw_description,
                        counterparty_guess,
                        debit,
                        credit,
                        signed_amount,
                        running_balance,
                        row_type,
                        reconciliation_status,
                        reconciliation_difference,
                        1 if excluded_from_analytics else 0,
                        canonical_merchant,
                        payment_type,
                        category,
                        subcategory,
                        category_confidence,
                        category_source,
                        historical_transaction_id,
                        account_id,
                    ),
                )
                row = connection.execute(
                    """
                    SELECT historical_transaction_id
                    FROM historical_transactions
                    WHERE historical_transaction_id = ? AND account_id = ?
                    """,
                    (historical_transaction_id, account_id),
                ).fetchone()
            else:
                connection.execute(
                    """
                    INSERT INTO historical_transactions (
                        account_id, first_seen_batch_id, fingerprint, categorization_transaction_key, source_row_number,
                        transaction_number, booking_date, value_date, trade_date, raw_description, counterparty_guess,
                        debit, credit, signed_amount, running_balance, row_type, reconciliation_status,
                        reconciliation_difference, excluded_from_analytics, canonical_merchant, payment_type, category,
                        subcategory, category_confidence, category_source
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(account_id, fingerprint) DO UPDATE SET
                        categorization_transaction_key = excluded.categorization_transaction_key,
                        source_row_number = excluded.source_row_number,
                        transaction_number = COALESCE(excluded.transaction_number, historical_transactions.transaction_number),
                        booking_date = excluded.booking_date,
                        value_date = excluded.value_date,
                        trade_date = excluded.trade_date,
                        raw_description = excluded.raw_description,
                        counterparty_guess = excluded.counterparty_guess,
                        debit = excluded.debit,
                        credit = excluded.credit,
                        signed_amount = excluded.signed_amount,
                        running_balance = excluded.running_balance,
                        row_type = excluded.row_type,
                        reconciliation_status = excluded.reconciliation_status,
                        reconciliation_difference = excluded.reconciliation_difference,
                        excluded_from_analytics = excluded.excluded_from_analytics,
                        canonical_merchant = excluded.canonical_merchant,
                        payment_type = excluded.payment_type,
                        category = excluded.category,
                        subcategory = excluded.subcategory,
                        category_confidence = excluded.category_confidence,
                        category_source = excluded.category_source,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    payload,
                )
                row = connection.execute(
                    """
                    SELECT historical_transaction_id
                    FROM historical_transactions
                    WHERE account_id = ? AND fingerprint = ?
                    """,
                    (account_id, fingerprint),
                ).fetchone()
        if row is None:
            raise RuntimeError("Failed to persist historical transaction.")
        return int(row["historical_transaction_id"])

    def upsert_transaction_semantics(
        self,
        semantics: FinancialSemanticsRecord,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO transaction_financial_semantics (
                    historical_transaction_id,
                    account_id,
                    financial_role,
                    planning_role,
                    semantic_source,
                    semantic_reason,
                    semantic_detail
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(historical_transaction_id) DO UPDATE SET
                    account_id = excluded.account_id,
                    financial_role = excluded.financial_role,
                    planning_role = excluded.planning_role,
                    semantic_source = excluded.semantic_source,
                    semantic_reason = excluded.semantic_reason,
                    semantic_detail = excluded.semantic_detail,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    semantics.historical_transaction_id,
                    semantics.account_id,
                    semantics.financial_role,
                    semantics.planning_role,
                    semantics.semantic_source,
                    semantics.semantic_reason,
                    semantics.semantic_detail,
                ),
            )

    def upsert_transaction_semantic_override(
        self,
        *,
        historical_transaction_id: int,
        account_id: int,
        financial_role: str,
        semantic_source: str,
        semantic_reason: str,
        semantic_detail: str,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO transaction_financial_semantic_overrides (
                    historical_transaction_id,
                    account_id,
                    financial_role,
                    semantic_source,
                    semantic_reason,
                    semantic_detail
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(historical_transaction_id) DO UPDATE SET
                    account_id = excluded.account_id,
                    financial_role = excluded.financial_role,
                    semantic_source = excluded.semantic_source,
                    semantic_reason = excluded.semantic_reason,
                    semantic_detail = excluded.semantic_detail,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    historical_transaction_id,
                    account_id,
                    financial_role,
                    semantic_source,
                    semantic_reason,
                    semantic_detail,
                ),
            )

    def record_semantic_review(
        self,
        *,
        transaction_id: int,
        account_id: int,
        status: str,
        review_financial_role: str | None,
        note: str,
        source: str,
        event_type: str,
    ) -> dict[str, object]:
        normalized_role = None if review_financial_role is None else str(review_financial_role).strip() or None
        normalized_note = str(note or "").strip()
        normalized_source = str(source or "").strip()
        normalized_status = str(status or "").strip()
        normalized_event_type = str(event_type or "").strip()
        if not normalized_status:
            raise ValueError("Semantic review status must not be blank.")
        if not normalized_event_type:
            raise ValueError("Semantic review event_type must not be blank.")

        with self.connection() as connection:
            prior = connection.execute(
                """
                SELECT *
                FROM semantic_review_state
                WHERE transaction_id = ?
                """,
                (transaction_id,),
            ).fetchone()
            prior_status = None if prior is None else str(prior["status"] or "").strip() or None
            prior_role = None if prior is None else str(prior["last_review_financial_role"] or "").strip() or None
            prior_note = "" if prior is None else str(prior["current_note"] or "").strip()
            prior_source = "" if prior is None else str(prior["last_review_source"] or "").strip()
            if (
                prior_status == normalized_status
                and prior_role == normalized_role
                and prior_note == normalized_note
                and prior_source == normalized_source
            ):
                return {
                    "state_updated": False,
                    "event_recorded": False,
                    "old_status": prior_status,
                    "new_status": normalized_status,
                }

            timestamp_row = connection.execute("SELECT CURRENT_TIMESTAMP AS current_timestamp").fetchone()
            timestamp = str(timestamp_row["current_timestamp"])
            connection.execute(
                """
                INSERT INTO semantic_review_state (
                    transaction_id,
                    account_id,
                    status,
                    current_note,
                    last_review_financial_role,
                    last_review_source,
                    last_reviewed_at,
                    created_at,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(transaction_id) DO UPDATE SET
                    account_id = excluded.account_id,
                    status = excluded.status,
                    current_note = excluded.current_note,
                    last_review_financial_role = excluded.last_review_financial_role,
                    last_review_source = excluded.last_review_source,
                    last_reviewed_at = excluded.last_reviewed_at,
                    updated_at = excluded.updated_at
                """,
                (
                    transaction_id,
                    account_id,
                    normalized_status,
                    normalized_note,
                    normalized_role,
                    normalized_source,
                    timestamp,
                    timestamp,
                    timestamp,
                ),
            )
            connection.execute(
                """
                INSERT INTO semantic_review_events (
                    transaction_id,
                    account_id,
                    event_type,
                    old_status,
                    new_status,
                    review_financial_role,
                    note,
                    source,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    transaction_id,
                    account_id,
                    normalized_event_type,
                    prior_status,
                    normalized_status,
                    normalized_role,
                    normalized_note,
                    normalized_source,
                    timestamp,
                ),
            )
        return {
            "state_updated": True,
            "event_recorded": True,
            "old_status": prior_status,
            "new_status": normalized_status,
        }

    def replace_monthly_account_summaries(
        self,
        *,
        account_id: int,
        summaries: tuple[MonthlyAccountSummary, ...],
    ) -> None:
        with self.connection() as connection:
            connection.execute("DELETE FROM monthly_account_summary WHERE account_id = ?", (account_id,))
            for summary in summaries:
                connection.execute(
                    """
                    INSERT INTO monthly_account_summary (
                        account_id,
                        month,
                        currency,
                        total_income,
                        total_expense,
                        total_transfers,
                        total_credit_card_payments,
                        total_investments,
                        total_fees,
                        total_taxes,
                        total_cash_withdrawals,
                        total_refunds,
                        net_operating_cashflow,
                        transaction_count,
                        top_categories_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        summary.account_id,
                        summary.month,
                        summary.currency,
                        f"{summary.total_income:.2f}",
                        f"{summary.total_expense:.2f}",
                        f"{summary.total_transfers:.2f}",
                        f"{summary.total_credit_card_payments:.2f}",
                        f"{summary.total_investments:.2f}",
                        f"{summary.total_fees:.2f}",
                        f"{summary.total_taxes:.2f}",
                        f"{summary.total_cash_withdrawals:.2f}",
                        f"{summary.total_refunds:.2f}",
                        f"{summary.net_operating_cashflow:.2f}",
                        summary.transaction_count,
                        json.dumps(
                            [
                                {"category": category, "amount": f"{amount:.2f}"}
                                for category, amount in summary.top_categories
                            ]
                        ),
                    ),
                )

    def upsert_fingerprint(
        self,
        *,
        account_id: int,
        fingerprint: str,
        historical_transaction_id: int,
        duplicate_reason: str,
        fingerprint_version: str = "v1",
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO transaction_fingerprints (
                    account_id, fingerprint, historical_transaction_id, fingerprint_version, duplicate_reason
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(account_id, fingerprint) DO UPDATE SET
                    historical_transaction_id = excluded.historical_transaction_id,
                    fingerprint_version = excluded.fingerprint_version,
                    duplicate_reason = excluded.duplicate_reason
                """,
                (account_id, fingerprint, historical_transaction_id, fingerprint_version, duplicate_reason),
            )

    def upsert_batch_transaction_link(
        self,
        *,
        import_batch_id: int,
        source_row_number: int,
        transaction_number: str | None,
        fingerprint: str,
        historical_transaction_id: int | None,
        categorization_transaction_key: str | None,
        link_status: str,
        duplicate_reason: str | None,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO batch_transaction_links (
                    import_batch_id, source_row_number, transaction_number, fingerprint, historical_transaction_id,
                    categorization_transaction_key, link_status, duplicate_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(import_batch_id, source_row_number) DO UPDATE SET
                    transaction_number = excluded.transaction_number,
                    fingerprint = excluded.fingerprint,
                    historical_transaction_id = excluded.historical_transaction_id,
                    categorization_transaction_key = excluded.categorization_transaction_key,
                    link_status = excluded.link_status,
                    duplicate_reason = excluded.duplicate_reason,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    import_batch_id,
                    source_row_number,
                    transaction_number,
                    fingerprint,
                    historical_transaction_id,
                    categorization_transaction_key,
                    link_status,
                    duplicate_reason,
                ),
            )

    def count_historical_transactions(self, account_id: int, *, active_only: bool = True) -> int:
        query = "SELECT COUNT(*) AS count FROM historical_transactions WHERE account_id = ?"
        params: list[object] = [account_id]
        if active_only:
            query += " AND record_status = 'active'"
        with self.connection() as connection:
            row = connection.execute(query, tuple(params)).fetchone()
        return int(row["count"]) if row is not None else 0

    def count_fingerprint_rows(
        self,
        account_id: int,
        *,
        fingerprint_version: str | None = None,
    ) -> int:
        query = "SELECT COUNT(*) AS count FROM transaction_fingerprints WHERE account_id = ?"
        params: list[object] = [account_id]
        if fingerprint_version is not None:
            query += " AND fingerprint_version = ?"
            params.append(fingerprint_version)
        with self.connection() as connection:
            row = connection.execute(query, tuple(params)).fetchone()
        return int(row["count"]) if row is not None else 0

    def count_repair_rows(self, account_id: int) -> int:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM historical_transaction_repairs WHERE account_id = ?",
                (account_id,),
            ).fetchone()
        return int(row["count"]) if row is not None else 0

    def summarize_batch_links(self, import_batch_id: int) -> tuple[int, int]:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT
                    SUM(CASE WHEN link_status = 'inserted' THEN 1 ELSE 0 END) AS inserted_count,
                    SUM(CASE WHEN link_status = 'duplicate' THEN 1 ELSE 0 END) AS duplicate_count
                FROM batch_transaction_links
                WHERE import_batch_id = ?
                """,
                (import_batch_id,),
            ).fetchone()
        if row is None:
            return (0, 0)
        return (int(row["inserted_count"] or 0), int(row["duplicate_count"] or 0))

    def fetch_import_batch_by_id(self, import_batch_id: int):
        with self.connection() as connection:
            return connection.execute(
                "SELECT * FROM import_batches WHERE import_batch_id = ?",
                (import_batch_id,),
            ).fetchone()

    def update_import_batch_counts_and_status(
        self,
        *,
        import_batch_id: int,
        inserted_transaction_count: int,
        duplicate_transaction_count: int,
        overlap_warning: bool,
        overlap_status: str,
        overlap_summary: dict[str, object],
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                UPDATE import_batches
                SET
                    inserted_transaction_count = ?,
                    duplicate_transaction_count = ?,
                    overlap_warning = ?,
                    overlap_status = ?,
                    overlap_summary_json = ?
                WHERE import_batch_id = ?
                """,
                (
                    inserted_transaction_count,
                    duplicate_transaction_count,
                    1 if overlap_warning else 0,
                    overlap_status,
                    json.dumps(overlap_summary),
                    import_batch_id,
                ),
            )

    def reassign_fingerprints(
        self,
        *,
        from_historical_transaction_id: int,
        to_historical_transaction_id: int,
        duplicate_reason: str,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                UPDATE transaction_fingerprints
                SET
                    historical_transaction_id = ?,
                    duplicate_reason = ?
                WHERE historical_transaction_id = ?
                """,
                (to_historical_transaction_id, duplicate_reason, from_historical_transaction_id),
            )

    def update_batch_links_for_repaired_duplicate(
        self,
        *,
        duplicate_historical_transaction_id: int,
        canonical_historical_transaction_id: int,
        duplicate_reason: str,
    ) -> tuple[int, ...]:
        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT DISTINCT import_batch_id
                FROM batch_transaction_links
                WHERE historical_transaction_id = ?
                """,
                (duplicate_historical_transaction_id,),
            ).fetchall()
            connection.execute(
                """
                UPDATE batch_transaction_links
                SET
                    historical_transaction_id = ?,
                    link_status = 'duplicate',
                    duplicate_reason = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE historical_transaction_id = ?
                """,
                (
                    canonical_historical_transaction_id,
                    duplicate_reason,
                    duplicate_historical_transaction_id,
                ),
            )
        return tuple(int(row["import_batch_id"]) for row in rows)

    def invalidate_historical_transaction(
        self,
        *,
        historical_transaction_id: int,
        canonical_historical_transaction_id: int,
        reason: str,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                UPDATE historical_transactions
                SET
                    record_status = 'duplicate_invalidated',
                    replacement_historical_transaction_id = ?,
                    invalidated_reason = ?,
                    invalidated_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE historical_transaction_id = ? AND record_status <> 'duplicate_invalidated'
                """,
                (canonical_historical_transaction_id, reason, historical_transaction_id),
            )

    def record_duplicate_repair(
        self,
        *,
        account_id: int,
        canonical_historical_transaction_id: int,
        duplicate_historical_transaction_id: int,
        repaired_batch_id: int | None,
        fingerprint: str,
        fingerprint_version: str,
        reason: str,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO historical_transaction_repairs (
                    account_id,
                    canonical_historical_transaction_id,
                    duplicate_historical_transaction_id,
                    repaired_batch_id,
                    fingerprint,
                    fingerprint_version,
                    reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    account_id,
                    canonical_historical_transaction_id,
                    duplicate_historical_transaction_id,
                    repaired_batch_id,
                    fingerprint,
                    fingerprint_version,
                    reason,
                ),
            )

    def list_import_history(self) -> tuple[sqlite3.Row, ...]:
        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    b.import_batch_id,
                    b.batch_date,
                    b.csv_path,
                    b.pdf_path,
                    b.period_start,
                    b.period_end,
                    b.imported_at,
                    b.processing_status,
                    b.row_count,
                    b.inserted_transaction_count,
                    b.duplicate_transaction_count,
                    b.overlap_warning,
                    b.overlap_status,
                    a.account_id,
                    a.account_key,
                    a.identity_source,
                    a.iban,
                    a.account_number,
                    a.account_owner_marker,
                    a.currency
                FROM import_batches b
                JOIN accounts a ON a.account_id = b.account_id
                ORDER BY b.imported_at DESC, b.import_batch_id DESC
                """
            ).fetchall()
        return tuple(rows)

    @staticmethod
    def _account_from_row(row: sqlite3.Row | None) -> HistoricalAccount | None:
        if row is None:
            return None
        return HistoricalAccount(
            account_id=int(row["account_id"]),
            account_key=row["account_key"],
            identity_source=row["identity_source"],
            iban=row["iban"],
            account_number=row["account_number"],
            account_owner_marker=row["account_owner_marker"],
            currency=row["currency"],
        )
