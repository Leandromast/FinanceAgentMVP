from __future__ import annotations

import re
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Iterable

from finance_mvp.historical.repository import HistoricalLedgerRepository
from finance_mvp.recurrence.baseline import EXPECTED_RECURRING_BASELINE
from finance_mvp.recurrence.models import (
    ExpectedRecurringBaselineItem,
    RecurrenceAnalysis,
    RecurrenceBaselineComparison,
    RecurrenceCandidate,
)

ZERO = Decimal("0.00")
EXCLUDED_FINANCIAL_ROLES = {
    "transfer",
    "credit_card_payment",
    "investment",
    "cash_withdrawal",
    "unknown",
}
_REFERENCE_PATTERNS = (
    (re.compile(r"\bstanding order\b", re.IGNORECASE), "standing_order"),
    (re.compile(r"\be-bill\b", re.IGNORECASE), "e_bill"),
    (re.compile(r"\bdirect debit\b", re.IGNORECASE), "direct_debit"),
    (re.compile(r"\binstant payment\b", re.IGNORECASE), "instant_payment"),
    (re.compile(r"\bcredit\b", re.IGNORECASE), "credit"),
    (re.compile(r"\bpayment order\b", re.IGNORECASE), "payment_order"),
)


@dataclass(frozen=True)
class _Occurrence:
    source_system: str
    raw_description: str
    canonical_merchant: str
    payment_type: str
    category: str
    subcategory: str
    financial_role: str
    direction: str
    month_key: str
    event_date: date
    amount: Decimal
    amount_abs: Decimal


def build_recurrence_analysis(
    bank_root,
    *,
    account_id: int,
) -> RecurrenceAnalysis:
    bank_root = Path(bank_root)
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    history_rows = repository.list_account_historical_transactions(account_id, active_only=True)
    semantics_by_id = {
        int(row["historical_transaction_id"]): str(row["financial_role"] or "")
        for row in repository.list_transaction_financial_semantics(account_id)
    }
    credit_card_settlement_count = sum(1 for role in semantics_by_id.values() if role == "credit_card_payment")
    occurrences = tuple(_build_occurrence(row, semantics_by_id) for row in history_rows)
    valid_occurrences = tuple(item for item in occurrences if item is not None) + _load_card_occurrences(bank_root)
    candidates = _build_candidates(valid_occurrences)
    comparisons = _compare_against_expected_baseline(
        valid_occurrences,
        candidates,
        credit_card_settlement_count=credit_card_settlement_count,
    )
    return RecurrenceAnalysis(candidates=candidates, comparisons=comparisons)


def _build_occurrence(row, semantics_by_id: dict[int, str]) -> _Occurrence | None:
    financial_role = semantics_by_id.get(int(row["historical_transaction_id"]), "")
    if financial_role in EXCLUDED_FINANCIAL_ROLES:
        return None
    if bool(row["excluded_from_analytics"]) or str(row["row_type"] or "") == "opening_balance":
        return None
    event_date = _coalesce_date(row["value_date"], row["booking_date"], row["trade_date"])
    if event_date is None:
        return None
    amount = Decimal(str(row["signed_amount"]))
    if amount == ZERO:
        return None
    return _Occurrence(
        source_system="bank",
        raw_description=str(row["raw_description"] or "").strip(),
        canonical_merchant=str(row["canonical_merchant"] or "").strip(),
        payment_type=str(row["payment_type"] or "").strip(),
        category=str(row["category"] or "").strip(),
        subcategory=str(row["subcategory"] or "").strip(),
        financial_role=financial_role,
        direction="inflow" if amount > ZERO else "outflow",
        month_key=event_date.strftime("%Y-%m"),
        event_date=event_date,
        amount=amount,
        amount_abs=abs(amount),
    )


