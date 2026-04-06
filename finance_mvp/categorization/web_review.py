from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from finance_mvp.cards.categorization import build_card_transaction_key, categorize_card_processing_result
from finance_mvp.cards.discovery import inspect_card_discovery
from finance_mvp.cards.models import CardCategorizedTransaction, CardProcessingResult
from finance_mvp.cards.service import process_card_statement
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.categorization.services import (
    build_enrichment_lookup_key,
    categorize_reconciled_transactions,
)
from finance_mvp.categorization.web_enrichment import (
    OptionalWebMerchantEnricher,
    build_default_web_enricher,
    describe_search_query_normalization,
)
from finance_mvp.domain.models import (
    CategoryRule,
    CategorizedTransaction,
    MerchantCategoryMapping,
    ProcessingResult,
    RuleCondition,
    WebCategorizationSuggestion,
    WebEnrichmentResult,
)
from finance_mvp.services.reconciliation_service import get_available_batches, process_batch


REVIEW_CANDIDATE_FIELDNAMES = [
    "suggestion_id",
    "source_domain",
    "transaction_id",
    "batch_reference",
    "description",
    "raw_description",
    "normalized_description",
    "amount",
    "row_type",
    "payment_type",
    "current_category",
    "current_subcategory",
    "current_category_source",
    "current_confidence",
    "lookup_key",
    "suggested_merchant",
    "suggested_category",
    "suggested_subcategory",
    "confidence_score",
    "confidence_reason",
    "evidence_summary",
    "source_provider",
    "review_status",
    "review_decision",
    "review_note",
    "created_at",
    "reviewed_at",
]

PRIMARY_REVIEW_QUEUE_FILENAME = "categorization_review_queue.csv"
LEGACY_REVIEW_QUEUE_FILENAME = "categorization_web_review_candidates.csv"


@dataclass(frozen=True)
class _SuggestionCandidateInput:
    source_domain: str
    transaction_key: str
    batch_reference: str
    description: str
    raw_description: str
    normalized_description: str
    amount: Decimal
    row_type: str
    payment_type: str
    canonical_merchant: str
    current_category: str
    current_subcategory: str
    current_category_source: str
    current_confidence: Decimal


def generate_bank_web_review_candidates(
    bank_root: Path,
    *,
    batch_date: str | None = None,
    web_enricher: OptionalWebMerchantEnricher | None = None,
    allow_live_lookup: bool = True,
) -> dict[str, object]:
    batch = _select_batch(bank_root, batch_date)
    result = process_batch(batch, bank_root, allow_live_web_enrichment=False)
    summary = generate_bank_web_review_candidates_from_result(
        bank_root,
        result,
        web_enricher=web_enricher,
        allow_live_lookup=allow_live_lookup,
    )
    summary["batch_date"] = result.batch.batch_date
    return summary


def generate_bank_web_review_candidates_from_result(
    bank_root: Path,
    result: ProcessingResult,
    *,
    web_enricher: OptionalWebMerchantEnricher | None = None,
    allow_live_lookup: bool = True,
) -> dict[str, object]:
    categorization_result = result.categorization_result or categorize_reconciled_transactions(result, bank_root)
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    candidate_inputs: list[_SuggestionCandidateInput] = []
    assignment_by_row = {assignment.source_row_number: assignment for assignment in categorization_result.assignments}
    for transaction in result.transactions:
        assignment = assignment_by_row.get(transaction.source_row_number)
        if assignment is None or not _is_bank_candidate(transaction, assignment):
            continue
        normalization = describe_search_query_normalization(transaction.raw_description)
        candidate_inputs.append(
            _SuggestionCandidateInput(
                source_domain="bank",
                transaction_key=assignment.transaction_key,
                batch_reference=result.batch.batch_date,
                description=transaction.counterparty_guess or assignment.canonical_merchant or transaction.raw_description,
                raw_description=transaction.raw_description,
                normalized_description=str(normalization["query"] or ""),
                amount=transaction.signed_amount,
                row_type=transaction.row_type,
                payment_type=assignment.payment_type,
                canonical_merchant=assignment.canonical_merchant,
                current_category=assignment.category,
                current_subcategory=assignment.subcategory,
                current_category_source=assignment.category_source,
                current_confidence=assignment.category_confidence,
            )
        )
    output_path = result.output_directory / PRIMARY_REVIEW_QUEUE_FILENAME
    summary = _generate_suggestions_for_candidates(
        repository=repository,
        inputs=tuple(candidate_inputs),
        source_domain="bank",
        batch_reference=result.batch.batch_date,
        output_path=output_path,
        web_enricher=web_enricher or build_default_web_enricher(),
        allow_live_lookup=allow_live_lookup,
    )
    summary["output_path"] = output_path.as_posix()
    summary["legacy_output_path"] = (result.output_directory / LEGACY_REVIEW_QUEUE_FILENAME).as_posix()
    summary["batch_reference"] = result.batch.batch_date
    return summary


