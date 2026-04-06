from __future__ import annotations

import csv
import json
from pathlib import Path

from finance_mvp.domain.models import AuditSummary, ProcessingResult
from finance_mvp.historical.service import (
    export_monthly_financial_view,
    list_financial_semantics,
    list_monthly_account_summaries,
)
from finance_mvp.recurrence.service import build_recurrence_analysis
from finance_mvp.reporting.recurrence import (
    write_recurrence_candidates_csv,
    write_recurrence_candidates_json,
    write_recurrence_expected_comparison_csv,
    write_recurrence_expected_comparison_markdown,
)
from finance_mvp.reporting.validation_workbook import export_financial_validation_workbook


def write_processing_outputs(result: ProcessingResult) -> None:
    output_dir = result.output_directory
    output_dir.mkdir(parents=True, exist_ok=True)
    _write_normalized_transactions(output_dir / "normalized_transactions.csv", result)
    _write_reconciliation_report(output_dir / "reconciliation_report.json", result)
    _write_anomalies(output_dir / "anomalies.csv", result)
    _write_audit_summary(output_dir / "audit_summary.txt", result.audit_summary)
    _write_document_comparison(output_dir / "document_comparison.json", result)
    _write_categorized_transactions(output_dir / "categorized_transactions.csv", result)
    _write_categorization_rules_export(output_dir / "categorization_rules_export.json", result)
    _write_merchant_aliases_export(output_dir / "merchant_aliases_export.json", result)
    _write_historical_import_report(output_dir / "historical_import_report.json", result)
    _write_import_overlap_report(output_dir / "import_overlap_report.json", result)
    _write_financial_semantics_report(output_dir / "financial_semantics_report.json", result)
    _write_monthly_summary(output_dir / "monthly_summary.json", result)
    _write_monthly_financial_view(output_dir / "monthly_financial_view.json", result)
    _write_monthly_category_summary(output_dir / "monthly_category_summary.csv", result)
    _write_recurrence_outputs(output_dir, result)
    _write_financial_validation_report(output_dir / "financial_validation_report.xlsx", result)


def _write_normalized_transactions(path: Path, result: ProcessingResult) -> None:
    rows = [row.to_dict() for row in result.reconciliation_rows]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _write_reconciliation_report(path: Path, result: ProcessingResult) -> None:
    payload = {
        "batch_date": result.batch.batch_date,
        "summary": {
            "transaction_count": len(result.transactions),
            "anomaly_count": len(result.anomalies),
            "reconciliation_failures": sum(
                1 for row in result.reconciliation_rows if row.reconciliation_status == "mismatch"
            ),
        },
        "rows": [row.to_dict() for row in result.reconciliation_rows],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _write_anomalies(path: Path, result: ProcessingResult) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["category", "severity", "source_row_number", "transaction_number", "message"]
        )
        writer.writeheader()
        writer.writerows(anomaly.to_dict() for anomaly in result.anomalies)


def _write_audit_summary(path: Path, summary: AuditSummary) -> None:
    path.write_text("\n".join(summary.to_lines()) + "\n", encoding="utf-8")


def _write_document_comparison(path: Path, result: ProcessingResult) -> None:
    path.write_text(json.dumps(result.document_comparison.to_dict(), indent=2), encoding="utf-8")


def _write_categorized_transactions(path: Path, result: ProcessingResult) -> None:
    categorization = result.categorization_result
    if categorization is None or categorization.skipped or not categorization.assignments:
        path.write_text("", encoding="utf-8")
        return
    rows = [assignment.to_dict() for assignment in categorization.assignments]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _write_categorization_rules_export(path: Path, result: ProcessingResult) -> None:
    categorization = result.categorization_result
    if categorization is None:
        path.write_text("[]", encoding="utf-8")
        return
    database_path = categorization.database_path
    if not database_path.exists():
        path.write_text("[]", encoding="utf-8")
        return
    from finance_mvp.categorization.repository import CategorizationRepository

    repository = CategorizationRepository(database_path)
    payload = [
        {
            "rule_id": rule.rule_id,
            "priority": rule.priority,
            "category": rule.category,
            "subcategory": rule.subcategory,
            "match_type": rule.match_type,
            "pattern": rule.pattern,
            "payment_type": rule.payment_type,
            "amount_min": None if rule.amount_min is None else f"{rule.amount_min:.2f}",
            "amount_max": None if rule.amount_max is None else f"{rule.amount_max:.2f}",
            "recurring_only": rule.recurring_only,
            "confidence": f"{rule.confidence:.2f}",
            "is_active": rule.is_active,
            "source": rule.source,
            "conditions": [
                {
                    "field_name": condition.field_name,
                    "operator": condition.operator,
                    "value": condition.value,
                    "value_min": None if condition.value_min is None else f"{condition.value_min:.2f}",
                    "value_max": None if condition.value_max is None else f"{condition.value_max:.2f}",
                }
                for condition in rule.conditions
            ],
        }
        for rule in repository.fetch_rules()
    ]
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _write_merchant_aliases_export(path: Path, result: ProcessingResult) -> None:
    categorization = result.categorization_result
    if categorization is None:
        path.write_text("[]", encoding="utf-8")
        return
    import sqlite3

    database_path = categorization.database_path
    if not database_path.exists():
        path.write_text("[]", encoding="utf-8")
        return
    connection = sqlite3.connect(database_path)
    try:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT alias, canonical_merchant, payment_type, updated_at FROM merchant_aliases ORDER BY alias"
        ).fetchall()
    finally:
        connection.close()
    payload = [dict(row) for row in rows]
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _write_historical_import_report(path: Path, result: ProcessingResult) -> None:
    historical_result = result.historical_import_result
    if historical_result is None:
        path.write_text("{}", encoding="utf-8")
        return
    path.write_text(json.dumps(historical_result.to_dict(), indent=2), encoding="utf-8")


