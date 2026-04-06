from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from finance_mvp.cards.models import CardDiscoveryEntry, CardDiscoverySnapshot, CardStatementFileSet


FILE_PATTERN = re.compile(r"^(?P<period>\d{6})_(?P<issuer>SCinvoice|UBSCCinvoice)\.(?P<ext>csv|pdf)$")
PREFIX_PATTERN = re.compile(r"^(?P<period>\d{6})_(?P<issuer>SCinvoice|UBSCCinvoice)(?:\.(?P<ext>[^.]+))?$")
ISSUER_NAMES = {
    "SCinvoice": "Swisscard",
    "UBSCCinvoice": "UBS Credit Cards",
}


def inspect_card_discovery(cards_root: Path) -> CardDiscoverySnapshot:
    grouped: dict[str, dict[str, list[Path]]] = defaultdict(lambda: {"csv": [], "pdf": []})
    statement_meta: dict[str, tuple[str, str, str]] = {}
    entries: list[CardDiscoveryEntry] = []
    resolved_cards_root = cards_root.expanduser().resolve(strict=False)

    for entry in sorted(cards_root.iterdir()):
        match = FILE_PATTERN.match(entry.name)
        if match:
            period_key = match.group("period")
            issuer_code = match.group("issuer")
            extension = match.group("ext")
            statement_key = f"{period_key}_{issuer_code}"
            grouped[statement_key][extension].append(entry)
            statement_meta[statement_key] = (period_key, issuer_code, ISSUER_NAMES[issuer_code])
            entries.append(
                CardDiscoveryEntry(
                    name=entry.name,
                    path=entry,
                    matched=True,
                    reason=f"Matched expected card statement pattern for {statement_key} ({extension.upper()})",
                    statement_key=statement_key,
                    extension=extension,
                )
            )
            continue
        entries.append(_build_ignored_entry(entry))

    statements: list[CardStatementFileSet] = []
    for statement_key in sorted(grouped.keys()):
        period_key, issuer_code, issuer_name = statement_meta[statement_key]
        files = grouped[statement_key]
        issues: list[str] = []
        csv_files = files["csv"]
        pdf_files = files["pdf"]
        if len(csv_files) != 1:
            issues.append(f"Expected exactly one CSV for {statement_key}, found {len(csv_files)}")
        if len(pdf_files) != 1:
            issues.append(f"Expected exactly one PDF for {statement_key}, found {len(pdf_files)}")
        statements.append(
            CardStatementFileSet(
                statement_key=statement_key,
                period_key=period_key,
                issuer_code=issuer_code,
                issuer_name=issuer_name,
                csv_path=csv_files[0] if len(csv_files) == 1 else None,
                pdf_path=pdf_files[0] if len(pdf_files) == 1 else None,
                issues=tuple(issues),
            )
        )

    return CardDiscoverySnapshot(
        cards_root=cards_root,
        resolved_cards_root=resolved_cards_root,
        entries=tuple(entries),
        statements=tuple(statements),
    )


def discover_card_statements(cards_root: Path) -> tuple[CardStatementFileSet, ...]:
    return inspect_card_discovery(cards_root).statements


def _build_ignored_entry(entry: Path) -> CardDiscoveryEntry:
    if entry.is_dir():
        reason = "Ignored directory entry; only top-level files are considered for card discovery"
    else:
        reason = _mismatch_reason(entry.name)
    return CardDiscoveryEntry(name=entry.name, path=entry, matched=False, reason=reason)


def _mismatch_reason(name: str) -> str:
    prefix_match = PREFIX_PATTERN.match(name)
    if prefix_match and prefix_match.group("ext") is None:
        return "Ignored because the file is missing an extension; expected .csv or .pdf"
    if prefix_match:
        return (
            "Ignored because the extension is not supported; "
            "expected YYYYMM_SCinvoice.csv/.pdf or YYYYMM_UBSCCinvoice.csv/.pdf"
        )
    if re.match(r"^\d{6}_", name):
        return "Ignored because the filename must end with _SCinvoice.csv/.pdf or _UBSCCinvoice.csv/.pdf"
    return "Ignored because the filename does not match the supported card statement naming convention"