def _build_candidates(occurrences: tuple[_Occurrence, ...]) -> tuple[RecurrenceCandidate, ...]:
    grouped: dict[tuple[str, ...], list[_Occurrence]] = defaultdict(list)
    for occurrence in occurrences:
        grouped[_base_group_key(occurrence)].append(occurrence)

    raw_candidates: list[RecurrenceCandidate] = []
    for group_key, items in grouped.items():
        clusters = _cluster_by_amount(items)
        for cluster in clusters:
            candidate = _build_candidate(group_key, cluster, len(clusters))
            if candidate is not None:
                raw_candidates.append(candidate)

    ordered = sorted(
        raw_candidates,
        key=lambda item: (
            -item.confidence_score,
            -item.occurrence_count,
            item.first_seen_month,
            item.representative_description.lower(),
        ),
    )
    finalized: list[RecurrenceCandidate] = []
    for index, candidate in enumerate(ordered, start=1):
        finalized.append(
            RecurrenceCandidate(
                recurrence_group_id=f"rec-{index:03d}",
                recurrence_key=candidate.recurrence_key,
                representative_description=candidate.representative_description,
                financial_role=candidate.financial_role,
                category=candidate.category,
                subcategory=candidate.subcategory,
                direction=candidate.direction,
                occurrence_count=candidate.occurrence_count,
                first_seen_month=candidate.first_seen_month,
                last_seen_month=candidate.last_seen_month,
                average_amount=candidate.average_amount,
                min_amount=candidate.min_amount,
                max_amount=candidate.max_amount,
                suggested_frequency=candidate.suggested_frequency,
                confidence_score=candidate.confidence_score,
                confidence_reasons=candidate.confidence_reasons,
                bank_occurrence_count=candidate.bank_occurrence_count,
                card_occurrence_count=candidate.card_occurrence_count,
            )
        )
    return tuple(finalized)


def _base_group_key(occurrence: _Occurrence) -> tuple[str, ...]:
    merchant_basis = _normalize_text(occurrence.canonical_merchant) or _normalize_description(occurrence.raw_description)
    context = _description_context(occurrence.raw_description, occurrence.payment_type)
    category = _normalize_text(occurrence.category) or "uncategorized"
    subcategory = _normalize_text(occurrence.subcategory)
    return (
        occurrence.financial_role,
        occurrence.direction,
        category,
        subcategory,
        merchant_basis,
        context,
    )


def _cluster_by_amount(items: Iterable[_Occurrence]) -> tuple[tuple[_Occurrence, ...], ...]:
    clusters: list[list[_Occurrence]] = []
    for item in sorted(items, key=lambda current: (current.amount_abs, current.event_date)):
        matched_cluster: list[_Occurrence] | None = None
        for cluster in clusters:
            average = sum(entry.amount_abs for entry in cluster) / Decimal(len(cluster))
            tolerance = max(Decimal("5.00"), average * Decimal("0.08"))
            if abs(item.amount_abs - average) <= tolerance:
                matched_cluster = cluster
                break
        if matched_cluster is None:
            clusters.append([item])
        else:
            matched_cluster.append(item)
    return tuple(tuple(cluster) for cluster in clusters)


def _build_candidate(
    group_key: tuple[str, ...],
    cluster: tuple[_Occurrence, ...],
    cluster_count: int,
) -> RecurrenceCandidate | None:
    months = sorted({item.month_key for item in cluster})
    if len(months) < 2:
        return None

    frequency = _suggest_frequency(months)
    if frequency == "unknown":
        return None

    amounts = [item.amount_abs for item in cluster]
    representative = Counter(item.raw_description for item in cluster).most_common(1)[0][0]
    confidence_score, confidence_reasons = _score_candidate(
        cluster,
        distinct_month_count=len(months),
        frequency=frequency,
        cluster_count=cluster_count,
    )
    return RecurrenceCandidate(
        recurrence_group_id="",
        recurrence_key="|".join(group_key),
        representative_description=representative,
        financial_role=cluster[0].financial_role,
        category=cluster[0].category,
        subcategory=cluster[0].subcategory,
        direction=cluster[0].direction,
        occurrence_count=len(cluster),
        first_seen_month=months[0],
        last_seen_month=months[-1],
        average_amount=sum(amounts) / Decimal(len(amounts)),
        min_amount=min(amounts),
        max_amount=max(amounts),
        suggested_frequency=frequency,
        confidence_score=confidence_score,
        confidence_reasons=tuple(confidence_reasons),
        bank_occurrence_count=sum(1 for item in cluster if item.source_system == "bank"),
        card_occurrence_count=sum(1 for item in cluster if item.source_system == "card"),
    )


