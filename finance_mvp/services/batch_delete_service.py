from __future__ import annotations

import json
import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from finance_mvp.historical.service import refresh_historical_account_views, refresh_import_batch_summary


CARD_DELETE_NOT_SUPPORTED_MESSAGE = "Card statement deletion is not yet supported safely in v1."


@dataclass(frozen=True)
class BatchDeletePreview:
    source_system: str
    identifier: str
    persisted_id: int | None
    imported_row_count: int
    affected_row_count: int
    active_canonical_rows_affected: int
    canonical_rows_removed: int
    canonical_rows_rehomed: int
    duplicate_link_rows_affected: int
    semantic_review_rows_removed: int
    suggestion_rows_removed: int
    category_assignment_rows_removed: int
    output_paths: tuple[str, ...]
    raw_csv_path: str
    raw_pdf_path: str
    note: str
    can_delete: bool = True
    block_reason: str = ""

    def to_text(self) -> str:
        lines = [
            f"Source: {self.source_system}",
            f"Batch ID: {self.identifier}",
            f"Imported row count: {self.imported_row_count}",
            f"Affected row count: {self.affected_row_count}",
            f"Active/canonical rows affected: {self.active_canonical_rows_affected}",
            f"Rows removed: {self.canonical_rows_removed}",
            f"Rows rehomed: {self.canonical_rows_rehomed}",
            f"Duplicate/link rows affected: {self.duplicate_link_rows_affected}",
            f"Semantic review state removed: {self.semantic_review_rows_removed}",
            f"Suggestion rows removed: {self.suggestion_rows_removed}",
            f"Category assignments removed: {self.category_assignment_rows_removed}",
            f"Generated outputs removed: {', '.join(self.output_paths) if self.output_paths else 'none'}",
            f"Raw CSV remains on disk: {self.raw_csv_path or '-'}",
            f"Raw PDF remains on disk: {self.raw_pdf_path or '-'}",
        ]
        if self.note:
            lines.append(f"Note: {self.note}")
        if not self.can_delete and self.block_reason:
            lines.append(f"Delete blocked: {self.block_reason}")
        return "\n".join(lines)


@dataclass(frozen=True)
class BatchDeleteResult:
    source_system: str
    identifier: str
    imported_row_count: int
    canonical_rows_removed: int
    canonical_rows_rehomed: int
    duplicate_link_rows_affected: int
    semantic_review_rows_removed: int
    suggestion_rows_removed: int
    category_assignment_rows_removed: int
    removed_output_paths: tuple[str, ...]


