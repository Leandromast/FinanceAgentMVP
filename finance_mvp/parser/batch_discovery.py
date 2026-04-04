from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from finance_mvp.domain.models import BatchDiscoveryEntry, BatchDiscoverySnapshot, BatchFileSet


FILE_PATTERN = re.compile(r"^(?P<batch_date>\d{8})transactions\.(?P<ext>csv|pdf)$")
PREFIX_PATTERN = re.compile(r"^(?P<batch_date>\d{8})transactions(?:\.(?P<ext>[^.]+))?$")


def discover_batches(bank_root: Path) -> tuple[BatchFileSet, ...]:
    return inspect_batch_discovery(bank_root).batches


def inspect_batch_discovery(bank_root: Path) -> BatchDiscoverySnapshot:
    grouped: dict[str, dict[str, list[Path]]] = defaultdict(lambda: {"csv": [], "pdf": []})
    entries: list[BatchDiscoveryEntry] = []
    resolved_bank_root = bank_root.expanduser().resolve(strict=False)

    for entry in sorted(bank_root.iterdir()):
        match = FILE_PATTERN.match(entry.name)
        if match:
            batch_date = match.group("batch_date")
            extension = match.group("ext")
            grouped[batch_date][extension].append(entry)
            entries.append(
                BatchDiscoveryEntry(
                    name=entry.name,
                    path=entry,
                    matched=True,
                    reason=f"Matched expected batch file pattern for {batch_date} ({extension.upper()})",
                    batch_date=batch_date,
                    extension=extension,
                )
            )
            continue
        entries.append(_build_ignored_entry(entry))

    batches: list[BatchFileSet] = []
    for batch_date in sorted(grouped.keys(), reverse=True):
        files = grouped[batch_date]
        issues: list[str] = []
        csv_files = files["csv"]
        pdf_files = files["pdf"]
        if len(csv_files) != 1:
            issues.append(f"Expected exactly one CSV for {batch_date}, found {len(csv_files)}")
        if len(pdf_files) != 1:
            issues.append(f"Expected exactly one PDF for {batch_date}, found {len(pdf_files)}")
        batches.append(
            BatchFileSet(
                batch_date=batch_date,
                csv_path=csv_files[0] if len(csv_files) == 1 else None,
                pdf_path=pdf_files[0] if len(pdf_files) == 1 else None,
                issues=tuple(issues),
            )
        )
    return BatchDiscoverySnapshot(
        bank_root=bank_root,
        resolved_bank_root=resolved_bank_root,
        entries=tuple(entries),
        batches=tuple(batches),
    )


def select_latest_valid_batch(bank_root: Path) -> BatchFileSet:
    batches = discover_batches(bank_root)
    for batch in batches:
        if batch.is_valid:
            return batch
    raise ValueError(f"No valid batch found under {bank_root}")


def _build_ignored_entry(entry: Path) -> BatchDiscoveryEntry:
    if entry.is_dir():
        reason = "Ignored directory entry; only top-level files are considered for batch discovery"
    else:
        reason = _mismatch_reason(entry.name)
    return BatchDiscoveryEntry(name=entry.name, path=entry, matched=False, reason=reason)


def _mismatch_reason(name: str) -> str:
    prefix_match = PREFIX_PATTERN.match(name)
    if prefix_match and prefix_match.group("ext") is None:
        return "Ignored because the file is missing an extension; expected .csv or .pdf"
    if prefix_match:
        return (
            "Ignored because the extension is not supported; "
            "expected YYYYMMDDtransactions.csv or YYYYMMDDtransactions.pdf"
        )
    if re.match(r"^\d{8}", name):
        return "Ignored because the filename must end with transactions.csv or transactions.pdf"
    return "Ignored because the filename does not match YYYYMMDDtransactions.csv or YYYYMMDDtransactions.pdf"