def generate_card_web_review_candidates(
    cards_root: Path,
    *,
    statement_key: str | None = None,
    web_enricher: OptionalWebMerchantEnricher | None = None,
    allow_live_lookup: bool = True,
) -> dict[str, object]:
    statement = _select_card_statement(cards_root, statement_key)
    processed = process_card_statement(statement, cards_root)
    result = categorize_card_processing_result(processed, cards_root)
    summary = generate_card_web_review_candidates_from_result(
        cards_root,
        result,
        web_enricher=web_enricher,
        allow_live_lookup=allow_live_lookup,
    )
    summary["statement_key"] = result.metadata.statement_key
    return summary


def generate_card_web_review_candidates_from_result(
    cards_root: Path,
    result: CardProcessingResult,
    *,
    web_enricher: OptionalWebMerchantEnricher | None = None,
    allow_live_lookup: bool = True,
) -> dict[str, object]:
    if result.categorization_result is None:
        result = categorize_card_processing_result(result, cards_root)
    assert result.categorization_result is not None
    repository = CategorizationRepository(cards_root / "card_categorization.sqlite3")
    assignment_by_key = {assignment.transaction_key: assignment for assignment in result.categorization_result.assignments}
    candidate_inputs: list[_SuggestionCandidateInput] = []
    for row in result.transactions:
        transaction_key = build_card_transaction_key(result.metadata.statement_key, row)
        assignment = assignment_by_key.get(transaction_key)
        if assignment is None or not _is_card_candidate(assignment):
            continue
        normalization = describe_search_query_normalization(row.raw_description)
        candidate_inputs.append(
            _SuggestionCandidateInput(
                source_domain="card",
                transaction_key=transaction_key,
                batch_reference=result.metadata.statement_key,
                description=row.description or assignment.canonical_merchant or row.raw_description,
                raw_description=row.raw_description,
                normalized_description=str(normalization["query"] or ""),
                amount=row.signed_amount,
                row_type=row.row_type,
                payment_type=assignment.payment_type,
                canonical_merchant=assignment.canonical_merchant,
                current_category=assignment.category,
                current_subcategory=assignment.subcategory,
                current_category_source=assignment.categorization_source,
                current_confidence=assignment.category_confidence,
            )
        )
    output_path = result.output_directory / PRIMARY_REVIEW_QUEUE_FILENAME
    summary = _generate_suggestions_for_candidates(
        repository=repository,
        inputs=tuple(candidate_inputs),
        source_domain="card",
        batch_reference=result.metadata.statement_key,
        output_path=output_path,
        web_enricher=web_enricher or build_default_web_enricher(),
        allow_live_lookup=allow_live_lookup,
    )
    summary["output_path"] = output_path.as_posix()
    summary["legacy_output_path"] = (result.output_directory / LEGACY_REVIEW_QUEUE_FILENAME).as_posix()
    summary["batch_reference"] = result.metadata.statement_key
    return summary


def apply_bank_web_review_csv(bank_root: Path, csv_path: Path) -> dict[str, object]:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    summary = _apply_web_review_csv(repository, csv_path)
    batch_reference = str(summary.get("batch_reference") or "")
    if batch_reference:
        batch = _select_batch(bank_root, batch_reference)
        process_batch(batch, bank_root, allow_live_web_enrichment=False)
    return summary


def apply_card_web_review_csv(cards_root: Path, csv_path: Path) -> dict[str, object]:
    repository = CategorizationRepository(cards_root / "card_categorization.sqlite3")
    summary = _apply_web_review_csv(repository, csv_path)
    statement_key = str(summary.get("batch_reference") or "")
    if statement_key:
        statement = _select_card_statement(cards_root, statement_key)
        processed = process_card_statement(statement, cards_root)
        categorize_card_processing_result(processed, cards_root)
    return summary


def apply_bank_web_review_decisions(
    bank_root: Path,
    decisions: tuple[tuple[int, str, str], ...],
) -> dict[str, object]:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    summary = _apply_web_review_decisions(repository, decisions)
    for batch_reference in summary.get("batch_references", ()):
        batch = _select_batch(bank_root, str(batch_reference))
        process_batch(batch, bank_root, allow_live_web_enrichment=False)
    return summary


