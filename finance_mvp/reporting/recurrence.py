from __future__ import annotations

import csv
import json
from pathlib import Path

from finance_mvp.recurrence.models import RecurrenceAnalysis


def write_recurrence_candidates_json(path: Path, analysis: RecurrenceAnalysis) -> None:
    path.write_text(json.dumps(analysis.to_dict()["candidates"], indent=2), encoding="utf-8")


def write_recurrence_candidates_csv(path: Path, analysis: RecurrenceAnalysis) -> None:
    rows = [item.to_dict() for item in analysis.candidates]
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_recurrence_expected_comparison_csv(path: Path, analysis: RecurrenceAnalysis) -> None:
    rows = [item.to_dict() for item in analysis.comparisons]
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_recurrence_expected_comparison_markdown(path: Path, analysis: RecurrenceAnalysis) -> None:
    matched = sum(1 for item in analysis.comparisons if item.match_status in {"matched", "matched_with_variation"})
    not_found = sum(1 for item in analysis.comparisons if item.match_status == "not_found")
    card_dependent = sum(1 for item in analysis.comparisons if item.match_status == "likely_card_detail_dependent")
    ambiguous = sum(1 for item in analysis.comparisons if item.match_status in {"ambiguous", "false_positive_risk"})
    lines = [
        "# Recurrence Expected Comparison",
        "",
        f"- recurrence candidates: `{len(analysis.candidates)}`",
        f"- matched expected items: `{matched}`",
        f"- not found expected items: `{not_found}`",
        f"- likely card-detail-dependent items: `{card_dependent}`",
        f"- ambiguous or false-positive-risk items: `{ambiguous}`",
        "",
        "## Highest-confidence recurrence candidates",
        "",
    ]
    for candidate in analysis.candidates[:10]:
        lines.extend(
            [
                f"- `{candidate.recurrence_group_id}` {candidate.representative_description}",
                f"  frequency=`{candidate.suggested_frequency}` amount=`{candidate.average_amount:.2f}` confidence=`{candidate.confidence_score:.2f}`",
                f"  reasons={'; '.join(candidate.confidence_reasons)}",
            ]
        )
    lines.extend(["", "## Expected baseline comparison", ""])
    for comparison in analysis.comparisons:
        lines.extend(
            [
                f"- `{comparison.expected_label}` status=`{comparison.match_status}` matched_candidate=`{comparison.matched_candidate_id or 'none'}` confidence=`{comparison.match_confidence:.2f}`",
                f"  notes={comparison.notes or 'none'}",
            ]
        )
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
