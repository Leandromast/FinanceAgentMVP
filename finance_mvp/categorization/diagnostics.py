from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from finance_mvp.categorization.heuristics import build_recurring_rule_match, detect_recurring_merchants
from finance_mvp.categorization.merchant_normalizer import normalize_merchant
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.categorization.rule_engine import fallback_category_for_transaction, match_rule
from finance_mvp.categorization.services import build_enrichment_lookup_key, find_local_merchant_mapping
from finance_mvp.categorization.web_enrichment import (
    OptionalWebMerchantEnricher,
    SafeDuckDuckGoMerchantLookupProvider,
    build_default_web_enricher,
    describe_search_query_normalization,
)
from finance_mvp.domain.models import CategorizedTransaction, ProcessingResult, WebEnrichmentResult


_CATEGORY_SOURCES = (
    "manual_override",
    "local_rule",
    "merchant_mapping",
    "web_enrichment",
    "heuristic",
    "uncategorized",
)


def collect_categorization_diagnostics(bank_root: Path) -> dict[str, object]:
    database_path = bank_root / "categorization.sqlite3"
    diagnostics: dict[str, object] = {
        "database_path": str(database_path),
        "database_exists": database_path.exists(),
        "merchant_mapping_row_count": 0,
        "web_enrichment_cache_row_count": 0,
        "merchant_alias_row_count": 0,
        "category_assignment_row_count": 0,
        "uncategorized_row_count": 0,
        "category_source_counts": {source: 0 for source in _CATEGORY_SOURCES},
        "enrichment_status_counts": {},
        "provider_configuration": _describe_provider(build_default_web_enricher()),
    }
    if not database_path.exists():
        return diagnostics

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    try:
        diagnostics["merchant_mapping_row_count"] = _count_rows(connection, "merchant_category_mappings")
        diagnostics["web_enrichment_cache_row_count"] = _count_rows(connection, "merchant_enrichment_cache")
        diagnostics["merchant_alias_row_count"] = _count_rows(connection, "merchant_aliases")
        diagnostics["category_assignment_row_count"] = _count_rows(connection, "category_assignments")
        diagnostics["uncategorized_row_count"] = _count_category_source(connection, "uncategorized")
        diagnostics["category_source_counts"] = {
            source: _count_category_source(connection, source) for source in _CATEGORY_SOURCES
        }
        diagnostics["enrichment_status_counts"] = {
            row["enrichment_status"]: row["count"]
            for row in connection.execute(
                """
                SELECT enrichment_status, COUNT(*) AS count
                FROM category_assignments
                GROUP BY enrichment_status
                ORDER BY enrichment_status
                """
            ).fetchall()
        }
    finally:
        connection.close()
    return diagnostics