def apply_card_web_review_decisions(
    cards_root: Path,
    decisions: tuple[tuple[int, str, str], ...],
) -> dict[str, object]:
    repository = CategorizationRepository(cards_root / "card_categorization.sqlite3")
    summary = _apply_web_review_decisions(repository, decisions)
    for statement_key in summary.get("batch_references", ()):
        statement = _select_card_statement(cards_root, str(statement_key))
        processed = process_card_statement(statement, cards_root)
        categorize_card_processing_result(processed, cards_root)
    return summary


def run_automatic_bank_review_pipeline(
    bank_root: Path,
    result: ProcessingResult,
    *,
    web_enricher: OptionalWebMerchantEnricher | None = None,
    allow_live_lookup: bool = False,
) -> dict[str, object]:
    return generate_bank_web_review_candidates_from_result(
        bank_root,
        result,
        web_enricher=web_enricher,
        allow_live_lookup=allow_live_lookup,
    )


def run_automatic_card_review_pipeline(
    cards_root: Path,
    result: CardProcessingResult,
    *,
    web_enricher: OptionalWebMerchantEnricher | None = None,
    allow_live_lookup: bool = False,
) -> dict[str, object]:
    return generate_card_web_review_candidates_from_result(
        cards_root,
        result,
        web_enricher=web_enricher,
        allow_live_lookup=allow_live_lookup,
    )


def _generate_suggestions_for_candidates(
    *,
    repository: CategorizationRepository,
    inputs: tuple[_SuggestionCandidateInput, ...],
    source_domain: str,
    batch_reference: str,
    output_path: Path,
    web_enricher: OptionalWebMerchantEnricher,
    allow_live_lookup: bool,
) -> dict[str, object]:
    valid_categories = {(item.category, item.subcategory) for item in repository.fetch_categories()}
    created_count = 0
    cached_hits = 0
    fresh_hits = 0
    rejected_suppressed = 0
    for item in inputs:
        lookup_key = build_enrichment_lookup_key(item.raw_description, item.canonical_merchant or item.description)
        enrichment = repository.fetch_web_enrichment(lookup_key)
        used_cached = enrichment is not None
        if enrichment is None and allow_live_lookup and web_enricher.lookup_client is not None:
            enrichment = web_enricher.lookup(lookup_key, item.raw_description)
            if enrichment is not None and _is_valid_suggestion(enrichment, valid_categories):
                repository.upsert_web_enrichment(enrichment)
                fresh_hits += 1
        if enrichment is None or not _is_valid_suggestion(enrichment, valid_categories):
            continue
        if used_cached:
            cached_hits += 1
        suggestion_fingerprint = _build_suggestion_fingerprint(lookup_key, enrichment)
        if repository.has_rejected_web_suggestion(
            lookup_key=lookup_key,
            suggestion_fingerprint=suggestion_fingerprint,
        ):
            rejected_suppressed += 1
            continue
        suggestion_id = repository.upsert_web_suggestion(
            _suggestion_payload(
                item=item,
                lookup_key=lookup_key,
                enrichment=enrichment,
                suggestion_fingerprint=suggestion_fingerprint,
            )
        )
        existing = repository.fetch_web_suggestion(suggestion_id)
        if existing is not None and existing.review_status == "pending":
            created_count += 1
    suggestions = repository.list_web_suggestions(
        source_domain=source_domain,
        batch_reference=batch_reference,
    )
    _write_review_candidates_csvs(output_path, suggestions)
    top_merchants = _top_suggested_merchants(suggestions)
    return {
        "candidate_input_count": len(inputs),
        "suggestion_row_count": len(suggestions),
        "pending_count": sum(1 for item in suggestions if item.review_status == "pending"),
        "created_or_refreshed_count": created_count,
        "cached_hits": cached_hits,
        "fresh_hits": fresh_hits,
        "rejected_suppressed_count": rejected_suppressed,
        "top_suggested_merchants": top_merchants,
    }


