from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from finance_mvp.cards.models import CardCategorizationResult, CardCategorizedTransaction, CardCsvRow, CardProcessingResult
from finance_mvp.categorization.heuristics import build_recurring_rule_match, detect_recurring_merchants
from finance_mvp.categorization.merchant_normalizer import normalize_merchant
from finance_mvp.categorization.repository import CategorizationRepository
from finance_mvp.categorization.rule_engine import fallback_category_for_transaction, match_rule
from finance_mvp.categorization.services import find_local_merchant_mapping
from finance_mvp.categorization.web_enrichment import OptionalWebMerchantEnricher, build_default_web_enricher
from finance_mvp.domain.models import NormalizedTransaction


_CARD_MERCHANT_CATEGORY_MAPPINGS: tuple[tuple[tuple[str, ...], tuple[str, str]], ...] = (
    (("grocery", "supermarket"), ("Groceries", "")),
    (("food and drink", "restaurant", "fast-food", "caterers", "eating places", "coffee"), ("Dining", "")),
    (("rail", "commuter transportation", "passenger railways"), ("Transport", "Public Transport")),
    (("parking", "garages", "auto"), ("Transport", "Parking")),
    (("hotel",), ("Transport", "Travel")),
    (("digital goods",), ("Shopping", "Digital")),
    (("shopping", "catalog merchants"), ("Shopping", "")),
    (("health", "beauty", "spa"), ("Health", "")),
)


def categorize_cards(cards_root: Path) -> tuple[CardProcessingResult, ...]:
    from finance_mvp.cards.service import ingest_cards

    results = ingest_cards(cards_root)
    categorized_results: list[CardProcessingResult] = []
    for result in results:
        categorized_results.append(categorize_card_processing_result(result, cards_root))
    return tuple(categorized_results)


def categorize_card_processing_result(
    result: CardProcessingResult,
    cards_root: Path,
    *,
    allow_live_web_review_lookup: bool | None = None,
    review_web_enricher: OptionalWebMerchantEnricher | None = None,
) -> CardProcessingResult:
    database_path = cards_root / "card_categorization.sqlite3"
    repository = CategorizationRepository(database_path)
    rules = repository.fetch_rules()
    assignments: list[CardCategorizedTransaction] = []

    normalized_rows = tuple(_to_categorization_transaction(row) for row in result.transactions)
    merchant_results = tuple(_normalize_card_merchant(row) for row in result.transactions)
    recurring_merchants = detect_recurring_merchants(
        normalized_rows,
        tuple(item[0] for item in merchant_results),
    )

    for row, normalized_row, merchant_info in zip(result.transactions, normalized_rows, merchant_results, strict=False):
        transaction_key = build_card_transaction_key(result.metadata.statement_key, row)
        existing_assignment = repository.fetch_assignment(transaction_key)
        alias = repository.fetch_alias(row.raw_description)
        canonical_merchant = alias[0] if alias else merchant_info[0]
        payment_type = alias[1] if alias and alias[1] else merchant_info[1]
        if existing_assignment is not None and bool(existing_assignment["user_override"]):
            assignment = _assignment_from_existing(result, row, transaction_key, existing_assignment)
        else:
            assignment = _build_card_assignment(
                result=result,
                row=row,
                normalized_row=normalized_row,
                canonical_merchant=canonical_merchant,
                payment_type=payment_type,
                rules=rules,
                repository=repository,
                transaction_key=transaction_key,
                is_recurring_candidate=canonical_merchant in recurring_merchants,
            )
        assignments.append(assignment)
        repository.upsert_assignment(_assignment_payload(result.metadata.statement_key, row, assignment))

    categorized_result = CardCategorizationResult(assignments=tuple(assignments), database_path=database_path)
    categorized_processing_result = replace(result, categorization_result=categorized_result)

    from finance_mvp.cards.reporting import write_card_processing_outputs
    from finance_mvp.categorization.web_review import run_automatic_card_review_pipeline

    write_card_processing_outputs(categorized_processing_result)
    active_review_enricher = review_web_enricher or build_default_web_enricher()
    if allow_live_web_review_lookup is None:
        allow_live_web_review_lookup = review_web_enricher is not None and active_review_enricher.lookup_client is not None
    run_automatic_card_review_pipeline(
        cards_root,
        categorized_processing_result,
        web_enricher=active_review_enricher,
        allow_live_lookup=allow_live_web_review_lookup,
    )
    return categorized_processing_result