def _load_card_occurrences(bank_root: Path) -> tuple[_Occurrence, ...]:
    cards_root_candidates = [bank_root / "cards", bank_root.parent / "cards"]
    cards_root = next(
        (
            candidate
            for candidate in cards_root_candidates
            if (candidate / "cards.sqlite3").exists() and (candidate / "card_categorization.sqlite3").exists()
        ),
        None,
    )
    if cards_root is None:
        return ()

    connection = sqlite3.connect(cards_root / "cards.sqlite3")
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("ATTACH DATABASE ? AS card_cat", ((cards_root / "card_categorization.sqlite3").as_posix(),))
        rows = connection.execute(
            """
            SELECT
                ct.raw_description,
                ca.canonical_merchant,
                ca.payment_type,
                ca.category,
                ca.subcategory,
                ct.row_type,
                ct.signed_amount,
                ct.booking_date,
                ct.purchase_date
            FROM card_transactions ct
            JOIN card_statements cs
                ON cs.card_statement_id = ct.first_seen_statement_id
            JOIN card_cat.category_assignments ca
                ON ca.batch_date = cs.statement_key
               AND ca.source_row_number = ct.source_row_number
            WHERE COALESCE(ca.excluded_from_categorization, 0) = 0
              AND COALESCE(ca.needs_review, 0) = 0
              AND LOWER(COALESCE(ca.category_source, '')) <> 'uncategorized'
              AND ct.row_type IN ('purchase', 'refund', 'fee')
            ORDER BY COALESCE(ct.booking_date, ct.purchase_date), ct.card_transaction_id
            """
        ).fetchall()
    finally:
        connection.close()

    occurrences: list[_Occurrence] = []
    for row in rows:
        event_date = _coalesce_date(row["purchase_date"], row["booking_date"])
        if event_date is None:
            continue
        amount = Decimal(str(row["signed_amount"]))
        if amount == ZERO:
            continue
        financial_role = _card_financial_role(str(row["row_type"] or ""), amount)
        if financial_role in EXCLUDED_FINANCIAL_ROLES:
            continue
        occurrences.append(
            _Occurrence(
                source_system="card",
                raw_description=str(row["raw_description"] or "").strip(),
                canonical_merchant=str(row["canonical_merchant"] or "").strip(),
                payment_type=str(row["payment_type"] or "").strip(),
                category=str(row["category"] or "").strip(),
                subcategory=str(row["subcategory"] or "").strip(),
                financial_role=financial_role,
                direction="inflow" if amount > ZERO else "outflow",
                month_key=event_date.strftime("%Y-%m"),
                event_date=event_date,
                amount=amount,
                amount_abs=abs(amount),
            )
        )
    return tuple(occurrences)


def _card_financial_role(row_type: str, amount: Decimal) -> str:
    normalized = row_type.strip().lower()
    if normalized == "refund" or amount > ZERO:
        return "refund"
    if normalized == "fee":
        return "fee"
    return "expense"


