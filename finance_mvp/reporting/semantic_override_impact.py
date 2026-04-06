from __future__ import annotations

import csv
from pathlib import Path

from finance_mvp.historical.semantics import classify_historical_transaction
from finance_mvp.reporting.semantic_suspects import (
    build_semantic_review_candidate_rows,
    build_semantic_suspect_row,
    build_semantic_suspect_rows,
)

IMPACT_FIELDNAMES = [
    "transaction_id",
    "batch_id",
    "posted_date",
    "amount",
    "currency",
    "description",
    "category",
    "subcategory",
    "current_financial_role",
    "overridden_financial_role",
    "override_present",
    "current_suspicion_score",
    "current_review_bucket",
    "current_review_priority_rank",
    "baseline_financial_role_without_override",
    "baseline_suspicion_score_without_override",
    "baseline_review_bucket_without_override",
    "baseline_review_priority_rank_without_override",
    "suspicion_score_delta",
    "rank_delta",
    "impact_summary",
]


def build_semantic_override_impact_payload(
    *,
    account_id: int,
    currency: str | None,
    history_rows,
    semantics_rows,
    override_rows,
) -> dict[str, object]:
    history_by_id = {int(row["historical_transaction_id"]): row for row in history_rows}
    semantics_by_id = {int(row["historical_transaction_id"]): row for row in semantics_rows}
    overrides_by_id = {int(row["historical_transaction_id"]): row for row in override_rows}

    current_suspects = build_semantic_suspect_rows(history_rows, semantics_rows, currency=currency)
    current_suspects_by_id = {int(row["transaction_id"]): row for row in current_suspects}
    current_review_candidates = build_semantic_review_candidate_rows(current_suspects)

    baseline_semantics_by_id: dict[int, dict[str, object]] = {}
    baseline_semantics_rows: list[dict[str, object]] = []
    for history_row in history_rows:
        transaction_id = int(history_row["historical_transaction_id"])
        if transaction_id in overrides_by_id:
            baseline_semantics = classify_historical_transaction(account_id, history_row).to_dict()
        else:
            current_semantics = semantics_by_id.get(transaction_id)
            if current_semantics is None:
                continue
            baseline_semantics = dict(current_semantics)
        baseline_semantics_by_id[transaction_id] = baseline_semantics
        baseline_semantics_rows.append(baseline_semantics)

    baseline_suspects = build_semantic_suspect_rows(history_rows, baseline_semantics_rows, currency=currency)
    baseline_suspects_by_id = {int(row["transaction_id"]): row for row in baseline_suspects}

    impact_rows: list[dict[str, str]] = []
    improved_score_count = 0
    improved_rank_count = 0
    moved_out_of_manual_review_required_count = 0
    current_override_candidates_count = 0

    for transaction_id in sorted(overrides_by_id):
        history_row = history_by_id.get(transaction_id)
        current_semantics = semantics_by_id.get(transaction_id)
        baseline_semantics = baseline_semantics_by_id.get(transaction_id)
        override_row = overrides_by_id[transaction_id]
        if history_row is None or current_semantics is None or baseline_semantics is None:
            continue

        current_suspect = current_suspects_by_id.get(transaction_id) or build_semantic_suspect_row(
            history_row,
            current_semantics,
            currency=currency,
        )
        baseline_suspect = baseline_suspects_by_id.get(transaction_id) or build_semantic_suspect_row(
            history_row,
            baseline_semantics,
            currency=currency,
        )

        current_score = int(current_suspect["suspicion_score"])
        baseline_score = int(baseline_suspect["suspicion_score"])
        current_rank = current_suspect["review_priority_rank"]
        baseline_rank = baseline_suspect["review_priority_rank"]
        current_bucket = current_suspect["review_bucket"]
        baseline_bucket = baseline_suspect["review_bucket"]

        if current_score < baseline_score:
            improved_score_count += 1
        if _rank_improved(current_rank, baseline_rank):
            improved_rank_count += 1
        if baseline_bucket == "manual_review_required" and current_bucket != "manual_review_required":
            moved_out_of_manual_review_required_count += 1
        if current_bucket in {"manual_review_required", "likely_ok_but_high_value"}:
            current_override_candidates_count += 1

        impact_rows.append(
            {
                "transaction_id": str(transaction_id),
                "batch_id": str(history_row["first_seen_batch_id"]),
                "posted_date": str(history_row["booking_date"] or history_row["value_date"] or history_row["trade_date"] or ""),
                "amount": f"{float(history_row['signed_amount']):.2f}",
                "currency": str(currency or ""),
                "description": current_suspect["description"],
                "category": str(history_row["category"] or ""),
                "subcategory": str(history_row["subcategory"] or ""),
                "current_financial_role": str(current_semantics["financial_role"] or ""),
                "overridden_financial_role": str(override_row["financial_role"] or ""),
                "override_present": "true",
                "current_suspicion_score": str(current_score),
                "current_review_bucket": current_bucket,
                "current_review_priority_rank": current_rank,
                "baseline_financial_role_without_override": str(baseline_semantics["financial_role"] or ""),
                "baseline_suspicion_score_without_override": str(baseline_score),
                "baseline_review_bucket_without_override": baseline_bucket,
                "baseline_review_priority_rank_without_override": baseline_rank,
                "suspicion_score_delta": str(current_score - baseline_score),
                "rank_delta": _rank_delta(current_rank, baseline_rank),
                "impact_summary": _impact_summary(
                    current_score=current_score,
                    baseline_score=baseline_score,
                    current_bucket=current_bucket,
                    baseline_bucket=baseline_bucket,
                    current_rank=current_rank,
                    baseline_rank=baseline_rank,
                ),
            }
        )

    return {
        "impact_rows": impact_rows,
        "current_review_candidates": current_review_candidates,
        "summary": {
            "total_manual_overrides": len(override_rows),
            "overrides_included_in_report": len(impact_rows),
            "improved_suspicion_score_count": improved_score_count,
            "improved_rank_count": improved_rank_count,
            "moved_out_of_manual_review_required_count": moved_out_of_manual_review_required_count,
            "overrides_still_in_review_candidates_count": current_override_candidates_count,
        },
    }