def summarize_card_categorization_results(results: tuple[CardProcessingResult, ...]) -> dict[str, object]:
    total_rows = 0
    eligible_rows = 0
    excluded_rows = 0
    uncategorized_rows = 0
    source_counts: Counter[str] = Counter()
    uncategorized_descriptions: Counter[str] = Counter()
    output_paths: list[str] = []
    for result in results:
        categorization = result.categorization_result
        if categorization is None:
            continue
        total_rows += len(categorization.assignments)
        eligible_rows += categorization.eligible_row_count()
        excluded_rows += categorization.excluded_row_count()
        uncategorized_rows += categorization.uncategorized_row_count()
        source_counts.update(categorization.source_summary_counts())
        for assignment in categorization.assignments:
            if assignment.eligible_for_categorization and assignment.category == "Other" and assignment.subcategory == "Uncategorized":
                uncategorized_descriptions[assignment.canonical_merchant or assignment.description] += 1
        output_paths.append((result.output_directory / "categorized_card_transactions.csv").as_posix())
        output_paths.append((result.output_directory / "card_categorization_report.json").as_posix())
        output_paths.append((result.output_directory / "categorization_review_queue.csv").as_posix())
    return {
        "statement_count": len(results),
        "total_rows": total_rows,
        "eligible_rows": eligible_rows,
        "excluded_rows": excluded_rows,
        "uncategorized_rows": uncategorized_rows,
        "source_counts": dict(source_counts),
        "top_uncategorized": [
            {"description": description, "count": count}
            for description, count in uncategorized_descriptions.most_common(10)
        ],
        "output_paths": output_paths,
    }