def _apply_web_review_csv(
    repository: CategorizationRepository,
    csv_path: Path,
) -> dict[str, object]:
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = set(reader.fieldnames or ())
        missing = sorted({"suggestion_id", "review_decision"} - fieldnames)
        if missing:
            raise ValueError(f"Web review CSV is missing required columns: {', '.join(missing)}")
        total_rows = 0
        blank_rows = 0
        validated_rows = 0
        rejected_rows = 0
        mapping_promotions = 0
        alias_promotions = 0
        rule_promotions = 0
        invalid_rows: list[str] = []
        batch_references: set[str] = set()
        for row in reader:
            total_rows += 1
            suggestion_id_text = str(row.get("suggestion_id", "") or "").strip()
            decision = _normalize_review_decision(str(row.get("review_decision", "") or "").strip())
            review_note = str(row.get("review_note", "") or "").strip()
            if not decision:
                blank_rows += 1
                continue
            if not suggestion_id_text.isdigit():
                invalid_rows.append(f"row {total_rows}: invalid suggestion_id '{suggestion_id_text}'")
                continue
            suggestion = repository.fetch_web_suggestion(int(suggestion_id_text))
            if suggestion is None:
                invalid_rows.append(f"row {total_rows}: suggestion_id {suggestion_id_text} not found")
                continue
            batch_references.add(suggestion.batch_reference)
            if decision == "validated":
                repository.review_web_suggestion(
                    suggestion_id=suggestion.suggestion_id or 0,
                    review_status="validated",
                    review_decision="validated",
                    review_note=review_note,
                )
                promotion = _promote_validated_suggestion(repository, suggestion)
                validated_rows += 1
                mapping_promotions += promotion["mapping_promotions"]
                alias_promotions += promotion["alias_promotions"]
                rule_promotions += promotion["rule_promotions"]
            elif decision == "rejected":
                repository.review_web_suggestion(
                    suggestion_id=suggestion.suggestion_id or 0,
                    review_status="rejected",
                    review_decision="rejected",
                    review_note=review_note,
                )
                rejected_rows += 1
            elif decision == "deferred":
                repository.review_web_suggestion(
                    suggestion_id=suggestion.suggestion_id or 0,
                    review_status="deferred",
                    review_decision="deferred",
                    review_note=review_note,
                )
            else:
                invalid_rows.append(f"row {total_rows}: unsupported review_decision '{decision}'")
        return {
            "csv_path": csv_path.as_posix(),
            "total_rows": total_rows,
            "blank_rows": blank_rows,
            "validated_rows": validated_rows,
            "rejected_rows": rejected_rows,
            "mapping_promotions": mapping_promotions,
            "alias_promotions": alias_promotions,
            "rule_promotions": rule_promotions,
            "invalid_rows": invalid_rows,
            "batch_reference": next(iter(batch_references), ""),
        }


def _apply_web_review_decisions(
    repository: CategorizationRepository,
    decisions: tuple[tuple[int, str, str], ...],
) -> dict[str, object]:
    total_rows = 0
    blank_rows = 0
    validated_rows = 0
    rejected_rows = 0
    mapping_promotions = 0
    alias_promotions = 0
    rule_promotions = 0
    invalid_rows: list[str] = []
    batch_references: set[str] = set()

    for suggestion_id, raw_decision, review_note in decisions:
        total_rows += 1
        decision = _normalize_review_decision(str(raw_decision or "").strip())
        if not decision:
            blank_rows += 1
            continue
        suggestion = repository.fetch_web_suggestion(int(suggestion_id))
        if suggestion is None:
            invalid_rows.append(f"row {total_rows}: suggestion_id {suggestion_id} not found")
            continue
        batch_references.add(suggestion.batch_reference)
        if decision == "validated":
            repository.review_web_suggestion(
                suggestion_id=suggestion.suggestion_id or 0,
                review_status="validated",
                review_decision="validated",
                review_note=review_note,
            )
            promotion = _promote_validated_suggestion(repository, suggestion)
            validated_rows += 1
            mapping_promotions += promotion["mapping_promotions"]
            alias_promotions += promotion["alias_promotions"]
            rule_promotions += promotion["rule_promotions"]
        elif decision == "rejected":
            repository.review_web_suggestion(
                suggestion_id=suggestion.suggestion_id or 0,
                review_status="rejected",
                review_decision="rejected",
                review_note=review_note,
            )
            rejected_rows += 1
        elif decision == "deferred":
            repository.review_web_suggestion(
                suggestion_id=suggestion.suggestion_id or 0,
                review_status="deferred",
                review_decision="deferred",
                review_note=review_note,
            )
        else:
            invalid_rows.append(f"row {total_rows}: unsupported review_decision '{decision}'")

    return {
        "csv_path": "",
        "total_rows": total_rows,
        "blank_rows": blank_rows,
        "validated_rows": validated_rows,
        "rejected_rows": rejected_rows,
        "mapping_promotions": mapping_promotions,
        "alias_promotions": alias_promotions,
        "rule_promotions": rule_promotions,
        "invalid_rows": invalid_rows,
        "batch_references": tuple(sorted(batch_references)),
        "batch_reference": next(iter(batch_references), ""),
    }