def write_semantic_override_impact_csv(path: Path, rows: list[dict[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=IMPACT_FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)
    return path


def write_semantic_override_impact_markdown(
    path: Path,
    *,
    summary: dict[str, int],
    impact_rows: list[dict[str, str]],
    current_review_candidates: list[dict[str, str]],
) -> Path:
    lines = [
        "# Semantic Override Impact Report",
        "",
        "## Executive summary",
        "",
        f"- total manual overrides currently stored: `{summary['total_manual_overrides']}`",
        f"- overrides included in the impact report: `{summary['overrides_included_in_report']}`",
        f"- overrides with lower suspicion score after override: `{summary['improved_suspicion_score_count']}`",
        f"- overrides with lower priority rank after override: `{summary['improved_rank_count']}`",
        f"- overrides moved out of `manual_review_required`: `{summary['moved_out_of_manual_review_required_count']}`",
        f"- overrides still present in `semantic_review_candidates.csv`: `{summary['overrides_still_in_review_candidates_count']}`",
        "",
        "## Applied override table",
        "",
        "| transaction_id | description | baseline role | current role | baseline score | current score | baseline bucket | current bucket | baseline rank | current rank | impact |",
        "| --- | --- | --- | --- | ---: | ---: | --- | --- | ---: | ---: | --- |",
    ]
    for row in impact_rows:
        lines.append(
            "| {transaction_id} | {description} | {baseline_financial_role_without_override} | {current_financial_role} | "
            "{baseline_suspicion_score_without_override} | {current_suspicion_score} | "
            "{baseline_review_bucket_without_override} | {current_review_bucket} | "
            "{baseline_review_priority_rank_without_override} | {current_review_priority_rank} | {impact_summary} |".format(**row)
        )

    lines.extend(
        [
            "",
            "## Remaining highest-priority review candidates",
            "",
            "| rank | transaction_id | posted_date | amount | financial_role | review_bucket | description |",
            "| ---: | ---: | --- | ---: | --- | --- | --- |",
        ]
    )
    for row in current_review_candidates[:10]:
        lines.append(
            f"| {row['review_priority_rank']} | {row['transaction_id']} | {row['posted_date']} | {row['amount']} | "
            f"{row['financial_role']} | {row['review_bucket']} | {row['description']} |"
        )

    observations = _build_observations(impact_rows, current_review_candidates)
    lines.extend(["", "## Observations", ""])
    lines.extend(f"- {item}" for item in observations)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return path


def _rank_improved(current_rank: str, baseline_rank: str) -> bool:
    if baseline_rank and not current_rank:
        return True
    if not baseline_rank or not current_rank:
        return False
    return int(current_rank) > int(baseline_rank)


def _rank_delta(current_rank: str, baseline_rank: str) -> str:
    if current_rank and baseline_rank:
        return str(int(current_rank) - int(baseline_rank))
    return ""


def _impact_summary(
    *,
    current_score: int,
    baseline_score: int,
    current_bucket: str,
    baseline_bucket: str,
    current_rank: str,
    baseline_rank: str,
) -> str:
    parts: list[str] = []
    if current_score < baseline_score:
        parts.append("lower_suspicion_score")
    elif current_score > baseline_score:
        parts.append("higher_suspicion_score")
    else:
        parts.append("same_suspicion_score")

    if current_bucket != baseline_bucket:
        parts.append(f"bucket:{baseline_bucket}->{current_bucket}")
    else:
        parts.append("same_review_bucket")

    if _rank_improved(current_rank, baseline_rank):
        parts.append("lower_priority_rank")
    elif baseline_rank and current_rank and int(current_rank) < int(baseline_rank):
        parts.append("higher_priority_rank")
    elif baseline_rank == current_rank:
        parts.append("same_priority_rank")
    else:
        parts.append("rank_not_comparable")
    return ";".join(parts)


def _build_observations(
    impact_rows: list[dict[str, str]],
    current_review_candidates: list[dict[str, str]],
) -> list[str]:
    observations: list[str] = []
    low_effect_rows = [
        row for row in impact_rows if row["suspicion_score_delta"] == "0" and row["current_review_bucket"] == row["baseline_review_bucket_without_override"]
    ]
    if low_effect_rows:
        observations.append(
            "Overrides with little or no current diagnostic effect: "
            + ", ".join(f"{row['transaction_id']} ({row['description']})" for row in low_effect_rows[:5])
        )
    else:
        observations.append("All current overrides changed either suspicion score, review bucket, or rank.")

    if current_review_candidates:
        top_rows = current_review_candidates[:3]
        observations.append(
            "Highest-priority remaining candidates: "
            + ", ".join(f"{row['transaction_id']} ({row['description']})" for row in top_rows)
        )
    else:
        observations.append("No current semantic review candidates remain.")
    return observations
