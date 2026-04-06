from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class ExpectedRecurringBaselineItem:
    label: str
    expected_description_hint: tuple[str, ...]
    expected_amount: Decimal
    tolerance: Decimal
    expected_frequency: str
    expected_financial_role: str
    notes: str = ""
    card_detail_dependent: bool = False
    explicitly_non_recurring: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "expected_description_hint": list(self.expected_description_hint),
            "expected_amount": f"{self.expected_amount:.2f}",
            "tolerance": f"{self.tolerance:.2f}",
            "expected_frequency": self.expected_frequency,
            "expected_financial_role": self.expected_financial_role,
            "notes": self.notes,
            "card_detail_dependent": self.card_detail_dependent,
            "explicitly_non_recurring": self.explicitly_non_recurring,
        }


@dataclass(frozen=True)
class RecurrenceCandidate:
    recurrence_group_id: str
    recurrence_key: str
    representative_description: str
    financial_role: str
    category: str
    subcategory: str
    direction: str
    occurrence_count: int
    first_seen_month: str
    last_seen_month: str
    average_amount: Decimal
    min_amount: Decimal
    max_amount: Decimal
    suggested_frequency: str
    confidence_score: Decimal
    confidence_reasons: tuple[str, ...]
    bank_occurrence_count: int = 0
    card_occurrence_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "recurrence_group_id": self.recurrence_group_id,
            "recurrence_key": self.recurrence_key,
            "representative_description": self.representative_description,
            "financial_role": self.financial_role,
            "category": self.category,
            "subcategory": self.subcategory,
            "direction": self.direction,
            "occurrence_count": self.occurrence_count,
            "first_seen_month": self.first_seen_month,
            "last_seen_month": self.last_seen_month,
            "average_amount": f"{self.average_amount:.2f}",
            "min_amount": f"{self.min_amount:.2f}",
            "max_amount": f"{self.max_amount:.2f}",
            "suggested_frequency": self.suggested_frequency,
            "confidence_score": f"{self.confidence_score:.2f}",
            "confidence_reasons": list(self.confidence_reasons),
            "bank_occurrence_count": self.bank_occurrence_count,
            "card_occurrence_count": self.card_occurrence_count,
        }


@dataclass(frozen=True)
class RecurrenceBaselineComparison:
    expected_label: str
    expected_amount: Decimal
    expected_frequency: str
    matched_candidate_id: str
    match_status: str
    match_confidence: Decimal
    notes: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "expected_label": self.expected_label,
            "expected_amount": f"{self.expected_amount:.2f}",
            "expected_frequency": self.expected_frequency,
            "matched_candidate_id": self.matched_candidate_id,
            "match_status": self.match_status,
            "match_confidence": f"{self.match_confidence:.2f}",
            "notes": self.notes,
        }


@dataclass(frozen=True)
class RecurrenceAnalysis:
    candidates: tuple[RecurrenceCandidate, ...]
    comparisons: tuple[RecurrenceBaselineComparison, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": {
                "candidate_count": len(self.candidates),
                "comparison_count": len(self.comparisons),
            },
            "candidates": [item.to_dict() for item in self.candidates],
            "expected_comparison": [item.to_dict() for item in self.comparisons],
        }
