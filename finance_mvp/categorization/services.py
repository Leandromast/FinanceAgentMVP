from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from finance_mvp.categorization.heuristics import build_recurring_rule_match, detect_recurring_merchants
from finance_mvp.categorization.merchant_normalizer import normalize_merchant
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.categorization.rule_engine import fallback_category_for_transaction, match_rule
from finance_mvp.categorization.web_enrichment import OptionalWebMerchantEnricher
from finance_mvp.domain.models import (
    CategorizationResult,
    CategorizedTransaction,
    CategoryRule,
    MerchantCategoryMapping,
    ProcessingResult,
    RuleCondition,
    WebEnrichmentRunSummary,
    WebEnrichmentResult,
)

_BASELINE_MERCHANT_MAPPINGS: dict[str, tuple[str, str]] = {
    "IWB Industrielle Werke Basel": ("Utilities", ""),
    "SERAFE": ("Taxes", ""),
    "Finanzverwaltung": ("Taxes", ""),
    "Universitatsspital Basel": ("Health", ""),
    "SwissCaution": ("Insurance", ""),
    "PAUL Saint Louis": ("Dining", ""),
}


@dataclass(frozen=True)
class CategorizationOptions:
    allow_cached_web_enrichment: bool = True
    allow_live_web_enrichment: bool = False


def categorize_reconciled_transactions(
    result: ProcessingResult,
    bank_root: Path,
    web_enricher: OptionalWebMerchantEnricher | None = None,
    options: CategorizationOptions | None = None,
) -> CategorizationResult:
    database_path = bank_root / "categorization.sqlite3"
    if any(row.reconciliation_status == "mismatch" for row in result.reconciliation_rows):
        return CategorizationResult(
            assignments=(),
            database_path=database_path,
            skipped=True,
            skip_reason="Running balance reconciliation contains mismatches.",
        )

    repository = CategorizationRepository(database_path)
    rules = repository.fetch_rules()
    valid_categories = {(item.category, item.subcategory) for item in repository.fetch_categories()}
    enricher = web_enricher or OptionalWebMerchantEnricher()
    categorization_options = options or CategorizationOptions()
    merchant_results = [normalize_merchant(transaction) for transaction in result.transactions]
    canonical_merchants = tuple(item.canonical_merchant for item in merchant_results)
    recurring_merchants = detect_recurring_merchants(result.transactions, canonical_merchants)

    assignments: list[CategorizedTransaction] = []
    cache_hits = 0
    enrichment_hits = 0
    run_summary = WebEnrichmentRunSummary()
    for transaction, merchant_info in zip(result.transactions, merchant_results, strict=False):
        transaction_key = build_transaction_key(result.batch.batch_date, transaction)
        alias = repository.fetch_alias(transaction.raw_description)
        alias_used = alias is not None
        canonical_merchant = alias[0] if alias else merchant_info.canonical_merchant
        payment_type = alias[1] if alias and alias[1] else merchant_info.payment_type
        existing_assignment = repository.fetch_assignment(transaction_key)
        is_recurring_candidate = canonical_merchant in recurring_merchants

        categorized = _build_assignment(
            transaction_key=transaction_key,
            transaction=transaction,
            canonical_merchant=canonical_merchant,
            payment_type=payment_type,
            rules=rules,
            existing_assignment=existing_assignment,
            is_recurring_candidate=is_recurring_candidate,
            alias_used=alias_used,
            repository=repository,
            valid_categories=valid_categories,
            web_enricher=enricher,
            options=categorization_options,
        )
        assignments.append(categorized)
        if categorized.enrichment_status == "cached":
            cache_hits += 1
        elif categorized.enrichment_status == "success":
            enrichment_hits += 1
        run_summary = WebEnrichmentRunSummary(
            rows_checked=run_summary.rows_checked + categorized._enrichment_rows_checked,
            cached_hits=run_summary.cached_hits + categorized._cached_lookup_hits,
            fresh_lookups_attempted=run_summary.fresh_lookups_attempted + categorized._fresh_lookup_attempted,
            successful_enrichments=run_summary.successful_enrichments + categorized._successful_lookup_count,
            failed_lookups=run_summary.failed_lookups + categorized._failed_lookup_count,
        )
        repository.upsert_assignment(_assignment_payload(result.batch.batch_date, categorized))

    return CategorizationResult(
        assignments=tuple(assignments),
        database_path=database_path,
        cache_hits=cache_hits,
        enrichment_hits=enrichment_hits,
        enrichment_run_summary=run_summary,
    )