def _promote_validated_suggestion(
    repository: CategorizationRepository,
    suggestion: WebCategorizationSuggestion,
) -> dict[str, int]:
    alias_promotions = 0
    mapping_promotions = 0
    rule_promotions = 0
    if suggestion.raw_description and suggestion.suggested_merchant:
        existing_alias = repository.fetch_alias(suggestion.raw_description)
        if existing_alias != (suggestion.suggested_merchant, suggestion.payment_type):
            repository.upsert_alias(
                suggestion.raw_description,
                suggestion.suggested_merchant,
                suggestion.payment_type,
            )
            alias_promotions += 1
    repository.upsert_merchant_mapping(
        MerchantCategoryMapping(
            canonical_merchant=suggestion.suggested_merchant,
            default_category=suggestion.suggested_category,
            default_subcategory=suggestion.suggested_subcategory,
            mapping_source="validated_web_suggestion",
            enabled=True,
        )
    )
    mapping_promotions += 1
    if _is_safe_rule_promotion(suggestion) and not repository.has_exact_merchant_rule(
        canonical_merchant=suggestion.suggested_merchant,
        category=suggestion.suggested_category,
        subcategory=suggestion.suggested_subcategory,
        payment_type=suggestion.payment_type,
    ):
        repository.create_rule(
            CategoryRule(
                rule_id=None,
                priority=45,
                category=suggestion.suggested_category,
                subcategory=suggestion.suggested_subcategory,
                match_type="exact",
                pattern=suggestion.suggested_merchant,
                payment_type=suggestion.payment_type or None,
                confidence=Decimal("0.95"),
                source="validated_web_suggestion",
                name=f"Validated web suggestion for {suggestion.suggested_merchant}",
                conditions=(
                    RuleCondition(
                        field_name="canonical_merchant",
                        operator="equals",
                        value=suggestion.suggested_merchant,
                    ),
                ),
            )
        )
        rule_promotions += 1
    return {
        "alias_promotions": alias_promotions,
        "mapping_promotions": mapping_promotions,
        "rule_promotions": rule_promotions,
    }


def _is_safe_rule_promotion(suggestion: WebCategorizationSuggestion) -> bool:
    if not suggestion.suggested_merchant:
        return False
    if suggestion.confidence_score < Decimal("0.80"):
        return False
    normalized_suggested = suggestion.suggested_merchant.strip().lower()
    normalized_description = suggestion.description.strip().lower()
    normalized_query = suggestion.normalized_description.strip().lower()
    return normalized_suggested in {normalized_description, normalized_query}


def _suggestion_payload(
    *,
    item: _SuggestionCandidateInput,
    lookup_key: str,
    enrichment: WebEnrichmentResult,
    suggestion_fingerprint: str,
) -> dict[str, object]:
    return {
        "source_domain": item.source_domain,
        "transaction_key": item.transaction_key,
        "batch_reference": item.batch_reference,
        "description": item.description,
        "raw_description": item.raw_description,
        "normalized_description": item.normalized_description,
        "amount": f"{item.amount:.2f}",
        "row_type": item.row_type,
        "payment_type": item.payment_type,
        "current_category": item.current_category,
        "current_subcategory": item.current_subcategory,
        "current_category_source": item.current_category_source,
        "current_confidence": f"{item.current_confidence:.2f}",
        "lookup_key": lookup_key,
        "suggested_merchant": enrichment.canonical_merchant,
        "suggested_category": enrichment.category,
        "suggested_subcategory": enrichment.subcategory,
        "confidence_score": f"{enrichment.confidence:.2f}",
        "confidence_reason": _confidence_reason(enrichment),
        "evidence_summary": _evidence_summary(item, enrichment),
        "source_provider": enrichment.provider_name,
        "suggestion_fingerprint": suggestion_fingerprint,
        "review_status": "pending",
        "review_decision": "",
        "review_note": "",
    }


def _confidence_reason(enrichment: WebEnrichmentResult) -> str:
    if enrichment.inferred_business_type:
        return f"Provider classified the merchant as {enrichment.inferred_business_type}"
    return f"Provider suggested {enrichment.category}/{enrichment.subcategory or 'general'}"