def _write_import_overlap_report(path: Path, result: ProcessingResult) -> None:
    historical_result = result.historical_import_result
    if historical_result is None:
        path.write_text("{}", encoding="utf-8")
        return
    payload = historical_result.overlap_summary.to_dict()
    payload["batch_date"] = historical_result.batch_date
    payload["account"] = historical_result.account.display_name
    payload["processing_status"] = historical_result.processing_status
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _write_financial_semantics_report(path: Path, result: ProcessingResult) -> None:
    historical_result = result.historical_import_result
    if historical_result is None:
        path.write_text("{}", encoding="utf-8")
        return
    bank_root = result.output_directory.parent.parent
    rows = list_financial_semantics(bank_root, account_id=historical_result.account.account_id)
    role_counts: dict[str, int] = {}
    for row in rows:
        role = str(row["financial_role"])
        role_counts[role] = role_counts.get(role, 0) + 1
    payload = {
        "account": historical_result.account.display_name,
        "account_id": historical_result.account.account_id,
        "row_count": len(rows),
        "financial_role_counts": role_counts,
        "rows": list(rows),
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _write_monthly_summary(path: Path, result: ProcessingResult) -> None:
    historical_result = result.historical_import_result
    if historical_result is None:
        path.write_text("[]", encoding="utf-8")
        return
    bank_root = result.output_directory.parent.parent
    summaries = list_monthly_account_summaries(bank_root, account_id=historical_result.account.account_id)
    path.write_text(json.dumps(list(summaries), indent=2), encoding="utf-8")


def _write_monthly_financial_view(path: Path, result: ProcessingResult) -> None:
    historical_result = result.historical_import_result
    if historical_result is None:
        path.write_text('{"fields": [], "rows": []}', encoding="utf-8")
        return
    bank_root = result.output_directory.parent.parent
    export_monthly_financial_view(
        bank_root,
        path,
        account_id=historical_result.account.account_id,
    )


def _write_monthly_category_summary(path: Path, result: ProcessingResult) -> None:
    historical_result = result.historical_import_result
    if historical_result is None:
        path.write_text("", encoding="utf-8")
        return
    bank_root = result.output_directory.parent.parent
    summaries = list_monthly_account_summaries(bank_root, account_id=historical_result.account.account_id)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["month", "account", "category", "amount"])
        writer.writeheader()
        for summary in summaries:
            for item in summary["top_categories"]:
                writer.writerow(
                    {
                        "month": summary["month"],
                        "account": summary["account_display"],
                        "category": item["category"],
                        "amount": item["amount"],
                    }
                )


def _write_recurrence_outputs(output_dir: Path, result: ProcessingResult) -> None:
    historical_result = result.historical_import_result
    if historical_result is None:
        return
    bank_root = result.output_directory.parent.parent
    analysis = build_recurrence_analysis(bank_root, account_id=historical_result.account.account_id)
    write_recurrence_candidates_json(output_dir / "recurrence_candidates.json", analysis)
    write_recurrence_candidates_csv(output_dir / "recurrence_candidates.csv", analysis)
    write_recurrence_expected_comparison_csv(output_dir / "recurrence_expected_comparison.csv", analysis)
    write_recurrence_expected_comparison_markdown(output_dir / "recurrence_expected_comparison.md", analysis)


def _write_financial_validation_report(path: Path, result: ProcessingResult) -> None:
    historical_result = result.historical_import_result
    if historical_result is None:
        return
    bank_root = result.output_directory.parent.parent
    export_financial_validation_workbook(
        bank_root,
        path,
        account_id=historical_result.account.account_id,
    )
