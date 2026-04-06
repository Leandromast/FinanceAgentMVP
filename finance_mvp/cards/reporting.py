from __future__ import annotations

import csv
import json
from pathlib import Path

from finance_mvp.cards.models import CardProcessingResult


def write_card_processing_outputs(result: CardProcessingResult) -> None:
    output_dir = result.output_directory
    output_dir.mkdir(parents=True, exist_ok=True)
    _write_normalized_transactions(output_dir / "normalized_card_transactions.csv", result)
    _write_statement_report(output_dir / "card_statement_report.json", result)
    _write_audit_summary(output_dir / "card_audit_summary.txt", result)
    _write_document_comparison(output_dir / "card_document_comparison.json", result)
    _write_overlap_report(output_dir / "card_import_overlap_report.json", result)
    if result.categorization_result is not None:
        _write_categorized_transactions(output_dir / "categorized_card_transactions.csv", result)
        _write_categorization_report(output_dir / "card_categorization_report.json", result)


def _write_normalized_transactions(path: Path, result: CardProcessingResult) -> None:
    rows = [row.to_dict() for row in result.transactions]
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _write_statement_report(path: Path, result: CardProcessingResult) -> None:
    row_type_counts: dict[str, int] = {}
    issuer_counts: dict[str, int] = {}
    cardholder_counts: dict[str, int] = {}
    for row in result.transactions:
        row_type_counts[row.row_type] = row_type_counts.get(row.row_type, 0) + 1
        issuer_counts[row.issuer_name] = issuer_counts.get(row.issuer_name, 0) + 1
        if row.cardholder_name:
            cardholder_counts[row.cardholder_name] = cardholder_counts.get(row.cardholder_name, 0) + 1
    payload = {
        "statement": result.statement.statement_key,
        "metadata": result.metadata.to_dict(),
        "pdf_audit": result.pdf_audit.to_dict(),
        "document_comparison": result.document_comparison.to_dict(),
        "import_result": result.import_result.to_dict(),
        "summary": {
            "transaction_count": len(result.transactions),
            "row_type_counts": row_type_counts,
            "issuer_counts": issuer_counts,
            "cardholder_counts": cardholder_counts,
        },
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _write_audit_summary(path: Path, result: CardProcessingResult) -> None:
    row_type_counts: dict[str, int] = {}
    for row in result.transactions:
        row_type_counts[row.row_type] = row_type_counts.get(row.row_type, 0) + 1
    lines = [
        f"Statement: {result.statement.statement_key}",
        f"CSV: {result.statement.csv_path}",
        f"PDF: {result.statement.pdf_path}",
        f"Issuer: {result.metadata.issuer_name}",
        f"Statement period: {result.metadata.statement_period_start or 'N/A'} to {result.metadata.statement_period_end or 'N/A'}",
        f"Statement date: {result.metadata.statement_date or 'N/A'}",
        f"Due date: {result.metadata.due_date or result.metadata.debit_date or 'N/A'}",
        f"Account holder: {result.metadata.account_holder or 'N/A'}",
        f"Account identifier: {result.metadata.card_account_identifier or result.metadata.account_number or 'N/A'}",
        f"Card product: {result.metadata.card_product or 'N/A'}",
        f"Currency: {result.metadata.currency or 'N/A'}",
        f"CSV rows: {len(result.transactions)}",
        f"Inserted transactions: {result.import_result.inserted_transactions}",
        f"Duplicate transactions: {result.import_result.duplicate_transactions}",
        f"Duplicate status: {result.import_result.duplicate_status}",
        "",
        "Row type counts:",
    ]
    for row_type in sorted(row_type_counts):
        lines.append(f"  {row_type}: {row_type_counts[row_type]}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_document_comparison(path: Path, result: CardProcessingResult) -> None:
    path.write_text(json.dumps(result.document_comparison.to_dict(), indent=2), encoding="utf-8")


def _write_overlap_report(path: Path, result: CardProcessingResult) -> None:
    path.write_text(json.dumps(result.import_result.to_dict(), indent=2), encoding="utf-8")


def _write_categorized_transactions(path: Path, result: CardProcessingResult) -> None:
    categorization = result.categorization_result
    if categorization is None or not categorization.assignments:
        path.write_text("", encoding="utf-8")
        return
    rows = [assignment.to_dict() for assignment in categorization.assignments]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _write_categorization_report(path: Path, result: CardProcessingResult) -> None:
    categorization = result.categorization_result
    if categorization is None:
        path.write_text("{}", encoding="utf-8")
        return
    uncategorized_counts: dict[str, int] = {}
    for assignment in categorization.assignments:
        if assignment.eligible_for_categorization and assignment.category == "Other" and assignment.subcategory == "Uncategorized":
            label = assignment.canonical_merchant or assignment.description
            uncategorized_counts[label] = uncategorized_counts.get(label, 0) + 1
    payload = {
        "statement": result.statement.statement_key,
        "database_path": categorization.database_path.as_posix(),
        "summary": {
            "total_rows": len(categorization.assignments),
            "eligible_rows": categorization.eligible_row_count(),
            "excluded_rows": categorization.excluded_row_count(),
            "uncategorized_rows": categorization.uncategorized_row_count(),
            "source_counts": categorization.source_summary_counts(),
        },
        "top_uncategorized": [
            {"description": description, "count": count}
            for description, count in sorted(uncategorized_counts.items(), key=lambda item: (-item[1], item[0]))[:10]
        ],
        "rows": [assignment.to_dict() for assignment in categorization.assignments],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