def set_transaction_category_override(
    bank_root: Path,
    processing_result: ProcessingResult,
    transaction_key: str,
    category: str,
    subcategory: str = "",
) -> None:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    target = _find_assignment(processing_result, transaction_key)
    repository.upsert_assignment(
        {
            **_assignment_payload(processing_result.batch.batch_date, target),
            "category": category,
            "subcategory": subcategory,
            "category_confidence": "1.00",
            "category_source": "manual_override",
            "source_detail": "Manual edit by user",
            "rule_id": None,
            "rule_name": "",
            "user_override": 1,
            "needs_review": 0,
        }
    )


def set_transaction_category_overrides(
    bank_root: Path,
    processing_result: ProcessingResult,
    transaction_keys: tuple[str, ...],
    category: str,
    subcategory: str = "",
) -> int:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    updated = 0
    for transaction_key in transaction_keys:
        target = _find_assignment(processing_result, transaction_key)
        repository.upsert_assignment(
            {
                **_assignment_payload(processing_result.batch.batch_date, target),
                "category": category,
                "subcategory": subcategory,
                "category_confidence": "1.00",
                "category_source": "manual_override",
                "source_detail": "Manual edit by user",
                "rule_id": None,
                "rule_name": "",
                "user_override": 1,
                "needs_review": 0,
            }
        )
        updated += 1
    return updated


def apply_category_to_similar_transactions(
    bank_root: Path,
    processing_result: ProcessingResult,
    transaction_key: str,
    category: str,
    subcategory: str = "",
) -> int:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    target = _find_assignment(processing_result, transaction_key)
    matched = 0
    for assignment in processing_result.categorization_result.assignments if processing_result.categorization_result else ():
        if assignment.canonical_merchant != target.canonical_merchant:
            continue
        repository.upsert_assignment(
            {
                **_assignment_payload(processing_result.batch.batch_date, assignment),
                "category": category,
                "subcategory": subcategory,
                "category_confidence": "0.98",
                "category_source": "manual_override",
                "source_detail": "Manual edit by user",
                "rule_id": None,
                "rule_name": "",
                "user_override": 1,
                "needs_review": 0,
            }
        )
        matched += 1
    return matched


def create_rule_from_manual_correction(
    bank_root: Path,
    processing_result: ProcessingResult,
    transaction_key: str,
    category: str,
    subcategory: str = "",
) -> int:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    target = _find_assignment(processing_result, transaction_key)
    return repository.create_rule(
        CategoryRule(
            rule_id=None,
            priority=25,
            category=category,
            subcategory=subcategory,
            match_type="exact",
            pattern=target.canonical_merchant,
            payment_type=target.payment_type or None,
            confidence=Decimal("0.96"),
            source="manual_correction",
            name=f"Manual correction for {target.canonical_merchant}",
            conditions=(
                RuleCondition(field_name="canonical_merchant", operator="equals", value=target.canonical_merchant),
            ),
        )
    )


def save_category_rule(bank_root: Path, rule: CategoryRule) -> int:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    if rule.rule_id is None:
        return repository.create_rule(rule)
    repository.update_rule(rule)
    return rule.rule_id


def list_category_rules(bank_root: Path) -> tuple[CategoryRule, ...]:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    return repository.fetch_rules()