def _score_candidate(
    cluster: tuple[_Occurrence, ...],
    *,
    distinct_month_count: int,
    frequency: str,
    cluster_count: int,
) -> tuple[Decimal, list[str]]:
    amounts = [item.amount_abs for item in cluster]
    average = sum(amounts) / Decimal(len(amounts))
    dispersion = ZERO if average == ZERO else (max(amounts) - min(amounts)) / average
    score = Decimal("0.25")
    reasons: list[str] = [f"{distinct_month_count} distinct months observed"]

    if frequency == "monthly":
        score += Decimal("0.20")
        reasons.append("cadence is monthly")
    elif frequency == "semiannual":
        score += Decimal("0.18")
        reasons.append("cadence is semiannual")

    if distinct_month_count >= 6:
        score += Decimal("0.22")
        reasons.append("appears across at least six months")
    elif distinct_month_count >= 4:
        score += Decimal("0.15")
        reasons.append("appears across at least four months")
    else:
        score += Decimal("0.08")
        reasons.append("early recurrence signal across two or three months")

    if dispersion <= Decimal("0.01"):
        score += Decimal("0.16")
        reasons.append("amount is highly stable")
    elif dispersion <= Decimal("0.04"):
        score += Decimal("0.10")
        reasons.append("amount stays within a narrow range")
    elif dispersion <= Decimal("0.10"):
        score += Decimal("0.04")
        reasons.append("amount variation remains within expected tolerance")
    else:
        score -= Decimal("0.08")
        reasons.append("amount varies materially across observations")

    context = _description_context(cluster[0].raw_description, cluster[0].payment_type)
    if context in {"salary", "standing_order", "e_bill", "direct_debit"}:
        score += Decimal("0.05")
        reasons.append(f"payment context strengthens recurrence ({context})")

    month_occurrence_counts = Counter(item.month_key for item in cluster)
    if any(count > 1 for count in month_occurrence_counts.values()):
        score -= Decimal("0.10")
        reasons.append("multiple observations in the same month increase ambiguity")

    if cluster_count > 1:
        score -= Decimal("0.05")
        reasons.append("merchant family contains multiple amount clusters")

    bounded = max(Decimal("0.01"), min(Decimal("0.99"), score))
    return (bounded.quantize(Decimal("0.01")), reasons)


def _suggest_frequency(months: list[str]) -> str:
    indices = [_month_index(item) for item in months]
    gaps = [current - previous for previous, current in zip(indices, indices[1:])]
    if not gaps:
        return "unknown"
    if all(1 <= gap <= 2 for gap in gaps):
        return "monthly"
    if all(5 <= gap <= 7 for gap in gaps):
        return "semiannual"
    if median(gaps) <= 2 and max(gaps) <= 3:
        return "monthly"
    return "unknown"


def _compare_against_expected_baseline(
    occurrences: tuple[_Occurrence, ...],
    candidates: tuple[RecurrenceCandidate, ...],
    *,
    credit_card_settlement_count: int,
) -> tuple[RecurrenceBaselineComparison, ...]:
    comparisons: list[RecurrenceBaselineComparison] = []
    for item in EXPECTED_RECURRING_BASELINE:
        comparisons.append(
            _compare_baseline_item(
                item,
                occurrences=occurrences,
                candidates=candidates,
                credit_card_settlement_count=credit_card_settlement_count,
            )
        )
    return tuple(comparisons)