def build_card_transaction_key(statement_key: str, row: CardCsvRow) -> str:
    raw = "|".join(
        [
            statement_key,
            str(row.source_row_number),
            row.booking_date.isoformat() if row.booking_date else "",
            row.purchase_date.isoformat() if row.purchase_date else "",
            row.cardholder_name or "",
            row.raw_description,
            f"{row.signed_amount:.2f}",
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _assignment_from_existing(
    result: CardProcessingResult,
    row: CardCsvRow,
    transaction_key: str,
    existing_assignment,
) -> CardCategorizedTransaction:
    return CardCategorizedTransaction(
        transaction_key=transaction_key,
        issuer_name=row.issuer_name,
        statement_key=result.metadata.statement_key,
        cardholder_name=row.cardholder_name,
        booking_date=row.booking_date,
        transaction_date=row.purchase_date,
        description=row.description,
        raw_description=row.raw_description,
        amount=row.amount,
        signed_amount=row.signed_amount,
        currency=row.currency,
        row_type=row.row_type,
        canonical_merchant=existing_assignment["canonical_merchant"],
        payment_type=existing_assignment["payment_type"],
        category=existing_assignment["category"],
        subcategory=existing_assignment["subcategory"],
        category_confidence=Decimal(existing_assignment["category_confidence"]),
        categorization_source=existing_assignment["category_source"],
        categorization_reason=existing_assignment["source_detail"] or "Manual edit by user",
        eligible_for_categorization=_is_row_type_eligible(row.row_type),
        excluded_from_normal_spending=_is_row_type_excluded(row.row_type),
        needs_review=bool(existing_assignment["needs_review"]),
    )


def _build_card_assignment(
    *,
    result: CardProcessingResult,
    row: CardCsvRow,
    normalized_row: NormalizedTransaction,
    canonical_merchant: str,
    payment_type: str,
    rules,
    repository: CategorizationRepository,
    transaction_key: str,
    is_recurring_candidate: bool,
) -> CardCategorizedTransaction:
    if row.row_type == "opening_balance":
        return _explicit_row_type_assignment(
            result,
            row,
            transaction_key,
            canonical_merchant or "Balance brought forward",
            payment_type,
            category="Transfers",
            subcategory="Opening Balance",
            reason="Opening balance row excluded from economic card categorization",
        )
    if row.row_type == "payment":
        return _explicit_row_type_assignment(
            result,
            row,
            transaction_key,
            canonical_merchant,
            payment_type,
            category="Transfers",
            subcategory="",
            reason="Statement payment row excluded from normal card-spend categorization",
        )
    if row.row_type == "adjustment":
        return _explicit_row_type_assignment(
            result,
            row,
            transaction_key,
            canonical_merchant,
            payment_type,
            category="Other",
            subcategory="Adjustment",
            reason="Adjustment row handled conservatively and excluded from normal card-spend categorization",
        )

    matched_rule = match_rule(normalized_row, canonical_merchant, payment_type, rules, is_recurring_candidate)
    if matched_rule is not None:
        category = matched_rule.category
        subcategory = matched_rule.subcategory
        confidence = matched_rule.confidence
        source = "local_rule"
        reason = matched_rule.name or f"Rule ID {matched_rule.rule_id or 'draft'}"
    else:
        merchant_mapping = repository.fetch_merchant_mapping(canonical_merchant)
        baseline_mapping = find_local_merchant_mapping(canonical_merchant) if merchant_mapping is None else None
        if merchant_mapping is not None and merchant_mapping.enabled:
            category = merchant_mapping.default_category
            subcategory = merchant_mapping.default_subcategory
            confidence = Decimal("0.88")
            source = "merchant_mapping"
            reason = f"Merchant mapping: {canonical_merchant}"
            repository.touch_merchant_mapping_usage(canonical_merchant)
        elif baseline_mapping is not None:
            category = baseline_mapping.default_category
            subcategory = baseline_mapping.default_subcategory
            confidence = Decimal("0.86")
            source = "merchant_mapping"
            reason = f"Baseline merchant mapping: {canonical_merchant}"
        else:
            recurring_match = build_recurring_rule_match(
                normalized_row,
                canonical_merchant,
                {canonical_merchant} if is_recurring_candidate else set(),
            )
            if recurring_match is not None:
                category, subcategory, confidence, reason = recurring_match
                source = "heuristic"
            else:
                merchant_category_match = _fallback_from_card_merchant_categories(row)
                if merchant_category_match is not None:
                    category, subcategory, confidence, reason = merchant_category_match
                    source = "heuristic"
                else:
                    category, subcategory, confidence, source = fallback_category_for_transaction(normalized_row, payment_type)
                    reason = _card_reason_for_fallback(source, row, payment_type)

    if row.row_type == "refund":
        reason = f"{reason}; refund row preserved explicitly via row_type=refund"

    return CardCategorizedTransaction(
        transaction_key=transaction_key,
        issuer_name=row.issuer_name,
        statement_key=result.metadata.statement_key,
        cardholder_name=row.cardholder_name,
        booking_date=row.booking_date,
        transaction_date=row.purchase_date,
        description=row.description,
        raw_description=row.raw_description,
        amount=row.amount,
        signed_amount=row.signed_amount,
        currency=row.currency,
        row_type=row.row_type,
        canonical_merchant=canonical_merchant,
        payment_type=payment_type,
        category=category,
        subcategory=subcategory,
        category_confidence=confidence,
        categorization_source=source,
        categorization_reason=reason,
        eligible_for_categorization=True,
        excluded_from_normal_spending=False,
        needs_review=source == "uncategorized" or confidence < Decimal("0.70"),
    )


def _explicit_row_type_assignment(
    result: CardProcessingResult,
    row: CardCsvRow,
    transaction_key: str,
    canonical_merchant: str,
    payment_type: str,
    *,
    category: str,
    subcategory: str,
    reason: str,
) -> CardCategorizedTransaction:
    return CardCategorizedTransaction(
        transaction_key=transaction_key,
        issuer_name=row.issuer_name,
        statement_key=result.metadata.statement_key,
        cardholder_name=row.cardholder_name,
        booking_date=row.booking_date,
        transaction_date=row.purchase_date,
        description=row.description,
        raw_description=row.raw_description,
        amount=row.amount,
        signed_amount=row.signed_amount,
        currency=row.currency,
        row_type=row.row_type,
        canonical_merchant=canonical_merchant,
        payment_type=payment_type,
        category=category,
        subcategory=subcategory,
        category_confidence=Decimal("1.00"),
        categorization_source="row_type_exclusion",
        categorization_reason=reason,
        eligible_for_categorization=False,
        excluded_from_normal_spending=True,
        needs_review=False,
    )


def _assignment_payload(statement_key: str, row: CardCsvRow, assignment: CardCategorizedTransaction) -> dict[str, object]:
    return {
        "transaction_key": assignment.transaction_key,
        "batch_date": statement_key,
        "source_row_number": row.source_row_number,
        "transaction_number": row.card_number_mask,
        "raw_description": assignment.raw_description,
        "canonical_merchant": assignment.canonical_merchant,
        "payment_type": assignment.payment_type,
        "category": assignment.category,
        "subcategory": assignment.subcategory,
        "category_confidence": f"{assignment.category_confidence:.2f}",
        "category_source": assignment.categorization_source,
        "source_detail": assignment.categorization_reason,
        "rule_id": None,
        "rule_name": "",
        "user_override": 0,
        "needs_review": 1 if assignment.needs_review else 0,
        "excluded_from_categorization": 0 if assignment.eligible_for_categorization else 1,
        "is_recurring_candidate": 0,
        "enrichment_status": "not_applicable",
        "enrichment_source": "",
        "enrichment_confidence": None,
        "inferred_website": "",
        "inferred_business_type": "",
    }


def _normalize_card_merchant(row: CardCsvRow) -> tuple[str, str]:
    description = row.merchant or row.description or row.raw_description
    normalized_row = NormalizedTransaction(
        source_row_number=row.source_row_number,
        booking_date=row.booking_date,
        value_date=row.purchase_date,
        trade_date=row.purchase_date,
        raw_description=description,
        counterparty_guess=row.merchant or row.description,
        debit=abs(row.signed_amount) if row.signed_amount < 0 else Decimal("0.00"),
        credit=row.signed_amount if row.signed_amount > 0 else Decimal("0.00"),
        signed_amount=row.signed_amount,
        running_balance=None,
        row_type=_normalize_row_type_for_bank_categorizer(row.row_type),
        transaction_number=row.card_number_mask,
        excluded_from_analytics=False,
        original_order_index=row.original_order_index,
    )
    merchant_result = normalize_merchant(normalized_row)
    payment_type = _resolve_card_payment_type(row.row_type, merchant_result.payment_type)
    return (merchant_result.canonical_merchant, payment_type)


def _to_categorization_transaction(row: CardCsvRow) -> NormalizedTransaction:
    return NormalizedTransaction(
        source_row_number=row.source_row_number,
        booking_date=row.booking_date,
        value_date=row.purchase_date,
        trade_date=row.purchase_date,
        raw_description=row.raw_description,
        counterparty_guess=row.merchant or row.description,
        debit=abs(row.signed_amount) if row.signed_amount < 0 else Decimal("0.00"),
        credit=row.signed_amount if row.signed_amount > 0 else Decimal("0.00"),
        signed_amount=row.signed_amount,
        running_balance=None,
        row_type=_normalize_row_type_for_bank_categorizer(row.row_type),
        transaction_number=row.card_number_mask,
        excluded_from_analytics=_is_row_type_excluded(row.row_type),
        original_order_index=row.original_order_index,
    )


def _resolve_card_payment_type(row_type: str, normalized_payment_type: str) -> str:
    if row_type == "purchase":
        return "card" if normalized_payment_type in {"transfer", "opening_balance"} else normalized_payment_type
    if row_type == "refund":
        return "card_refund"
    if row_type == "fee":
        return "fee"
    if row_type == "payment":
        return "card_payment"
    if row_type == "opening_balance":
        return "opening_balance"
    if row_type == "adjustment":
        return "adjustment"
    return normalized_payment_type or "card"


def _normalize_row_type_for_bank_categorizer(row_type: str) -> str:
    if row_type == "fee":
        return "service_fee"
    if row_type == "opening_balance":
        return "opening_balance"
    return "other"


def _is_row_type_eligible(row_type: str) -> bool:
    return row_type in {"purchase", "refund", "fee"}


def _is_row_type_excluded(row_type: str) -> bool:
    return row_type in {"payment", "opening_balance", "adjustment"}


def _fallback_from_card_merchant_categories(row: CardCsvRow) -> tuple[str, str, Decimal, str] | None:
    text = " ".join(filter(None, [row.merchant_category, row.registered_category, row.sector])).lower()
    if not text:
        return None
    for keywords, target in _CARD_MERCHANT_CATEGORY_MAPPINGS:
        if any(keyword in text for keyword in keywords):
            category, subcategory = target
            return (category, subcategory, Decimal("0.78"), f"Card merchant category hint: {text}")
    return None


def _card_reason_for_fallback(category_source: str, row: CardCsvRow, payment_type: str) -> str:
    if category_source == "uncategorized":
        return "No card rule, merchant mapping, or merchant-category fallback matched"
    if row.row_type == "fee":
        return "Card fee or surcharge fallback"
    if payment_type == "card_refund":
        return "Refund fallback based on merchant text"
    return "Card heuristic fallback"