def update_merchant_alias(bank_root: Path, alias: str, canonical_merchant: str, payment_type: str) -> None:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    repository.upsert_alias(alias, canonical_merchant, payment_type)


def list_merchant_mappings(bank_root: Path) -> tuple[MerchantCategoryMapping, ...]:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    return repository.fetch_merchant_mappings()


def save_merchant_mapping(bank_root: Path, mapping: MerchantCategoryMapping) -> None:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    repository.upsert_merchant_mapping(mapping)


def delete_merchant_mapping(bank_root: Path, canonical_merchant: str) -> None:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    repository.delete_merchant_mapping(canonical_merchant)


def set_merchant_mapping_enabled(bank_root: Path, canonical_merchant: str, enabled: bool) -> None:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    repository.set_merchant_mapping_enabled(canonical_merchant, enabled)


def set_transaction_excluded_from_categorization(
    bank_root: Path,
    processing_result: ProcessingResult,
    transaction_key: str,
    excluded: bool,
) -> None:
    repository = CategorizationRepository(bank_root / "categorization.sqlite3")
    target = _find_assignment(processing_result, transaction_key)
    repository.upsert_assignment(
        {
            **_assignment_payload(processing_result.batch.batch_date, target),
            "category": "Other" if excluded else target.category,
            "subcategory": "Excluded" if excluded else target.subcategory,
            "category_confidence": "1.00" if excluded else f"{target.category_confidence:.2f}",
            "category_source": "manual_override" if excluded else target.category_source,
            "source_detail": "Manual edit by user" if excluded else target.source_detail,
            "rule_id": None if excluded else target.rule_id,
            "rule_name": "" if excluded else target.rule_name,
            "user_override": 1 if excluded else target.user_override,
            "needs_review": 0 if excluded else target.needs_review,
            "excluded_from_categorization": 1 if excluded else 0,
        }
    )