def _compare_baseline_item(
    baseline_item: ExpectedRecurringBaselineItem,
    *,
    occurrences: tuple[_Occurrence, ...],
    candidates: tuple[RecurrenceCandidate, ...],
    credit_card_settlement_count: int,
) -> RecurrenceBaselineComparison:
    hint_hits = [
        occurrence
        for occurrence in occurrences
        if _baseline_hint_matches(baseline_item, occurrence.raw_description, occurrence.canonical_merchant)
    ]
    known_other_baseline_hits = [
        occurrence
        for occurrence in hint_hits
        if _matches_other_expected_baseline(occurrence, current_baseline_item=baseline_item)
    ]
    unprotected_hint_hits = [
        occurrence
        for occurrence in hint_hits
        if not _matches_explicit_non_recurring_baseline(occurrence)
        and not _matches_other_expected_baseline(occurrence, current_baseline_item=baseline_item)
    ]
    protected_non_recurring_hits_present = len(unprotected_hint_hits) != len(hint_hits)
    protected_other_baseline_hits_present = bool(known_other_baseline_hits)
    observed_hits = [
        occurrence
        for occurrence in unprotected_hint_hits
        if _amount_is_near(
            baseline_item.expected_amount,
            occurrence.amount_abs,
            baseline_item.tolerance * Decimal("2.0"),
        )
    ]
    merchant_family_ambiguity = len(unprotected_hint_hits) > len(observed_hits)
    scored_candidates = [
        (_candidate_match_score(baseline_item, candidate), candidate)
        for candidate in candidates
    ]
    scored_candidates = [(score, candidate) for score, candidate in scored_candidates if score > Decimal("0.00")]
    scored_candidates.sort(key=lambda item: (item[0], item[1].confidence_score), reverse=True)
    best_score, best_candidate = scored_candidates[0] if scored_candidates else (Decimal("0.00"), None)

    if baseline_item.explicitly_non_recurring:
        notes = "Explicitly known one-off item; recurrence engine should keep excluding it."
        if observed_hits:
            notes += f" Observed {len(observed_hits)} matching row(s) without promoting them to recurring."
        if best_candidate is not None and _amount_is_near(
            baseline_item.expected_amount, best_candidate.average_amount, baseline_item.tolerance
        ):
            return RecurrenceBaselineComparison(
                expected_label=baseline_item.label,
                expected_amount=baseline_item.expected_amount,
                expected_frequency=baseline_item.expected_frequency,
                matched_candidate_id=best_candidate.recurrence_group_id,
                match_status="false_positive_risk",
                match_confidence=best_score.quantize(Decimal("0.01")),
                notes=notes + " Candidate overlaps a protected one-off amount cluster.",
            )
        return RecurrenceBaselineComparison(
            expected_label=baseline_item.label,
            expected_amount=baseline_item.expected_amount,
            expected_frequency=baseline_item.expected_frequency,
            matched_candidate_id="",
            match_status="not_found",
            match_confidence=Decimal("0.99") if observed_hits else Decimal("0.60"),
            notes=notes,
        )

    if best_candidate is not None and best_score >= Decimal("0.55"):
        notes = baseline_item.notes
        candidate_has_cluster_ambiguity = "multiple amount clusters" in " ".join(best_candidate.confidence_reasons).lower()
        effective_candidate_ambiguity = candidate_has_cluster_ambiguity and not (
            protected_non_recurring_hits_present or protected_other_baseline_hits_present
        )
        if effective_candidate_ambiguity or merchant_family_ambiguity:
            notes = (notes + " " if notes else "") + "Detected candidate sits inside an ambiguous merchant family."
        amount_near = _amount_is_near(
            baseline_item.expected_amount,
            best_candidate.average_amount,
            baseline_item.tolerance,
        )
        if (
            amount_near
            and best_candidate.suggested_frequency == baseline_item.expected_frequency
            and best_score >= Decimal("0.80")
            and not (effective_candidate_ambiguity or merchant_family_ambiguity)
        ):
            status = "matched"
        elif amount_near and (observed_hits or "ambiguous" in notes.lower() or "multiple amount clusters" in notes.lower()):
            status = "matched_with_variation"
        elif observed_hits:
            status = "ambiguous"
        else:
            status = "ambiguous"
        return RecurrenceBaselineComparison(
            expected_label=baseline_item.label,
            expected_amount=baseline_item.expected_amount,
            expected_frequency=baseline_item.expected_frequency,
            matched_candidate_id=best_candidate.recurrence_group_id,
            match_status=status,
            match_confidence=best_score.quantize(Decimal("0.01")),
            notes=notes.strip(),
        )

    if observed_hits:
        return RecurrenceBaselineComparison(
            expected_label=baseline_item.label,
            expected_amount=baseline_item.expected_amount,
            expected_frequency=baseline_item.expected_frequency,
            matched_candidate_id="",
            match_status="ambiguous",
            match_confidence=Decimal("0.45"),
            notes=(
                f"{baseline_item.notes} Observed {len(observed_hits)} matching transaction(s), "
                "but cadence or amount stability is still insufficient."
            ).strip(),
        )

    if baseline_item.card_detail_dependent and credit_card_settlement_count > 0:
        return RecurrenceBaselineComparison(
            expected_label=baseline_item.label,
            expected_amount=baseline_item.expected_amount,
            expected_frequency=baseline_item.expected_frequency,
            matched_candidate_id="",
            match_status="likely_card_detail_dependent",
            match_confidence=Decimal("0.35"),
            notes=(baseline_item.notes + " Bank-level data currently contains card-settlement activity but no direct match.").strip(),
        )

    return RecurrenceBaselineComparison(
        expected_label=baseline_item.label,
        expected_amount=baseline_item.expected_amount,
        expected_frequency=baseline_item.expected_frequency,
        matched_candidate_id="",
        match_status="not_found",
        match_confidence=Decimal("0.20"),
        notes=baseline_item.notes,
    )