def _evidence_summary(item: _SuggestionCandidateInput, enrichment: WebEnrichmentResult) -> str:
    parts = [
        f"query={item.normalized_description or item.description}",
        f"provider={enrichment.provider_name}",
    ]
    if enrichment.inferred_business_type:
        parts.append(f"business_type={enrichment.inferred_business_type}")
    if enrichment.inferred_website:
        parts.append(f"website={enrichment.inferred_website}")
    return " | ".join(parts)


def _build_suggestion_fingerprint(lookup_key: str, enrichment: WebEnrichmentResult) -> str:
    raw = "|".join(
        [
            lookup_key,
            enrichment.canonical_merchant,
            enrichment.category,
            enrichment.subcategory,
            enrichment.provider_name,
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _write_review_candidates_csvs(path: Path, suggestions: tuple[WebCategorizationSuggestion, ...]) -> None:
    for candidate_path in _review_queue_paths(path):
        candidate_path.parent.mkdir(parents=True, exist_ok=True)
        with candidate_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=REVIEW_CANDIDATE_FIELDNAMES)
            writer.writeheader()
            for suggestion in suggestions:
                writer.writerow(suggestion.to_dict())


def _review_queue_paths(primary_path: Path) -> tuple[Path, ...]:
    legacy_path = primary_path.with_name(LEGACY_REVIEW_QUEUE_FILENAME)
    if legacy_path == primary_path:
        return (primary_path,)
    return (primary_path, legacy_path)


def _top_suggested_merchants(suggestions: tuple[WebCategorizationSuggestion, ...]) -> list[dict[str, object]]:
    counts: dict[str, int] = {}
    for item in suggestions:
        counts[item.suggested_merchant] = counts.get(item.suggested_merchant, 0) + 1
    return [
        {"merchant": merchant, "count": count}
        for merchant, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:10]
    ]


def _normalize_review_decision(value: str) -> str:
    lowered = value.strip().lower()
    if lowered in {"validated", "validate", "approve", "approved", "accept", "accepted"}:
        return "validated"
    if lowered in {"rejected", "reject", "decline", "declined"}:
        return "rejected"
    if lowered in {"deferred", "defer", "later"}:
        return "deferred"
    return ""


def _is_valid_suggestion(
    enrichment: WebEnrichmentResult,
    valid_categories: set[tuple[str, str]],
) -> bool:
    return (enrichment.category, enrichment.subcategory) in valid_categories


def _is_bank_candidate(transaction, assignment: CategorizedTransaction) -> bool:
    if assignment.user_override or assignment.excluded_from_categorization or transaction.excluded_from_analytics:
        return False
    if assignment.category_source not in {"uncategorized", "heuristic"} and assignment.category_confidence >= Decimal("0.70"):
        return False
    if assignment.payment_type in {"transfer", "card_bill", "investment_transfer", "opening_balance", "salary"}:
        return False
    if transaction.row_type in {"opening_balance"}:
        return False
    if assignment.category in {"Transfers", "Investments"}:
        return False
    return transaction.signed_amount != Decimal("0.00")


def _is_card_candidate(assignment: CardCategorizedTransaction) -> bool:
    if not assignment.eligible_for_categorization or assignment.excluded_from_normal_spending:
        return False
    if assignment.row_type in {"payment", "opening_balance", "adjustment"}:
        return False
    return assignment.categorization_source == "uncategorized" or assignment.category_confidence < Decimal("0.70")


def _select_batch(bank_root: Path, batch_date: str | None):
    batches = get_available_batches(bank_root)
    if batch_date:
        batch = next((item for item in batches if item.batch_date == batch_date), None)
        if batch is None:
            raise ValueError(f"Batch {batch_date} not found.")
        return batch
    valid_batches = [batch for batch in batches if batch.is_valid]
    if not valid_batches:
        raise ValueError(f"No valid bank batches found under {bank_root}.")
    return valid_batches[0]


def _select_card_statement(cards_root: Path, statement_key: str | None):
    valid_statements = inspect_card_discovery(cards_root).valid_statements
    if statement_key:
        statement = next(
            (
                item
                for item in valid_statements
                if item.statement_key == statement_key or statement_key.startswith(f"{item.statement_key}_")
            ),
            None,
        )
        if statement is None:
            raise ValueError(f"Card statement {statement_key} not found.")
        return statement
    if not valid_statements:
        raise ValueError(f"No valid card statements found under {cards_root}.")
    return sorted(valid_statements, key=lambda item: item.statement_key)[-1]
