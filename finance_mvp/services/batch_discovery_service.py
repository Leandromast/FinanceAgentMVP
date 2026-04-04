from __future__ import annotations

from pathlib import Path

from finance_mvp.domain.models import BatchDiscoverySnapshot
from finance_mvp.parser.batch_discovery import inspect_batch_discovery


def get_batch_discovery_snapshot(bank_root: Path) -> BatchDiscoverySnapshot:
    snapshot = inspect_batch_discovery(bank_root)
    write_batch_discovery_report(snapshot, _report_path_for(bank_root))
    return snapshot


def get_batch_discovery_report_path(bank_root: Path) -> Path:
    return _report_path_for(bank_root)


def write_batch_discovery_report(snapshot: BatchDiscoverySnapshot, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_render_batch_discovery_report(snapshot), encoding="utf-8")


def _report_path_for(bank_root: Path) -> Path:
    return bank_root.parent / "diagnostics" / "batch_discovery_report.md"


def _render_batch_discovery_report(snapshot: BatchDiscoverySnapshot) -> str:
    lines = [
        "# Batch Discovery Report",
        "",
        f"- Configured bank root: `{snapshot.bank_root}`",
        f"- Resolved bank root: `{snapshot.resolved_bank_root}`",
        f"- Latest valid batch: `{snapshot.latest_valid_batch.batch_date if snapshot.latest_valid_batch else 'None'}`",
        f"- Valid batch count: `{len(snapshot.valid_batches)}`",
        f"- Total entries scanned: `{len(snapshot.entries)}`",
        "",
        "## All Entries Found In bank/",
    ]
    if snapshot.entries:
        for entry in snapshot.entries:
            lines.append(f"- `{entry.name}` -> {entry.reason}")
    else:
        lines.append("- No entries found.")

    lines.extend(["", "## Files Matching Expected Batch Naming Convention"])
    if snapshot.matched_entries:
        for entry in snapshot.matched_entries:
            lines.append(f"- `{entry.name}` -> batch `{entry.batch_date}` ({entry.extension})")
    else:
        lines.append("- No files matched `YYYYMMDDtransactions.csv` or `YYYYMMDDtransactions.pdf`.")

    lines.extend(["", "## Batches Considered Valid"])
    if snapshot.valid_batches:
        for batch in snapshot.valid_batches:
            lines.append(f"- `{batch.batch_date}` -> CSV `{batch.csv_path}` | PDF `{batch.pdf_path}`")
    else:
        lines.append("- No valid batches discovered.")

    lines.extend(["", "## Files Ignored And Why"])
    if snapshot.ignored_entries:
        for entry in snapshot.ignored_entries:
            lines.append(f"- `{entry.name}` -> {entry.reason}")
    else:
        lines.append("- No files were ignored.")

    lines.extend(["", "## Invalid Or Incomplete Batches"])
    invalid_batches = [batch for batch in snapshot.batches if not batch.is_valid]
    if invalid_batches:
        for batch in invalid_batches:
            issues = "; ".join(batch.issues) if batch.issues else "Unknown issue"
            lines.append(f"- `{batch.batch_date}` -> {issues}")
    else:
        lines.append("- No invalid or incomplete batches.")

    lines.append("")
    return "\n".join(lines)