def _candidate_match_score(
    baseline_item: ExpectedRecurringBaselineItem,
    candidate: RecurrenceCandidate,
) -> Decimal:
    score = Decimal("0.00")
    searchable = " ".join(
        (
            candidate.representative_description,
            candidate.category,
            candidate.subcategory,
            candidate.recurrence_key,
        )
    ).lower()
    matched_hints = sum(1 for hint in baseline_item.expected_description_hint if hint.lower() in searchable)
    if matched_hints:
        score += Decimal("0.25") + min(Decimal("0.20"), Decimal("0.05") * matched_hints)
    if candidate.financial_role == baseline_item.expected_financial_role:
        score += Decimal("0.15")
    if candidate.suggested_frequency == baseline_item.expected_frequency:
        score += Decimal("0.15")
    elif candidate.suggested_frequency != "unknown":
        score += Decimal("0.05")
    if _amount_is_near(baseline_item.expected_amount, candidate.average_amount, baseline_item.tolerance):
        score += Decimal("0.25")
    elif _amount_is_near(baseline_item.expected_amount, candidate.average_amount, baseline_item.tolerance * Decimal("2.0")):
        score += Decimal("0.10")
    score += candidate.confidence_score * Decimal("0.20")
    return min(Decimal("0.99"), score)


def _baseline_hint_matches(
    baseline_item: ExpectedRecurringBaselineItem,
    raw_description: str,
    canonical_merchant: str,
) -> bool:
    searchable = f"{raw_description} {canonical_merchant}".lower()
    return any(hint.lower() in searchable for hint in baseline_item.expected_description_hint)


def _amount_is_near(expected: Decimal, actual: Decimal, tolerance: Decimal) -> bool:
    return abs(expected - actual) <= tolerance


def _matches_explicit_non_recurring_baseline(occurrence: _Occurrence) -> bool:
    for baseline_item in EXPECTED_RECURRING_BASELINE:
        if not baseline_item.explicitly_non_recurring:
            continue
        if not _baseline_hint_matches(baseline_item, occurrence.raw_description, occurrence.canonical_merchant):
            continue
        if _amount_is_near(baseline_item.expected_amount, occurrence.amount_abs, baseline_item.tolerance):
            return True
    return False


def _matches_other_expected_baseline(
    occurrence: _Occurrence,
    *,
    current_baseline_item: ExpectedRecurringBaselineItem,
) -> bool:
    for baseline_item in EXPECTED_RECURRING_BASELINE:
        if baseline_item.label == current_baseline_item.label or baseline_item.explicitly_non_recurring:
            continue
        if not _baseline_hint_matches(baseline_item, occurrence.raw_description, occurrence.canonical_merchant):
            continue
        if _amount_is_near(baseline_item.expected_amount, occurrence.amount_abs, baseline_item.tolerance):
            return True
    return False


def _coalesce_date(*values: object) -> date | None:
    for value in values:
        if not value:
            continue
        return date.fromisoformat(str(value))
    return None


def _normalize_text(value: str) -> str:
    return " ".join(str(value or "").lower().split())


def _normalize_description(value: str) -> str:
    lowered = _normalize_text(value)
    lowered = re.sub(r"transaction no\.\s*[a-z0-9]+", "", lowered)
    lowered = re.sub(r"reference no\.\s*[^|;]+", "", lowered)
    lowered = re.sub(r"account no\.\s*iban:\s*[^|;]+", "", lowered)
    lowered = re.sub(r"costs:\s*[^|;]+", "", lowered)
    lowered = re.sub(r"reason for payment:\s*[^|;]+", "", lowered)
    lowered = re.sub(r"[^a-z0-9]+", " ", lowered)
    return " ".join(lowered.split())


def _description_context(raw_description: str, payment_type: str) -> str:
    if _normalize_text(payment_type) == "salary":
        return "salary"
    for pattern, label in _REFERENCE_PATTERNS:
        if pattern.search(raw_description):
            return label
    return _normalize_text(payment_type) or "other"


def _month_index(value: str) -> int:
    year_text, month_text = value.split("-")
    return int(year_text) * 12 + int(month_text)