class BatchDeleteService:
    def __init__(self, project_root: Path, *, bank_root: Path, cards_root: Path) -> None:
        self.project_root = Path(project_root)
        self.bank_root = Path(bank_root)
        self.cards_root = Path(cards_root)
        self.audit_path = self.project_root / "audit.sqlite3"

    def list_bank_delete_targets(self) -> tuple[str, ...]:
        database_path = self.bank_root / "categorization.sqlite3"
        if not database_path.exists():
            return ()
        connection = _connect(database_path)
        try:
            rows = connection.execute(
                """
                SELECT batch_date
                FROM import_batches
                ORDER BY batch_date DESC, import_batch_id DESC
                """
            ).fetchall()
        finally:
            connection.close()
        return tuple(str(row["batch_date"]) for row in rows)

    def preview(self, source_system: str, identifier: str) -> BatchDeletePreview:
        if source_system == "bank":
            return self._preview_bank_batch(identifier)
        if source_system == "card":
            return BatchDeletePreview(
                source_system="card",
                identifier=identifier,
                persisted_id=None,
                imported_row_count=0,
                affected_row_count=0,
                active_canonical_rows_affected=0,
                canonical_rows_removed=0,
                canonical_rows_rehomed=0,
                duplicate_link_rows_affected=0,
                semantic_review_rows_removed=0,
                suggestion_rows_removed=0,
                category_assignment_rows_removed=0,
                output_paths=(),
                raw_csv_path="",
                raw_pdf_path="",
                note=CARD_DELETE_NOT_SUPPORTED_MESSAGE,
                can_delete=False,
                block_reason=CARD_DELETE_NOT_SUPPORTED_MESSAGE,
            )
        raise ValueError(f"Unsupported source system for delete preview: {source_system}")

    def delete(self, source_system: str, identifier: str) -> BatchDeleteResult:
        preview = self.preview(source_system, identifier)
        if not preview.can_delete:
            raise ValueError(preview.block_reason or f"Delete blocked for {identifier}")
        if source_system != "bank":
            raise ValueError(f"Unsupported source system for delete: {source_system}")
        return self._delete_bank_batch(preview)

    def _preview_bank_batch(self, batch_date: str) -> BatchDeletePreview:
        database_path = self.bank_root / "categorization.sqlite3"
        if not database_path.exists():
            raise ValueError("No bank historical database exists yet.")
        connection = _connect(database_path)
        try:
            batch = connection.execute(
                "SELECT * FROM import_batches WHERE batch_date = ? ORDER BY import_batch_id DESC LIMIT 1",
                (batch_date,),
            ).fetchone()
            if batch is None:
                raise ValueError(f"Unknown imported bank batch: {batch_date}")
            batch_id = int(batch["import_batch_id"])
            rows = connection.execute(
                """
                SELECT
                    h.historical_transaction_id,
                    h.record_status,
                    h.categorization_transaction_key,
                    EXISTS(
                        SELECT 1
                        FROM batch_transaction_links l
                        WHERE l.historical_transaction_id = h.historical_transaction_id
                          AND l.import_batch_id <> ?
                    ) AS has_other_links
                FROM historical_transactions h
                WHERE h.first_seen_batch_id = ?
                ORDER BY h.historical_transaction_id
                """,
                (batch_id, batch_id),
            ).fetchall()
            imported_row_count = int(batch["row_count"] or 0)
            active_rows = [row for row in rows if str(row["record_status"] or "active") == "active"]
            rehomed_rows = [row for row in active_rows if bool(row["has_other_links"])]
            removed_rows = [row for row in active_rows if not bool(row["has_other_links"])]
            duplicate_link_rows_affected = int(
                connection.execute(
                    """
                    SELECT COUNT(*) AS count
                    FROM batch_transaction_links
                    WHERE import_batch_id = ?
                      AND link_status = 'duplicate'
                    """,
                    (batch_id,),
                ).fetchone()["count"]
            )
            semantic_review_rows_removed = int(
                connection.execute(
                    """
                    SELECT COUNT(*) AS count
                    FROM semantic_review_state
                    WHERE transaction_id IN (
                        SELECT historical_transaction_id
                        FROM historical_transactions
                        WHERE first_seen_batch_id = ?
                          AND record_status = 'active'
                          AND NOT EXISTS (
                              SELECT 1
                              FROM batch_transaction_links l
                              WHERE l.historical_transaction_id = historical_transactions.historical_transaction_id
                                AND l.import_batch_id <> ?
                          )
                    )
                    """,
                    (batch_id, batch_id),
                ).fetchone()["count"]
            )
            suggestion_rows_removed = int(
                connection.execute(
                    "SELECT COUNT(*) AS count FROM web_categorization_suggestions WHERE batch_reference = ?",
                    (batch_date,),
                ).fetchone()["count"]
            )
            category_assignment_rows_removed = sum(
                1 for row in removed_rows if str(row["categorization_transaction_key"] or "").strip()
            )
            output_paths = _existing_output_paths((self.bank_root / "output" / batch_date,))
        finally:
            connection.close()
        return BatchDeletePreview(
            source_system="bank",
            identifier=batch_date,
            persisted_id=batch_id,
            imported_row_count=imported_row_count,
            affected_row_count=imported_row_count,
            active_canonical_rows_affected=len(active_rows),
            canonical_rows_removed=len(removed_rows),
            canonical_rows_rehomed=len(rehomed_rows),
            duplicate_link_rows_affected=duplicate_link_rows_affected,
            semantic_review_rows_removed=semantic_review_rows_removed,
            suggestion_rows_removed=suggestion_rows_removed,
            category_assignment_rows_removed=category_assignment_rows_removed,
            output_paths=output_paths,
            raw_csv_path=str(batch["csv_path"] or ""),
            raw_pdf_path=str(batch["pdf_path"] or ""),
            note=(
                "Raw bank CSV/PDF files are not deleted. "
                "Active canonical rows with other linked batches are rehomed; bank-owned rows without another owner are removed."
            ),
        )

    def _delete_bank_batch(self, preview: BatchDeletePreview) -> BatchDeleteResult:
        if preview.persisted_id is None:
            raise ValueError(f"Missing persisted batch id for {preview.identifier}")
        database_path = self.bank_root / "categorization.sqlite3"
        connection = _connect(database_path)
        removed_output_paths = _existing_output_paths((self.bank_root / "output" / preview.identifier,))
        suggestion_rows_removed = 0
        category_assignment_rows_removed = 0
        semantic_review_rows_removed = 0
        canonical_rows_removed = 0
        canonical_rows_rehomed = 0
        replacement_batch_ids: set[int] = set()
        try:
            batch = connection.execute(
                "SELECT * FROM import_batches WHERE import_batch_id = ?",
                (preview.persisted_id,),
            ).fetchone()
            if batch is None:
                raise ValueError(f"Bank batch already removed: {preview.identifier}")
            batch_id = int(batch["import_batch_id"])
            account_id = int(batch["account_id"])
            rows = connection.execute(
                """
                SELECT *
                FROM historical_transactions
                WHERE first_seen_batch_id = ?
                ORDER BY historical_transaction_id
                """,
                (batch_id,),
            ).fetchall()

            for row in rows:
                historical_transaction_id = int(row["historical_transaction_id"])
                categorization_key = str(row["categorization_transaction_key"] or "").strip()
                replacement = connection.execute(
                    """
                    SELECT
                        l.batch_transaction_link_id,
                        l.import_batch_id,
                        b.batch_date
                    FROM batch_transaction_links l
                    JOIN import_batches b ON b.import_batch_id = l.import_batch_id
                    WHERE l.historical_transaction_id = ?
                      AND l.import_batch_id <> ?
                    ORDER BY b.batch_date, l.import_batch_id, l.source_row_number, l.batch_transaction_link_id
                    LIMIT 1
                    """,
                    (historical_transaction_id, batch_id),
                ).fetchone()

                if str(row["record_status"] or "active") == "active" and replacement is not None:
                    connection.execute(
                        """
                        UPDATE historical_transactions
                        SET
                            first_seen_batch_id = ?,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE historical_transaction_id = ?
                        """,
                        (int(replacement["import_batch_id"]), historical_transaction_id),
                    )
                    connection.execute(
                        """
                        UPDATE batch_transaction_links
                        SET
                            link_status = 'inserted',
                            duplicate_reason = NULL,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE batch_transaction_link_id = ?
                        """,
                        (int(replacement["batch_transaction_link_id"]),),
                    )
                    if categorization_key:
                        connection.execute(
                            """
                            UPDATE web_categorization_suggestions
                            SET batch_reference = ?
                            WHERE transaction_key = ?
                            """,
                            (str(replacement["batch_date"]), categorization_key),
                        )
                    replacement_batch_ids.add(int(replacement["import_batch_id"]))
                    canonical_rows_rehomed += 1
                    continue

                if categorization_key:
                    category_assignment_rows_removed += _execute_delete(
                        connection,
                        "DELETE FROM category_assignments WHERE transaction_key = ?",
                        (categorization_key,),
                    )
                    suggestion_rows_removed += _execute_delete(
                        connection,
                        "DELETE FROM web_categorization_suggestions WHERE transaction_key = ?",
                        (categorization_key,),
                    )
                _execute_delete(
                    connection,
                    """
                    DELETE FROM historical_transaction_repairs
                    WHERE canonical_historical_transaction_id = ?
                       OR duplicate_historical_transaction_id = ?
                    """,
                    (historical_transaction_id, historical_transaction_id),
                )
                _execute_delete(
                    connection,
                    "DELETE FROM transaction_fingerprints WHERE historical_transaction_id = ?",
                    (historical_transaction_id,),
                )
                _execute_delete(
                    connection,
                    """
                    DELETE FROM batch_transaction_links
                    WHERE import_batch_id = ?
                      AND historical_transaction_id = ?
                    """,
                    (batch_id, historical_transaction_id),
                )
                semantic_review_rows_removed += _execute_delete(
                    connection,
                    "DELETE FROM semantic_review_state WHERE transaction_id = ?",
                    (historical_transaction_id,),
                )
                _execute_delete(
                    connection,
                    "DELETE FROM semantic_review_events WHERE transaction_id = ?",
                    (historical_transaction_id,),
                )
                canonical_rows_removed += _execute_delete(
                    connection,
                    "DELETE FROM historical_transactions WHERE historical_transaction_id = ?",
                    (historical_transaction_id,),
                )
                _delete_audit_record_keys(self.audit_path, (f"bank:{historical_transaction_id}",))

            _execute_delete(
                connection,
                "DELETE FROM batch_transaction_links WHERE import_batch_id = ?",
                (batch_id,),
            )
            suggestion_rows_removed += _execute_delete(
                connection,
                "DELETE FROM web_categorization_suggestions WHERE batch_reference = ?",
                (preview.identifier,),
            )
            _execute_delete(
                connection,
                "DELETE FROM import_batches WHERE import_batch_id = ?",
                (batch_id,),
            )
            connection.commit()

            remaining_rows = connection.execute(
                "SELECT import_batch_id FROM import_batches WHERE account_id = ? ORDER BY import_batch_id",
                (account_id,),
            ).fetchall()
        finally:
            connection.close()

        remaining_batch_ids = tuple(int(row["import_batch_id"]) for row in remaining_rows)
        for current_batch_id in remaining_batch_ids:
            _remove_deleted_batch_from_bank_overlap(self.bank_root, current_batch_id, preview.identifier)
            refresh_import_batch_summary(self.bank_root, current_batch_id)
        refresh_historical_account_views(self.bank_root, account_id)
        _remove_output_paths(removed_output_paths)
        return BatchDeleteResult(
            source_system="bank",
            identifier=preview.identifier,
            imported_row_count=preview.imported_row_count,
            canonical_rows_removed=canonical_rows_removed,
            canonical_rows_rehomed=canonical_rows_rehomed,
            duplicate_link_rows_affected=preview.duplicate_link_rows_affected,
            semantic_review_rows_removed=semantic_review_rows_removed,
            suggestion_rows_removed=suggestion_rows_removed,
            category_assignment_rows_removed=category_assignment_rows_removed,
            removed_output_paths=removed_output_paths,
        )