def build_transaction_key(batch_date: str, transaction) -> str:
    raw = "|".join(
        [
            batch_date,
            str(transaction.source_row_number),
            transaction.transaction_number or "",
            transaction.booking_date.isoformat() if transaction.booking_date else "",
            transaction.value_date.isoformat() if transaction.value_date else "",
            transaction.raw_description,
            f"{transaction.signed_amount:.2f}",
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _build_assignment(
    transaction_key: str,
    transaction,
    canonical_merchant: str,
    payment_type: str,
    rules: tuple[CategoryRule, ...],
    existing_assignment,
    is_recurring_candidate: bool,
    alias_used: bool,
    repository: CategorizationRepository,
    valid_categories: set[tuple[str, str]],
    web_enricher: OptionalWebMerchantEnricher,
    options: CategorizationOptions,
) -> CategorizedTransaction:
    if existing_assignment is not None and bool(existing_assignment["user_override"]):
        enrichment_confidence = existing_assignment["enrichment_confidence"]
        return CategorizedTransaction(
            source_row_number=transaction.source_row_number,
            booking_date=transaction.booking_date,
            value_date=transaction.value_date,
            raw_description=transaction.raw_description,
            transaction_number=transaction.transaction_number,
            signed_amount=transaction.signed_amount,
            canonical_merchant=existing_assignment["canonical_merchant"],
            payment_type=existing_assignment["payment_type"],
            category=existing_assignment["category"],
            subcategory=existing_assignment["subcategory"],
            category_confidence=Decimal(existing_assignment["category_confidence"]),
            category_source=_normalize_category_source(existing_assignment["category_source"]),
            source_detail=existing_assignment["source_detail"] or "Manual edit by user",
            rule_id=existing_assignment["rule_id"],
            rule_name=existing_assignment["rule_name"] or "",
            user_override=True,
            needs_review=bool(existing_assignment["needs_review"]),
            is_recurring_candidate=bool(existing_assignment["is_recurring_candidate"]),
            excluded_from_categorization=bool(existing_assignment["excluded_from_categorization"]),
            transaction_key=transaction_key,
            enrichment_status=existing_assignment["enrichment_status"] or "not_applicable",
            enrichment_source=existing_assignment["enrichment_source"] or "",
            enrichment_confidence=Decimal(enrichment_confidence) if enrichment_confidence else None,
            inferred_website=existing_assignment["inferred_website"] or "",
            inferred_business_type=existing_assignment["inferred_business_type"] or "",
        )

    enrichment_status = "not_applicable"
    enrichment_source = ""
    enrichment_confidence: Decimal | None = None
    inferred_website = ""
    inferred_business_type = ""
    enrichment_rows_checked = 0
    cached_lookup_hits = 0
    fresh_lookup_attempted = 0
    successful_lookup_count = 0
    failed_lookup_count = 0

    matched_rule = match_rule(transaction, canonical_merchant, payment_type, rules, is_recurring_candidate)
    if matched_rule is not None:
        category = matched_rule.category
        subcategory = matched_rule.subcategory
        confidence = matched_rule.confidence
        category_source = "local_rule"
        source_detail = _rule_source_detail(matched_rule, canonical_merchant, alias_used)
        rule_id = matched_rule.rule_id
        rule_name = matched_rule.name or ""
    else:
        merchant_mapping = repository.fetch_merchant_mapping(canonical_merchant)
        baseline_mapping = find_local_merchant_mapping(canonical_merchant) if merchant_mapping is None else None
        if merchant_mapping is not None and merchant_mapping.enabled:
            category = merchant_mapping.default_category
            subcategory = merchant_mapping.default_subcategory
            confidence = Decimal("0.88")
            category_source = "merchant_mapping"
            source_detail = _merchant_mapping_source_detail(merchant_mapping)
            rule_id = None
            rule_name = ""
            repository.touch_merchant_mapping_usage(canonical_merchant)
        elif baseline_mapping is not None:
            category = baseline_mapping.default_category
            subcategory = baseline_mapping.default_subcategory
            confidence = Decimal("0.86")
            category_source = "merchant_mapping"
            source_detail = _merchant_mapping_source_detail(baseline_mapping)
            rule_id = None
            rule_name = ""
        else:
            recurring_match = build_recurring_rule_match(
                transaction,
                canonical_merchant,
                {canonical_merchant} if is_recurring_candidate else set(),
            )
            if recurring_match is not None:
                category, subcategory, confidence, _reason = recurring_match
                category_source = "heuristic"
                source_detail = "Heuristic: recurring merchant pattern"
                rule_id = None
                rule_name = ""
            else:
                category, subcategory, confidence, category_source = fallback_category_for_transaction(transaction, payment_type)
                category_source = _normalize_category_source(category_source)
                source_detail = _fallback_source_detail(category_source, payment_type, transaction.raw_description)
                rule_id = None
                rule_name = ""
                if _is_live_enrichment_candidate(category_source, confidence):
                    enrichment_rows_checked = 1
                    lookup_key = build_enrichment_lookup_key(transaction.raw_description, canonical_merchant)
                    cached_enrichment = (
                        repository.fetch_web_enrichment(lookup_key) if options.allow_cached_web_enrichment else None
                    )
                    enrichment = cached_enrichment
                    if cached_enrichment is not None:
                        enrichment_status = "cached"
                        cached_lookup_hits = 1
                    elif not options.allow_live_web_enrichment or web_enricher.lookup_client is None:
                        enrichment_status = "not_attempted"
                    else:
                        enrichment_status = "failed"
                        fresh_lookup_attempted = 1
                        enrichment = web_enricher.lookup(lookup_key, transaction.raw_description)
                        if enrichment is not None and _is_valid_enrichment(enrichment, valid_categories):
                            repository.upsert_web_enrichment(enrichment)
                            enrichment_status = "success"
                            successful_lookup_count = 1
                        else:
                            enrichment = None
                            failed_lookup_count = 1
                    if enrichment is not None and _is_valid_enrichment(enrichment, valid_categories):
                        canonical_merchant = enrichment.canonical_merchant or canonical_merchant
                        payment_type = enrichment.payment_type or payment_type
                        category = enrichment.category
                        subcategory = enrichment.subcategory
                        confidence = enrichment.confidence
                        category_source = "web_enrichment"
                        source_detail = _web_enrichment_source_detail(enrichment)
                        enrichment_source = enrichment.provider_name
                        enrichment_confidence = enrichment.confidence
                        inferred_website = enrichment.inferred_website
                        inferred_business_type = enrichment.inferred_business_type
                    elif enrichment_status == "failed":
                        enrichment_source = _lookup_failure_source(web_enricher)

    excluded = transaction.excluded_from_analytics
    needs_review = confidence < Decimal("0.70") or category_source == "uncategorized"
    return CategorizedTransaction(
        source_row_number=transaction.source_row_number,
        booking_date=transaction.booking_date,
        value_date=transaction.value_date,
        raw_description=transaction.raw_description,
        transaction_number=transaction.transaction_number,
        signed_amount=transaction.signed_amount,
        canonical_merchant=canonical_merchant,
        payment_type=payment_type,
        category=category if not excluded else "Transfers",
        subcategory=subcategory if not excluded else "Opening Balance",
        category_confidence=confidence if not excluded else Decimal("1.00"),
        category_source=category_source if not excluded else "heuristic",
        source_detail=source_detail if not excluded else "Opening balance row excluded from expense analytics",
        rule_id=rule_id,
        rule_name=rule_name,
        user_override=False,
        needs_review=False if excluded else needs_review,
        is_recurring_candidate=is_recurring_candidate,
        excluded_from_categorization=excluded,
        transaction_key=transaction_key,
        enrichment_status=enrichment_status if not excluded else "not_applicable",
        enrichment_source=enrichment_source,
        enrichment_confidence=enrichment_confidence,
        inferred_website=inferred_website,
        inferred_business_type=inferred_business_type,
        _enrichment_rows_checked=enrichment_rows_checked,
        _cached_lookup_hits=cached_lookup_hits,
        _fresh_lookup_attempted=fresh_lookup_attempted,
        _successful_lookup_count=successful_lookup_count,
        _failed_lookup_count=failed_lookup_count,
    )


def _assignment_payload(batch_date: str, assignment: CategorizedTransaction) -> dict[str, object]:
    return {
        "transaction_key": assignment.transaction_key,
        "batch_date": batch_date,
        "source_row_number": assignment.source_row_number,
        "transaction_number": assignment.transaction_number,
        "raw_description": assignment.raw_description,
        "canonical_merchant": assignment.canonical_merchant,
        "payment_type": assignment.payment_type,
        "category": assignment.category,
        "subcategory": assignment.subcategory,
        "category_confidence": f"{assignment.category_confidence:.2f}",
        "category_source": assignment.category_source,
        "source_detail": assignment.source_detail,
        "rule_id": assignment.rule_id,
        "rule_name": assignment.rule_name,
        "user_override": 1 if assignment.user_override else 0,
        "needs_review": 1 if assignment.needs_review else 0,
        "excluded_from_categorization": 1 if assignment.excluded_from_categorization else 0,
        "is_recurring_candidate": 1 if assignment.is_recurring_candidate else 0,
        "enrichment_status": assignment.enrichment_status,
        "enrichment_source": assignment.enrichment_source,
        "enrichment_confidence": (
            None if assignment.enrichment_confidence is None else f"{assignment.enrichment_confidence:.2f}"
        ),
        "inferred_website": assignment.inferred_website,
        "inferred_business_type": assignment.inferred_business_type,
    }


def _find_assignment(processing_result: ProcessingResult, transaction_key: str) -> CategorizedTransaction:
    if processing_result.categorization_result is None:
        raise ValueError("Categorization has not been run for this batch.")
    for assignment in processing_result.categorization_result.assignments:
        if assignment.transaction_key == transaction_key:
            return assignment
    raise ValueError(f"Transaction key {transaction_key} not found.")


def build_enrichment_lookup_key(raw_description: str, canonical_merchant: str) -> str:
    normalized_description = " ".join(raw_description.lower().split())
    normalized_merchant = canonical_merchant.lower().strip()
    return hashlib.sha256(f"{normalized_merchant}|{normalized_description}".encode("utf-8")).hexdigest()[:24]


def _is_valid_enrichment(
    enrichment: WebEnrichmentResult,
    valid_categories: set[tuple[str, str]],
) -> bool:
    return (enrichment.category, enrichment.subcategory) in valid_categories


def _is_live_enrichment_candidate(category_source: str, confidence: Decimal) -> bool:
    return category_source in {"heuristic", "uncategorized"} and confidence < Decimal("0.70")


def _normalize_category_source(category_source: str) -> str:
    mapping = {
        "manual_override": "manual_override",
        "alias_match": "local_rule",
        "rule_match": "local_rule",
        "local_rule": "local_rule",
        "merchant_mapping": "merchant_mapping",
        "web_enrichment": "web_enrichment",
        "web_enrichment_cache": "web_enrichment",
        "heuristic": "heuristic",
        "uncategorized": "uncategorized",
        "opening_balance": "heuristic",
    }
    return mapping.get(category_source, category_source or "uncategorized")


def _rule_source_detail(rule: CategoryRule, canonical_merchant: str, alias_used: bool) -> str:
    base = f"Rule: {rule.name}" if rule.name else f"Rule ID {rule.rule_id or 'draft'}"
    if alias_used:
        return f"{base} after merchant normalization to {canonical_merchant}"
    return base


def _merchant_mapping_source_detail(mapping: MerchantCategoryMapping) -> str:
    target = mapping.default_category
    if mapping.default_subcategory:
        target = f"{target}/{mapping.default_subcategory}"
    return f"Merchant mapping: {mapping.canonical_merchant} -> {target}"


def _fallback_source_detail(category_source: str, payment_type: str, raw_description: str) -> str:
    if category_source == "uncategorized":
        return "No deterministic rule, merchant mapping, or enrichment matched"
    if category_source == "heuristic":
        lowered = raw_description.lower()
        if payment_type == "cash":
            return "Heuristic: payment type indicates cash"
        if payment_type == "fee" or "fee" in lowered:
            return "Heuristic: fee-like transaction"
        if "salary" in lowered or "lohn" in lowered:
            return "Heuristic: salary keyword detected"
        if "transfer" in lowered:
            return "Heuristic: transfer keyword detected"
        return "Heuristic categorization"
    return category_source.replace("_", " ").title()


def _web_enrichment_source_detail(enrichment: WebEnrichmentResult) -> str:
    business_type = f" inferred {enrichment.inferred_business_type}" if enrichment.inferred_business_type else ""
    return f"Web enrichment: {enrichment.provider_name}{business_type}".strip()


def _lookup_failure_source(web_enricher: OptionalWebMerchantEnricher) -> str:
    trace = web_enricher.last_lookup_trace or {}
    failure_category = str(trace.get("failure_category", "")).strip()
    if failure_category:
        return failure_category
    if trace.get("exception_type"):
        return "connectivity"
    return "lookup_failed"


def find_local_merchant_mapping(canonical_merchant: str) -> MerchantCategoryMapping | None:
    target = _BASELINE_MERCHANT_MAPPINGS.get(canonical_merchant)
    if target is None:
        return None
    category, subcategory = target
    return MerchantCategoryMapping(
        canonical_merchant=canonical_merchant,
        default_category=category,
        default_subcategory=subcategory,
        mapping_source="baseline_local_mapping",
        enabled=True,
    )