def generate_enrichment_debug_report(
    bank_root: Path,
    processing_result: ProcessingResult,
    transaction_key: str,
    *,
    web_enricher: OptionalWebMerchantEnricher | None = None,
    diagnostics_root: Path | None = None,
) -> dict[str, Any]:
    if processing_result.categorization_result is None:
        raise ValueError("Categorization must be available before running enrichment diagnostics.")

    assignment = _find_assignment(processing_result, transaction_key)
    transaction = _find_transaction(processing_result, assignment.source_row_number)
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    valid_categories = {(item.category, item.subcategory) for item in repository.fetch_categories()}
    rules = repository.fetch_rules()

    normalized_results = [normalize_merchant(item) for item in processing_result.transactions]
    recurring_merchants = detect_recurring_merchants(
        processing_result.transactions,
        tuple(item.canonical_merchant for item in normalized_results),
    )

    alias = repository.fetch_alias(transaction.raw_description)
    merchant_info = normalize_merchant(transaction)
    canonical_merchant = alias[0] if alias else merchant_info.canonical_merchant
    payment_type = alias[1] if alias and alias[1] else merchant_info.payment_type
    is_recurring_candidate = canonical_merchant in recurring_merchants
    current_assignment = repository.fetch_assignment(transaction_key)

    report: dict[str, Any] = {
        "transaction": {
            "transaction_identifier": transaction_key,
            "source_row_number": transaction.source_row_number,
            "transaction_number": transaction.transaction_number or "",
            "booking_date": transaction.booking_date.isoformat() if transaction.booking_date else "",
            "value_date": transaction.value_date.isoformat() if transaction.value_date else "",
            "raw_description": assignment.raw_description,
            "canonical_merchant": assignment.canonical_merchant,
            "payment_type": assignment.payment_type,
            "signed_amount": f"{assignment.signed_amount:.2f}",
            "current_category": assignment.category,
            "current_subcategory": assignment.subcategory,
            "current_category_source": assignment.category_source,
            "current_enrichment_status": assignment.enrichment_status,
            "current_enrichment_source": assignment.enrichment_source,
            "current_inferred_website": assignment.inferred_website,
            "current_inferred_business_type": assignment.inferred_business_type,
            "reconciliation_status": _find_reconciliation_status(processing_result, transaction.source_row_number),
            "reconciliation_difference": _find_reconciliation_difference(processing_result, transaction.source_row_number),
            "row_type": transaction.row_type,
            "running_balance": "" if transaction.running_balance is None else f"{transaction.running_balance:.2f}",
        },
        "eligibility_check": {
            "eligible": False,
            "reason": "",
            "alias_used": alias is not None,
            "canonical_merchant_used": canonical_merchant,
            "payment_type_used": payment_type,
            "is_recurring_candidate": is_recurring_candidate,
        },
        "lookup_input": {
            "lookup_key": "",
            "query_text": describe_search_query_normalization(transaction.raw_description)["query"],
            "canonical_merchant_value": canonical_merchant,
            "raw_description_value": transaction.raw_description,
            "normalization": describe_search_query_normalization(transaction.raw_description),
        },
        "cache_check": {
            "cache_key_generated": False,
            "cache_key": "",
            "cache_hit": False,
            "cached_result_exists": False,
            "cached_result": {},
        },
        "provider_execution": {
            "provider_configured": False,
            "provider_class_name": "",
            "provider_module_name": "",
            "network_lookup_attempted": False,
            "response_status": "",
            "exception_type": "",
            "exception_message": "",
            "failure_category": "",
            "provider_configuration": {},
        },
        "provider_output": {
            "raw_provider_result": {},
            "inferred_website": "",
            "inferred_business_type": "",
            "suggested_category": "",
            "suggested_subcategory": "",
            "suggestion_confidence": "",
            "valid_category_mapping": False,
        },
        "final_decision": {
            "decision": assignment.enrichment_status,
            "category_source_after_debug": assignment.category_source,
            "reason": "",
            "row_remained_uncategorized": assignment.category_source != "web_enrichment",
            "row_remained_uncategorized_reason": "",
        },
        "database_snapshot": {
            "database_path": str(repository.database_path),
            "existing_assignment": dict(current_assignment) if current_assignment is not None else None,
        },
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    if assignment.user_override:
        report["eligibility_check"]["reason"] = "Manual override already exists; web enrichment cannot override it."
        report["final_decision"]["decision"] = "not_applicable"
        report["final_decision"]["reason"] = "Categorization precedence stopped at manual_override."
        report["final_decision"]["row_remained_uncategorized_reason"] = (
            "Row already has a manual override, so web enrichment is not considered."
        )
        return _write_debug_report_files(bank_root, report, diagnostics_root)

    matched_rule = match_rule(transaction, canonical_merchant, payment_type, rules, is_recurring_candidate)
    if matched_rule is not None:
        report["eligibility_check"]["reason"] = (
            f"Local rule matched first: {matched_rule.name or f'rule_id={matched_rule.rule_id}'}."
        )
        report["final_decision"]["decision"] = "not_applicable"
        report["final_decision"]["reason"] = "Categorization precedence stopped at local_rule."
        report["final_decision"]["row_remained_uncategorized_reason"] = "A deterministic local rule already matched."
        return _write_debug_report_files(bank_root, report, diagnostics_root)

    merchant_mapping = repository.fetch_merchant_mapping(canonical_merchant)
    if merchant_mapping is not None and merchant_mapping.enabled:
        report["eligibility_check"]["reason"] = (
            f"Merchant mapping matched first: {merchant_mapping.canonical_merchant} -> "
            f"{merchant_mapping.default_category}/{merchant_mapping.default_subcategory or '-'}."
        )
        report["final_decision"]["decision"] = "not_applicable"
        report["final_decision"]["reason"] = "Categorization precedence stopped at merchant_mapping."
        report["final_decision"]["row_remained_uncategorized_reason"] = "A local merchant mapping already categorized the row."
        return _write_debug_report_files(bank_root, report, diagnostics_root)
    baseline_mapping = find_local_merchant_mapping(canonical_merchant)
    if baseline_mapping is not None:
        report["eligibility_check"]["reason"] = (
            f"Local baseline mapping matched first: {baseline_mapping.canonical_merchant} -> "
            f"{baseline_mapping.default_category}/{baseline_mapping.default_subcategory or '-'}."
        )
        report["final_decision"]["decision"] = "not_applicable"
        report["final_decision"]["reason"] = "Categorization precedence stopped at merchant_mapping."
        report["final_decision"]["row_remained_uncategorized_reason"] = (
            "A local baseline merchant mapping already categorized the row."
        )
        return _write_debug_report_files(bank_root, report, diagnostics_root)

    recurring_match = build_recurring_rule_match(
        transaction,
        canonical_merchant,
        {canonical_merchant} if is_recurring_candidate else set(),
    )
    if recurring_match is not None:
        category, subcategory, confidence, reason = recurring_match
        report["eligibility_check"]["reason"] = (
            f"Recurring heuristic matched before web enrichment: {category}/{subcategory or '-'} at {confidence:.2f}."
        )
        report["final_decision"]["decision"] = "not_applicable"
        report["final_decision"]["reason"] = reason
        report["final_decision"]["row_remained_uncategorized_reason"] = (
            "Recurring heuristic assigned the row before web enrichment eligibility was checked."
        )
        return _write_debug_report_files(bank_root, report, diagnostics_root)

    fallback_category, fallback_subcategory, fallback_confidence, fallback_source = fallback_category_for_transaction(
        transaction,
        payment_type,
    )
    report["eligibility_check"]["eligible"] = (
        fallback_source in {"heuristic", "uncategorized"} and fallback_confidence < Decimal("0.70")
    )
    report["eligibility_check"]["reason"] = (
        f"Fallback categorization produced {fallback_source} with confidence {fallback_confidence:.2f} "
        f"({fallback_category}/{fallback_subcategory or '-'})"
    )
    report["lookup_input"]["lookup_key"] = build_enrichment_lookup_key(transaction.raw_description, canonical_merchant)
    report["lookup_input"]["query_text"] = report["lookup_input"]["normalization"]["query"]
    report["cache_check"]["cache_key_generated"] = True
    report["cache_check"]["cache_key"] = report["lookup_input"]["lookup_key"]

    if not report["eligibility_check"]["eligible"]:
        report["final_decision"]["decision"] = "not_applicable"
        report["final_decision"]["reason"] = "Eligibility check blocked web enrichment."
        report["final_decision"]["row_remained_uncategorized_reason"] = (
            "Fallback category confidence was too high or the source was not eligible for web enrichment."
        )
        return _write_debug_report_files(bank_root, report, diagnostics_root)

    cached_enrichment = repository.fetch_web_enrichment(report["lookup_input"]["lookup_key"])
    if cached_enrichment is not None:
        report["cache_check"]["cache_hit"] = True
        report["cache_check"]["cached_result_exists"] = True
        report["cache_check"]["cached_result"] = _serialize_enrichment(cached_enrichment)
        report["provider_execution"]["provider_configured"] = True
        report["final_decision"]["decision"] = "web_enrichment"
        report["final_decision"]["reason"] = "Cached enrichment exists and would be reused before any live lookup."
        report["final_decision"]["row_remained_uncategorized"] = False
        report["provider_output"] = {
            "raw_provider_result": {"source": "cache"},
            "inferred_website": cached_enrichment.inferred_website,
            "inferred_business_type": cached_enrichment.inferred_business_type,
            "suggested_category": cached_enrichment.category,
            "suggested_subcategory": cached_enrichment.subcategory,
            "suggestion_confidence": f"{cached_enrichment.confidence:.2f}",
            "valid_category_mapping": _is_valid_enrichment(cached_enrichment, valid_categories),
        }
        return _write_debug_report_files(bank_root, report, diagnostics_root)

    enricher = web_enricher or build_default_web_enricher()
    provider_info = _describe_provider(enricher)
    report["provider_execution"].update(provider_info)
    if not provider_info["provider_configured"]:
        report["final_decision"]["decision"] = "not_attempted"
        report["final_decision"]["reason"] = "No live provider is configured."
        report["final_decision"]["row_remained_uncategorized_reason"] = "The row was eligible, but live enrichment is disabled or unavailable."
        return _write_debug_report_files(bank_root, report, diagnostics_root)

    provider_trace = _execute_provider_debug(enricher, report["lookup_input"]["lookup_key"], transaction.raw_description)
    report["provider_execution"]["network_lookup_attempted"] = provider_trace["network_lookup_attempted"]
    report["provider_execution"]["response_status"] = provider_trace["response_status"]
    report["provider_execution"]["exception_type"] = provider_trace["exception_type"]
    report["provider_execution"]["exception_message"] = provider_trace["exception_message"]
    report["provider_execution"]["failure_category"] = provider_trace["failure_category"]
    report["provider_output"]["raw_provider_result"] = provider_trace["raw_provider_result"]

    enrichment = provider_trace["enrichment"]
    if enrichment is not None:
        report["provider_output"]["inferred_website"] = enrichment.inferred_website
        report["provider_output"]["inferred_business_type"] = enrichment.inferred_business_type
        report["provider_output"]["suggested_category"] = enrichment.category
        report["provider_output"]["suggested_subcategory"] = enrichment.subcategory
        report["provider_output"]["suggestion_confidence"] = f"{enrichment.confidence:.2f}"
        report["provider_output"]["valid_category_mapping"] = _is_valid_enrichment(enrichment, valid_categories)

    if enrichment is not None and _is_valid_enrichment(enrichment, valid_categories):
        report["final_decision"]["decision"] = "web_enrichment"
        report["final_decision"]["reason"] = "Live provider returned a valid enrichment that maps to an existing category."
        report["final_decision"]["row_remained_uncategorized"] = False
        report["final_decision"]["row_remained_uncategorized_reason"] = ""
    else:
        report["final_decision"]["decision"] = "failed"
        report["final_decision"]["reason"] = provider_trace["reason"] or "Provider did not return a valid enrichment."
        report["final_decision"]["row_remained_uncategorized_reason"] = (
            "The row stayed on its fallback category because the live enrichment result was empty, invalid, or unmapped."
        )

    return _write_debug_report_files(bank_root, report, diagnostics_root)


def write_enrichment_failure_summary(
    bank_root: Path,
    *,
    diagnostics_root: Path | None = None,
    sample_limit: int = 8,
) -> dict[str, Any]:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    summary = collect_categorization_diagnostics(bank_root)
    connection = sqlite3.connect(repository.database_path)
    connection.row_factory = sqlite3.Row
    try:
        summary["top_failed_canonical_merchants"] = [
            dict(row)
            for row in connection.execute(
                """
                SELECT canonical_merchant, COUNT(*) AS count
                FROM category_assignments
                WHERE enrichment_status = 'failed'
                GROUP BY canonical_merchant
                ORDER BY count DESC, canonical_merchant
                LIMIT 10
                """
            ).fetchall()
        ]
        summary["top_failed_raw_descriptions"] = [
            dict(row)
            for row in connection.execute(
                """
                SELECT raw_description, COUNT(*) AS count
                FROM category_assignments
                WHERE enrichment_status = 'failed'
                GROUP BY raw_description
                ORDER BY count DESC, raw_description
                LIMIT 10
                """
            ).fetchall()
        ]
        summary["failed_row_count"] = _count_enrichment_status(connection, "failed")
        summary["not_attempted_row_count"] = _count_enrichment_status(connection, "not_attempted")
        summary["sample_failed_rows"] = [
            dict(row)
            for row in connection.execute(
                """
                SELECT transaction_key, source_row_number, canonical_merchant, raw_description, category, subcategory,
                       category_source, enrichment_status, enrichment_source
                FROM category_assignments
                WHERE enrichment_status = 'failed'
                ORDER BY source_row_number
                LIMIT ?
                """,
                (sample_limit,),
            ).fetchall()
        ]
    finally:
        connection.close()

    provider_info = _describe_provider(build_default_web_enricher())
    summary["provider_configured"] = provider_info["provider_configured"]
    summary["provider_class_name"] = provider_info["provider_class_name"]
    summary["provider_module_name"] = provider_info["provider_module_name"]
    summary["provider_configuration"] = provider_info.get("provider_configuration", {})

    diagnostics_dir = diagnostics_root or bank_root.parent / "diagnostics"
    diagnostics_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = diagnostics_dir / "enrichment_failure_summary.md"
    markdown_path.write_text(_render_failure_summary_markdown(summary), encoding="utf-8")
    summary["report_path"] = str(markdown_path)
    return summary


def _find_assignment(processing_result: ProcessingResult, transaction_key: str) -> CategorizedTransaction:
    categorization = processing_result.categorization_result
    if categorization is None:
        raise ValueError("Categorization result is missing.")
    for assignment in categorization.assignments:
        if assignment.transaction_key == transaction_key:
            return assignment
    raise ValueError(f"Transaction key {transaction_key} not found in current categorization result.")


def _find_transaction(processing_result: ProcessingResult, source_row_number: int):
    for transaction in processing_result.transactions:
        if transaction.source_row_number == source_row_number:
            return transaction
    raise ValueError(f"Transaction row {source_row_number} not found.")


def _find_reconciliation_status(processing_result: ProcessingResult, source_row_number: int) -> str:
    for row in processing_result.reconciliation_rows:
        if row.transaction.source_row_number == source_row_number:
            return row.reconciliation_status
    return ""


def _find_reconciliation_difference(processing_result: ProcessingResult, source_row_number: int) -> str:
    for row in processing_result.reconciliation_rows:
        if row.transaction.source_row_number == source_row_number:
            if row.reconciliation_difference is None:
                return ""
            return f"{row.reconciliation_difference:.2f}"
    return ""


def _serialize_enrichment(enrichment: WebEnrichmentResult) -> dict[str, object]:
    return {
        "lookup_key": enrichment.lookup_key,
        "canonical_merchant": enrichment.canonical_merchant,
        "payment_type": enrichment.payment_type,
        "category": enrichment.category,
        "subcategory": enrichment.subcategory,
        "confidence": f"{enrichment.confidence:.2f}",
        "provider_name": enrichment.provider_name,
        "source": enrichment.source,
        "inferred_website": enrichment.inferred_website,
        "inferred_business_type": enrichment.inferred_business_type,
    }


def _describe_provider(enricher: OptionalWebMerchantEnricher | None) -> dict[str, object]:
    client = None if enricher is None else enricher.lookup_client
    provider_configuration: dict[str, object] = {}
    if isinstance(client, SafeDuckDuckGoMerchantLookupProvider):
        provider_configuration = client.describe_configuration()
    elif client is not None:
        provider_configuration = {
            "provider_name": client.__class__.__name__,
            "configuration_path": {},
        }
    return {
        "provider_configured": client is not None,
        "provider_class_name": "" if client is None else client.__class__.__name__,
        "provider_module_name": "" if client is None else client.__class__.__module__,
        "provider_configuration": provider_configuration,
    }


def _execute_provider_debug(
    enricher: OptionalWebMerchantEnricher,
    lookup_key: str,
    raw_description: str,
) -> dict[str, Any]:
    client = enricher.lookup_client
    if client is None:
        return {
            "network_lookup_attempted": False,
            "response_status": "",
            "exception_type": "",
            "exception_message": "",
            "failure_category": "",
            "raw_provider_result": {},
            "enrichment": None,
            "reason": "No live provider is configured.",
        }

    if hasattr(client, "debug_lookup"):
        trace = client.debug_lookup(lookup_key, raw_description)
        enrichment = trace.get("result")
        return {
            "network_lookup_attempted": bool(trace.get("network_attempted", False)),
            "response_status": str(trace.get("response_status", "")),
            "exception_type": str(trace.get("exception_type", "")),
            "exception_message": str(trace.get("exception_message", "")),
            "failure_category": str(trace.get("failure_category", "")),
            "raw_provider_result": trace.get("raw_provider_result", {}),
            "enrichment": enrichment if isinstance(enrichment, WebEnrichmentResult) else None,
            "reason": str(trace.get("provider_reason", "")),
        }

    if isinstance(client, SafeDuckDuckGoMerchantLookupProvider):
        trace = client.debug_lookup(lookup_key, raw_description)
        enrichment = trace.get("result")
        return {
            "network_lookup_attempted": bool(trace.get("network_attempted", False)),
            "response_status": str(trace.get("response_status", "")),
            "exception_type": str(trace.get("exception_type", "")),
            "exception_message": str(trace.get("exception_message", "")),
            "failure_category": str(trace.get("failure_category", "")),
            "raw_provider_result": trace.get("raw_provider_result", {}),
            "enrichment": enrichment if isinstance(enrichment, WebEnrichmentResult) else None,
            "reason": str(trace.get("provider_reason", "")),
        }

    query_trace = describe_search_query_normalization(raw_description)
    try:
        enrichment = client(lookup_key, raw_description)
        return {
            "network_lookup_attempted": True,
            "response_status": "",
            "exception_type": "",
            "exception_message": "",
            "failure_category": "" if enrichment is not None else "empty_result",
            "raw_provider_result": {"query": query_trace["query"], "provider_kind": "generic"},
            "enrichment": enrichment,
            "reason": "" if enrichment is not None else "Provider returned no enrichment result.",
        }
    except Exception as exc:  # pragma: no cover
        return {
            "network_lookup_attempted": True,
            "response_status": "",
            "exception_type": type(exc).__name__,
            "exception_message": str(exc),
            "failure_category": "connectivity",
            "raw_provider_result": {"query": query_trace["query"], "provider_kind": "generic"},
            "enrichment": None,
            "reason": f"Provider raised {type(exc).__name__}: {exc}",
        }


def _is_valid_enrichment(enrichment: WebEnrichmentResult, valid_categories: set[tuple[str, str]]) -> bool:
    return (enrichment.category, enrichment.subcategory) in valid_categories


def _write_debug_report_files(
    bank_root: Path,
    report: dict[str, Any],
    diagnostics_root: Path | None,
) -> dict[str, Any]:
    diagnostics_dir = diagnostics_root or bank_root.parent / "diagnostics"
    diagnostics_dir.mkdir(parents=True, exist_ok=True)
    transaction_id = report["transaction"]["transaction_identifier"]
    markdown_path = diagnostics_dir / f"enrichment_debug_{transaction_id}.md"
    json_path = diagnostics_dir / f"enrichment_debug_{transaction_id}.json"
    markdown_path.write_text(_render_debug_markdown(report), encoding="utf-8")
    json_path.write_text(json.dumps(_json_ready(report), indent=2, sort_keys=True), encoding="utf-8")
    report["report_paths"] = {
        "markdown": str(markdown_path),
        "json": str(json_path),
    }
    return report


def _render_debug_markdown(report: dict[str, Any]) -> str:
    transaction = report["transaction"]
    eligibility = report["eligibility_check"]
    lookup_input = report["lookup_input"]
    cache_check = report["cache_check"]
    provider_execution = report["provider_execution"]
    provider_output = report["provider_output"]
    final_decision = report["final_decision"]
    return "\n".join(
        [
            f"# Enrichment Debug Report: {transaction['transaction_identifier']}",
            "",
            "## Transaction",
            f"- Source row number: {transaction['source_row_number']}",
            f"- Transaction number: {transaction['transaction_number'] or 'N/A'}",
            f"- Raw description: {transaction['raw_description']}",
            f"- Canonical merchant: {transaction['canonical_merchant']}",
            f"- Payment type: {transaction['payment_type'] or 'N/A'}",
            f"- Signed amount: {transaction['signed_amount']}",
            f"- Current category: {transaction['current_category']}",
            f"- Current subcategory: {transaction['current_subcategory'] or '-'}",
            f"- Current category source: {transaction['current_category_source']}",
            f"- Current enrichment status: {transaction['current_enrichment_status']}",
            "",
            "## Eligibility Check",
            f"- Eligible: {eligibility['eligible']}",
            f"- Reason: {eligibility['reason']}",
            f"- Alias used: {eligibility['alias_used']}",
            f"- Recurring candidate: {eligibility['is_recurring_candidate']}",
            "",
            "## Lookup Input",
            f"- Cache key / lookup key: {lookup_input['lookup_key'] or 'N/A'}",
            f"- Query text sent to provider: {lookup_input['query_text'] or 'N/A'}",
            f"- Legacy query text: {lookup_input['normalization'].get('legacy_query', '') or 'N/A'}",
            f"- Canonical merchant value used: {lookup_input['canonical_merchant_value']}",
            f"- Raw description value used: {lookup_input['raw_description_value']}",
            "- Normalization details:",
            f"```json\n{json.dumps(_json_ready(lookup_input['normalization']), indent=2, sort_keys=True)}\n```",
            "",
            "## Cache Check",
            f"- Cache key generated: {cache_check['cache_key_generated']}",
            f"- Cache hit: {cache_check['cache_hit']}",
            f"- Cached result exists: {cache_check['cached_result_exists']}",
            f"```json\n{json.dumps(_json_ready(cache_check['cached_result']), indent=2, sort_keys=True)}\n```",
            "",
            "## Provider Execution",
            f"- Provider configured: {provider_execution['provider_configured']}",
            f"- Provider class: {provider_execution['provider_class_name'] or 'N/A'}",
            f"- Provider module: {provider_execution['provider_module_name'] or 'N/A'}",
            f"- Provider endpoint: {provider_execution['provider_configuration'].get('api_url', 'N/A')}",
            f"- Provider endpoint kind: {provider_execution['provider_configuration'].get('endpoint_kind', 'N/A')}",
            f"- Provider proxy mode: {provider_execution['provider_configuration'].get('proxy_mode', 'N/A')}",
            f"- Network lookup attempted: {provider_execution['network_lookup_attempted']}",
            f"- Response status: {provider_execution['response_status'] or 'N/A'}",
            f"- Exception type: {provider_execution['exception_type'] or 'N/A'}",
            f"- Exception message: {provider_execution['exception_message'] or 'N/A'}",
            f"- Failure category: {provider_execution['failure_category'] or 'N/A'}",
            "",
            "## Provider Output",
            f"- Inferred website/domain: {provider_output['inferred_website'] or 'N/A'}",
            f"- Inferred business type: {provider_output['inferred_business_type'] or 'N/A'}",
            f"- Suggested category: {provider_output['suggested_category'] or 'N/A'}",
            f"- Suggested subcategory: {provider_output['suggested_subcategory'] or 'N/A'}",
            f"- Suggestion confidence: {provider_output['suggestion_confidence'] or 'N/A'}",
            f"- Valid category mapping: {provider_output['valid_category_mapping']}",
            f"```json\n{json.dumps(_json_ready(provider_output['raw_provider_result']), indent=2, sort_keys=True)}\n```",
            "",
            "## Final Decision",
            f"- Decision: {final_decision['decision']}",
            f"- Category source after debug: {final_decision['category_source_after_debug']}",
            f"- Reason: {final_decision['reason']}",
            f"- Row remained uncategorized: {final_decision['row_remained_uncategorized']}",
            f"- Row remained uncategorized reason: {final_decision['row_remained_uncategorized_reason'] or 'N/A'}",
            "",
        ]
    )


def _render_failure_summary_markdown(summary: dict[str, Any]) -> str:
    merchant_lines = [
        f"- {row['canonical_merchant']}: {row['count']}"
        for row in summary["top_failed_canonical_merchants"]
    ] or ["- None"]
    raw_description_lines = [
        f"- {row['raw_description']}: {row['count']}"
        for row in summary["top_failed_raw_descriptions"]
    ] or ["- None"]
    return "\n".join(
        [
            "# Enrichment Failure Summary",
            "",
            "## Headline Counts",
            f"- Provider configured: {summary['provider_configured']}",
            f"- Provider class: {summary['provider_class_name'] or 'N/A'}",
            f"- Provider endpoint: {summary['provider_configuration'].get('api_url', 'N/A')}",
            f"- Provider proxy mode: {summary['provider_configuration'].get('proxy_mode', 'N/A')}",
            f"- Cache row count: {summary['web_enrichment_cache_row_count']}",
            f"- Failed row count: {summary['failed_row_count']}",
            f"- Not attempted row count: {summary['not_attempted_row_count']}",
            "",
            "## Top Failed Canonical Merchants",
            *merchant_lines,
            "",
            "## Top Failed Raw Descriptions",
            *raw_description_lines,
            "",
            "## Sample Failed Rows",
            f"```json\n{json.dumps(_json_ready(summary['sample_failed_rows']), indent=2, sort_keys=True)}\n```",
            "",
        ]
    )


def _json_ready(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    if isinstance(value, sqlite3.Row):
        return {key: _json_ready(value[key]) for key in value.keys()}
    return value


def _count_rows(connection: sqlite3.Connection, table_name: str) -> int:
    row = connection.execute(f"SELECT COUNT(*) AS count FROM {table_name}").fetchone()
    return int(row["count"]) if row is not None else 0


def _count_category_source(connection: sqlite3.Connection, category_source: str) -> int:
    row = connection.execute(
        "SELECT COUNT(*) AS count FROM category_assignments WHERE category_source = ?",
        (category_source,),
    ).fetchone()
    return int(row["count"]) if row is not None else 0


def _count_enrichment_status(connection: sqlite3.Connection, enrichment_status: str) -> int:
    row = connection.execute(
        "SELECT COUNT(*) AS count FROM category_assignments WHERE enrichment_status = ?",
        (enrichment_status,),
    ).fetchone()
    return int(row["count"]) if row is not None else 0