def _connect(database_path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _execute_delete(connection: sqlite3.Connection, statement: str, parameters: tuple[object, ...]) -> int:
    cursor = connection.execute(statement, parameters)
    return int(cursor.rowcount or 0)


def _delete_audit_record_keys(audit_path: Path, record_keys: tuple[str, ...]) -> int:
    if not record_keys:
        return 0
    connection = _connect(audit_path)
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
        deleted = 0
        for key in record_keys:
            deleted += _execute_delete(
                connection,
                "DELETE FROM transaction_review_state WHERE record_key = ?",
                (key,),
            )
        connection.commit()
        return deleted
    finally:
        connection.close()


def _existing_output_paths(paths: tuple[Path, ...]) -> tuple[str, ...]:
    return tuple(path.as_posix() for path in paths if path.exists())


def _remove_output_paths(paths: tuple[str, ...]) -> None:
    for raw_path in paths:
        path = Path(raw_path)
        if not path.exists():
            continue
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()


def _remove_deleted_batch_from_bank_overlap(bank_root: Path, batch_id: int, deleted_batch_date: str) -> None:
    database_path = bank_root / "categorization.sqlite3"
    connection = _connect(database_path)
    try:
        row = connection.execute(
            "SELECT overlap_summary_json FROM import_batches WHERE import_batch_id = ?",
            (batch_id,),
        ).fetchone()
        if row is None:
            return
        payload = json.loads(str(row["overlap_summary_json"] or "{}"))
        overlapping = [item for item in payload.get("overlapping_batch_dates", []) if item != deleted_batch_date]
        payload["overlapping_batch_dates"] = overlapping
        payload["overlap_exists"] = bool(overlapping)
        connection.execute(
            "UPDATE import_batches SET overlap_summary_json = ? WHERE import_batch_id = ?",
            (json.dumps(payload), batch_id),
        )
        connection.commit()
    finally:
        connection.close()
