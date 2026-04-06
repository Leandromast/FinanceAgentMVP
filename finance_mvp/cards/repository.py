from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class CardLedgerRepository:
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
                CREATE TABLE IF NOT EXISTS card_accounts (
                    card_account_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_key TEXT NOT NULL UNIQUE,
                    issuer_name TEXT NOT NULL,
                    card_account_identifier TEXT,
                    account_number TEXT,
                    account_holder TEXT,
                    card_product TEXT,
                    currency TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS card_statements (
                    card_statement_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    statement_key TEXT NOT NULL UNIQUE,
                    card_account_id INTEGER NOT NULL,
                    issuer_name TEXT NOT NULL,
                    source_format TEXT NOT NULL,
                    period_key TEXT NOT NULL,
                    statement_period_start TEXT,
                    statement_period_end TEXT,
                    statement_date TEXT,
                    due_date TEXT,
                    debit_date TEXT,
                    account_holder TEXT,
                    account_number TEXT,
                    card_account_identifier TEXT,
                    card_product TEXT,
                    currency TEXT,
                    previous_balance TEXT,
                    payment_amount TEXT,
                    new_transactions_total TEXT,
                    statement_total_amount TEXT,
                    source_csv_path TEXT NOT NULL,
                    source_pdf_path TEXT NOT NULL,
                    row_count INTEGER NOT NULL DEFAULT 0,
                    inserted_transaction_count INTEGER NOT NULL DEFAULT 0,
                    duplicate_transaction_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(card_account_id) REFERENCES card_accounts(card_account_id)
                );

                CREATE TABLE IF NOT EXISTS card_import_runs (
                    card_import_run_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    statement_key TEXT NOT NULL,
                    card_statement_id INTEGER NOT NULL,
                    issuer_name TEXT NOT NULL,
                    source_csv_path TEXT NOT NULL,
                    source_pdf_path TEXT NOT NULL,
                    processing_status TEXT NOT NULL,
                    duplicate_status TEXT NOT NULL,
                    row_count INTEGER NOT NULL DEFAULT 0,
                    inserted_transaction_count INTEGER NOT NULL DEFAULT 0,
                    duplicate_transaction_count INTEGER NOT NULL DEFAULT 0,
                    overlap_summary_json TEXT NOT NULL DEFAULT '{}',
                    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(card_statement_id) REFERENCES card_statements(card_statement_id)
                );

                CREATE TABLE IF NOT EXISTS card_transactions (
                    card_transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    card_account_id INTEGER NOT NULL,
                    first_seen_statement_id INTEGER NOT NULL,
                    fingerprint TEXT NOT NULL,
                    core_fingerprint TEXT NOT NULL,
                    occurrence_index INTEGER NOT NULL DEFAULT 1,
                    source_row_number INTEGER NOT NULL,
                    issuer_name TEXT NOT NULL,
                    source_format TEXT NOT NULL,
                    account_number TEXT,
                    card_account_identifier TEXT,
                    card_product TEXT,
                    cardholder_name TEXT,
                    card_number_mask TEXT,
                    purchase_date TEXT,
                    booking_date TEXT,
                    description TEXT NOT NULL,
                    raw_description TEXT NOT NULL,
                    merchant TEXT,
                    amount TEXT NOT NULL,
                    signed_amount TEXT NOT NULL,
                    currency TEXT,
                    original_currency TEXT,
                    original_amount TEXT,
                    exchange_rate TEXT,
                    debit_credit_indicator TEXT,
                    status TEXT,
                    sector TEXT,
                    merchant_category TEXT,
                    registered_category TEXT,
                    row_type TEXT NOT NULL,
                    source_csv_path TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(card_account_id, fingerprint),
                    FOREIGN KEY(card_account_id) REFERENCES card_accounts(card_account_id),
                    FOREIGN KEY(first_seen_statement_id) REFERENCES card_statements(card_statement_id)
                );

                CREATE TABLE IF NOT EXISTS card_transaction_links (
                    card_transaction_link_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    card_import_run_id INTEGER NOT NULL,
                    source_row_number INTEGER NOT NULL,
                    fingerprint TEXT NOT NULL,
                    card_transaction_id INTEGER,
                    link_status TEXT NOT NULL,
                    duplicate_reason TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(card_import_run_id, source_row_number),
                    FOREIGN KEY(card_import_run_id) REFERENCES card_import_runs(card_import_run_id) ON DELETE CASCADE,
                    FOREIGN KEY(card_transaction_id) REFERENCES card_transactions(card_transaction_id)
                );
                """
            )

    def upsert_account(
        self,
        *,
        account_key: str,
        issuer_name: str,
        card_account_identifier: str | None,
        account_number: str | None,
        account_holder: str | None,
        card_product: str | None,
        currency: str | None,
    ):
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO card_accounts (
                    account_key, issuer_name, card_account_identifier, account_number, account_holder, card_product, currency
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_key) DO UPDATE SET
                    issuer_name = excluded.issuer_name,
                    card_account_identifier = COALESCE(excluded.card_account_identifier, card_accounts.card_account_identifier),
                    account_number = COALESCE(excluded.account_number, card_accounts.account_number),
                    account_holder = COALESCE(excluded.account_holder, card_accounts.account_holder),
                    card_product = COALESCE(excluded.card_product, card_accounts.card_product),
                    currency = COALESCE(excluded.currency, card_accounts.currency),
                    updated_at = CURRENT_TIMESTAMP
                """,
                (account_key, issuer_name, card_account_identifier, account_number, account_holder, card_product, currency),
            )
            return connection.execute(
                "SELECT * FROM card_accounts WHERE account_key = ?",
                (account_key,),
            ).fetchone()

    def fetch_statement_by_key(self, statement_key: str):
        with self.connection() as connection:
            return connection.execute(
                "SELECT * FROM card_statements WHERE statement_key = ?",
                (statement_key,),
            ).fetchone()

    def upsert_statement(
        self,
        *,
        statement_key: str,
        card_account_id: int,
        issuer_name: str,
        source_format: str,
        period_key: str,
        statement_period_start: str | None,
        statement_period_end: str | None,
        statement_date: str | None,
        due_date: str | None,
        debit_date: str | None,
        account_holder: str | None,
        account_number: str | None,
        card_account_identifier: str | None,
        card_product: str | None,
        currency: str | None,
        previous_balance: str | None,
        payment_amount: str | None,
        new_transactions_total: str | None,
        statement_total_amount: str | None,
        source_csv_path: str,
        source_pdf_path: str,
        row_count: int,
        inserted_transaction_count: int,
        duplicate_transaction_count: int,
    ) -> int:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO card_statements (
                    statement_key, card_account_id, issuer_name, source_format, period_key,
                    statement_period_start, statement_period_end, statement_date, due_date, debit_date,
                    account_holder, account_number, card_account_identifier, card_product, currency,
                    previous_balance, payment_amount, new_transactions_total, statement_total_amount,
                    source_csv_path, source_pdf_path, row_count, inserted_transaction_count, duplicate_transaction_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(statement_key) DO UPDATE SET
                    card_account_id = excluded.card_account_id,
                    issuer_name = excluded.issuer_name,
                    source_format = excluded.source_format,
                    statement_period_start = COALESCE(excluded.statement_period_start, card_statements.statement_period_start),
                    statement_period_end = COALESCE(excluded.statement_period_end, card_statements.statement_period_end),
                    statement_date = COALESCE(excluded.statement_date, card_statements.statement_date),
                    due_date = COALESCE(excluded.due_date, card_statements.due_date),
                    debit_date = COALESCE(excluded.debit_date, card_statements.debit_date),
                    account_holder = COALESCE(excluded.account_holder, card_statements.account_holder),
                    account_number = COALESCE(excluded.account_number, card_statements.account_number),
                    card_account_identifier = COALESCE(excluded.card_account_identifier, card_statements.card_account_identifier),
                    card_product = COALESCE(excluded.card_product, card_statements.card_product),
                    currency = COALESCE(excluded.currency, card_statements.currency),
                    previous_balance = COALESCE(excluded.previous_balance, card_statements.previous_balance),
                    payment_amount = COALESCE(excluded.payment_amount, card_statements.payment_amount),
                    new_transactions_total = COALESCE(excluded.new_transactions_total, card_statements.new_transactions_total),
                    statement_total_amount = COALESCE(excluded.statement_total_amount, card_statements.statement_total_amount),
                    source_csv_path = excluded.source_csv_path,
                    source_pdf_path = excluded.source_pdf_path,
                    row_count = excluded.row_count,
                    inserted_transaction_count = excluded.inserted_transaction_count,
                    duplicate_transaction_count = excluded.duplicate_transaction_count,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    statement_key,
                    card_account_id,
                    issuer_name,
                    source_format,
                    period_key,
                    statement_period_start,
                    statement_period_end,
                    statement_date,
                    due_date,
                    debit_date,
                    account_holder,
                    account_number,
                    card_account_identifier,
                    card_product,
                    currency,
                    previous_balance,
                    payment_amount,
                    new_transactions_total,
                    statement_total_amount,
                    source_csv_path,
                    source_pdf_path,
                    row_count,
                    inserted_transaction_count,
                    duplicate_transaction_count,
                ),
            )
            row = connection.execute(
                "SELECT card_statement_id FROM card_statements WHERE statement_key = ?",
                (statement_key,),
            ).fetchone()
        return int(row["card_statement_id"])

    def create_import_run(
        self,
        *,
        statement_key: str,
        card_statement_id: int,
        issuer_name: str,
        source_csv_path: str,
        source_pdf_path: str,
        processing_status: str,
        duplicate_status: str,
        row_count: int,
        inserted_transaction_count: int,
        duplicate_transaction_count: int,
        overlap_summary: dict[str, object],
    ) -> int:
        with self.connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO card_import_runs (
                    statement_key, card_statement_id, issuer_name, source_csv_path, source_pdf_path,
                    processing_status, duplicate_status, row_count, inserted_transaction_count,
                    duplicate_transaction_count, overlap_summary_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    statement_key,
                    card_statement_id,
                    issuer_name,
                    source_csv_path,
                    source_pdf_path,
                    processing_status,
                    duplicate_status,
                    row_count,
                    inserted_transaction_count,
                    duplicate_transaction_count,
                    json.dumps(overlap_summary),
                ),
            )
        return int(cursor.lastrowid)

    def update_import_run(
        self,
        *,
        card_import_run_id: int,
        processing_status: str,
        duplicate_status: str,
        inserted_transaction_count: int,
        duplicate_transaction_count: int,
        overlap_summary: dict[str, object],
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                UPDATE card_import_runs
                SET
                    processing_status = ?,
                    duplicate_status = ?,
                    inserted_transaction_count = ?,
                    duplicate_transaction_count = ?,
                    overlap_summary_json = ?
                WHERE card_import_run_id = ?
                """,
                (
                    processing_status,
                    duplicate_status,
                    inserted_transaction_count,
                    duplicate_transaction_count,
                    json.dumps(overlap_summary),
                    card_import_run_id,
                ),
            )

    def fetch_fingerprint(self, card_account_id: int, fingerprint: str):
        with self.connection() as connection:
            return connection.execute(
                """
                SELECT *
                FROM card_transactions
                WHERE card_account_id = ? AND fingerprint = ?
                """,
                (card_account_id, fingerprint),
            ).fetchone()

    def upsert_transaction(
        self,
        *,
        card_account_id: int,
        first_seen_statement_id: int,
        fingerprint: str,
        core_fingerprint: str,
        occurrence_index: int,
        source_row_number: int,
        issuer_name: str,
        source_format: str,
        account_number: str | None,
        card_account_identifier: str | None,
        card_product: str | None,
        cardholder_name: str | None,
        card_number_mask: str | None,
        purchase_date: str | None,
        booking_date: str | None,
        description: str,
        raw_description: str,
        merchant: str | None,
        amount: str,
        signed_amount: str,
        currency: str | None,
        original_currency: str | None,
        original_amount: str | None,
        exchange_rate: str | None,
        debit_credit_indicator: str | None,
        status: str | None,
        sector: str | None,
        merchant_category: str | None,
        registered_category: str | None,
        row_type: str,
        source_csv_path: str,
    ) -> int:
        with self.connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO card_transactions (
                    card_account_id, first_seen_statement_id, fingerprint, core_fingerprint, occurrence_index,
                    source_row_number, issuer_name, source_format, account_number, card_account_identifier,
                    card_product, cardholder_name, card_number_mask, purchase_date, booking_date, description,
                    raw_description, merchant, amount, signed_amount, currency, original_currency, original_amount,
                    exchange_rate, debit_credit_indicator, status, sector, merchant_category, registered_category,
                    row_type, source_csv_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    card_account_id,
                    first_seen_statement_id,
                    fingerprint,
                    core_fingerprint,
                    occurrence_index,
                    source_row_number,
                    issuer_name,
                    source_format,
                    account_number,
                    card_account_identifier,
                    card_product,
                    cardholder_name,
                    card_number_mask,
                    purchase_date,
                    booking_date,
                    description,
                    raw_description,
                    merchant,
                    amount,
                    signed_amount,
                    currency,
                    original_currency,
                    original_amount,
                    exchange_rate,
                    debit_credit_indicator,
                    status,
                    sector,
                    merchant_category,
                    registered_category,
                    row_type,
                    source_csv_path,
                ),
            )
        return int(cursor.lastrowid)

    def upsert_transaction_link(
        self,
        *,
        card_import_run_id: int,
        source_row_number: int,
        fingerprint: str,
        card_transaction_id: int | None,
        link_status: str,
        duplicate_reason: str | None,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO card_transaction_links (
                    card_import_run_id, source_row_number, fingerprint, card_transaction_id, link_status, duplicate_reason
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(card_import_run_id, source_row_number) DO UPDATE SET
                    fingerprint = excluded.fingerprint,
                    card_transaction_id = excluded.card_transaction_id,
                    link_status = excluded.link_status,
                    duplicate_reason = excluded.duplicate_reason,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    card_import_run_id,
                    source_row_number,
                    fingerprint,
                    card_transaction_id,
                    link_status,
                    duplicate_reason,
                ),
            )

    def summarize_import_run(self, card_import_run_id: int) -> tuple[int, int]:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT
                    SUM(CASE WHEN link_status = 'inserted' THEN 1 ELSE 0 END) AS inserted_count,
                    SUM(CASE WHEN link_status = 'duplicate' THEN 1 ELSE 0 END) AS duplicate_count
                FROM card_transaction_links
                WHERE card_import_run_id = ?
                """,
                (card_import_run_id,),
            ).fetchone()
        if row is None:
            return (0, 0)
        return (int(row["inserted_count"] or 0), int(row["duplicate_count"] or 0))

    def count_transactions(self) -> int:
        with self.connection() as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM card_transactions").fetchone()
        return int(row["count"] or 0)

    def list_import_runs(self):
        with self.connection() as connection:
            return connection.execute(
                """
                SELECT r.*, s.card_account_id, s.statement_total_amount, s.statement_period_start, s.statement_period_end
                FROM card_import_runs r
                JOIN card_statements s ON s.card_statement_id = r.card_statement_id
                ORDER BY r.imported_at, r.card_import_run_id
                """
            ).fetchall()
