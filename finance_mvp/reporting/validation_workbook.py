from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from finance_mvp.historical.repository import HistoricalLedgerRepository


@dataclass(frozen=True)
class WorkbookSheet:
    name: str
    headers: tuple[str, ...]
    rows: tuple[tuple[object, ...], ...]


def export_financial_validation_workbook(
    bank_root: Path,
    output_path: Path,
    *,
    account_id: int | None = None,
) -> Path:
    repository = HistoricalLedgerRepository(bank_root / "categorization.sqlite3")
    workbook = _build_validation_workbook(repository, account_id=account_id)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _write_xlsx(output_path, workbook)
    return output_path


def _build_validation_workbook(
    repository: HistoricalLedgerRepository,
    *,
    account_id: int | None,
) -> tuple[WorkbookSheet, ...]:
    import_history = repository.list_import_history()
    if account_id is not None:
        import_history = tuple(row for row in import_history if int(row["account_id"]) == account_id)

    account_ids = sorted({int(row["account_id"]) for row in import_history})
    if account_id is not None and account_id not in account_ids:
        account = repository.fetch_account_by_id(account_id)
        if account is not None:
            account_ids = [account_id]

    account_display_by_id: dict[int, str] = {}
    historical_rows = []
    semantics_by_transaction_id: dict[int, object] = {}
    monthly_summary_rows = repository.list_monthly_account_summaries(account_id=account_id)

    for current_account_id in account_ids:
        account = repository.fetch_account_by_id(current_account_id)
        if account is None:
            continue
        account_display_by_id[current_account_id] = account.display_name
        for row in repository.list_account_historical_transactions(current_account_id, active_only=True):
            historical_rows.append((current_account_id, row))
        for row in repository.list_transaction_financial_semantics(current_account_id):
            semantics_by_transaction_id[int(row["historical_transaction_id"])] = row

    sheets = (
        _build_import_history_sheet(import_history, account_display_by_id),
        _build_historical_transactions_sheet(historical_rows, account_display_by_id, semantics_by_transaction_id),
        _build_monthly_summary_sheet(monthly_summary_rows, account_display_by_id),
        _build_monthly_category_summary_sheet(historical_rows, semantics_by_transaction_id),
        _build_validation_diagnostics_sheet(import_history, historical_rows, semantics_by_transaction_id),
    )
    return sheets


def _build_import_history_sheet(import_history, account_display_by_id: dict[int, str]) -> WorkbookSheet:
    rows = []
    for row in import_history:
        current_account_id = int(row["account_id"])
        rows.append(
            (
                row["batch_date"] or "",
                account_display_by_id.get(current_account_id) or row["iban"] or row["account_number"] or row["account_key"],
                Path(str(row["csv_path"])).name if row["csv_path"] else "",
                Path(str(row["pdf_path"])).name if row["pdf_path"] else "",
                row["period_start"] or "",
                row["period_end"] or "",
                int(row["inserted_transaction_count"] or 0),
                int(row["duplicate_transaction_count"] or 0),
                row["overlap_status"] or "",
                row["imported_at"] or "",
            )
        )
    return WorkbookSheet(
        name="Import History",
        headers=(
            "batch_date",
            "account",
            "csv_file",
            "pdf_file",
            "period_start",
            "period_end",
            "inserted_transactions",
            "duplicate_transactions",
            "overlap_status",
            "import_timestamp",
        ),
        rows=tuple(rows),
    )


def _build_historical_transactions_sheet(
    historical_rows,
    account_display_by_id: dict[int, str],
    semantics_by_transaction_id: dict[int, object],
) -> WorkbookSheet:
    rows = []
    for current_account_id, row in historical_rows:
        semantics = semantics_by_transaction_id.get(int(row["historical_transaction_id"]))
        rows.append(
            (
                account_display_by_id.get(current_account_id, str(current_account_id)),
                row["first_seen_batch_date"] or "",
                int(row["source_row_number"]),
                row["booking_date"] or "",
                row["value_date"] or "",
                row["trade_date"] or "",
                row["signed_amount"] or "",
                row["running_balance"] or "",
                row["row_type"] or "",
                row["canonical_merchant"] or "",
                row["category"] or "",
                row["subcategory"] or "",
                row["category_source"] or "",
                "" if semantics is None else semantics["financial_role"] or "",
                "" if semantics is None else semantics["planning_role"] or "",
                "" if semantics is None else semantics["semantic_source"] or "",
            )
        )
    return WorkbookSheet(
        name="Historical Transactions",
        headers=(
            "account",
            "batch_date",
            "source_row_number",
            "booking_date",
            "value_date",
            "trade_date",
            "signed_amount",
            "running_balance",
            "row_type",
            "canonical_merchant",
            "category",
            "subcategory",
            "category_source",
            "financial_role",
            "planning_role",
            "semantic_source",
        ),
        rows=tuple(rows),
    )


def _build_monthly_summary_sheet(monthly_summary_rows, account_display_by_id: dict[int, str]) -> WorkbookSheet:
    rows = []
    for row in monthly_summary_rows:
        current_account_id = int(row["account_id"])
        rows.append(
            (
                row["month"] or "",
                account_display_by_id.get(current_account_id) or row["iban"] or row["account_number"] or row["account_key"],
                row["total_income"] or "0.00",
                row["total_expense"] or "0.00",
                row["total_transfers"] or "0.00",
                row["total_credit_card_payments"] or "0.00",
                row["total_investments"] or "0.00",
                row["total_fees"] or "0.00",
                row["total_taxes"] or "0.00",
                row["total_cash_withdrawals"] or "0.00",
                row["net_operating_cashflow"] or "0.00",
            )
        )
    return WorkbookSheet(
        name="Monthly Summary",
        headers=(
            "month",
            "account",
            "total_income",
            "total_expense",
            "total_transfers",
            "total_credit_card_payments",
            "total_investments",
            "total_fees",
            "total_taxes",
            "total_cash_withdrawals",
            "net_operating_cashflow",
        ),
        rows=tuple(rows),
    )


def _build_monthly_category_summary_sheet(historical_rows, semantics_by_transaction_id: dict[int, object]) -> WorkbookSheet:
    grouped: dict[tuple[str, str, str], dict[str, object]] = defaultdict(
        lambda: {"amount": Decimal("0.00"), "transaction_count": 0}
    )
    for _account_id, row in historical_rows:
        semantics = semantics_by_transaction_id.get(int(row["historical_transaction_id"]))
        if semantics is None or semantics["financial_role"] != "expense":
            continue
        month = _resolve_month(row)
        if month is None:
            continue
        category = str(row["category"] or "Uncategorized")
        subcategory = str(row["subcategory"] or "")
        bucket = grouped[(month, category, subcategory)]
        bucket["amount"] += abs(_as_decimal(row["signed_amount"]))
        bucket["transaction_count"] += 1

    rows = []
    for key in sorted(grouped):
        month, category, subcategory = key
        bucket = grouped[key]
        rows.append(
            (
                month,
                category,
                subcategory,
                f"{bucket['amount']:.2f}",
                int(bucket["transaction_count"]),
            )
        )

    return WorkbookSheet(
        name="Monthly Category Summary",
        headers=("month", "category", "subcategory", "amount", "transaction_count"),
        rows=tuple(rows),
    )


def _build_validation_diagnostics_sheet(import_history, historical_rows, semantics_by_transaction_id) -> WorkbookSheet:
    category_source_counts = Counter(str(row["category_source"] or "uncategorized") for _account_id, row in historical_rows)
    financial_role_counts = Counter(
        str(semantics["financial_role"] or "missing")
        for semantics in semantics_by_transaction_id.values()
    )
    uncategorized_count = sum(1 for _account_id, row in historical_rows if not str(row["category"] or "").strip())
    total_duplicates_skipped = sum(int(row["duplicate_transaction_count"] or 0) for row in import_history)
    missing_semantic_classification = sum(
        1
        for _account_id, row in historical_rows
        if _missing_semantic_classification(row, semantics_by_transaction_id)
    )

    rows: list[tuple[object, ...]] = [
        ("total historical transactions", len(historical_rows)),
        ("total duplicates skipped", total_duplicates_skipped),
        ("uncategorized count", uncategorized_count),
    ]
    for source, count in sorted(category_source_counts.items()):
        rows.append((f"count by category_source: {source}", count))
    for role, count in sorted(financial_role_counts.items()):
        rows.append((f"count by financial_role: {role}", count))
    rows.append(("count with missing semantic classification", missing_semantic_classification))

    return WorkbookSheet(
        name="Validation Diagnostics",
        headers=("metric", "value"),
        rows=tuple(rows),
    )


def _missing_semantic_classification(row, semantics_by_transaction_id: dict[int, object]) -> bool:
    semantics = semantics_by_transaction_id.get(int(row["historical_transaction_id"]))
    if semantics is None:
        return True
    return not str(semantics["financial_role"] or "").strip()


def _resolve_month(row) -> str | None:
    for field_name in ("value_date", "booking_date", "trade_date"):
        value = str(row[field_name] or "").strip()
        if value:
            return value[:7]
    return None


def _as_decimal(value: object) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


def _write_xlsx(path: Path, sheets: tuple[WorkbookSheet, ...]) -> None:
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _content_types_xml(len(sheets)))
        archive.writestr("_rels/.rels", _root_relationships_xml())
        archive.writestr("docProps/app.xml", _app_properties_xml(sheets))
        archive.writestr("docProps/core.xml", _core_properties_xml())
        archive.writestr("xl/workbook.xml", _workbook_xml(sheets))
        archive.writestr("xl/_rels/workbook.xml.rels", _workbook_relationships_xml(len(sheets)))
        archive.writestr("xl/styles.xml", _styles_xml())
        for index, sheet in enumerate(sheets, start=1):
            archive.writestr(f"xl/worksheets/sheet{index}.xml", _worksheet_xml(sheet))


def _worksheet_xml(sheet: WorkbookSheet) -> str:
    all_rows = (sheet.headers,) + sheet.rows
    widths = [_column_width(all_rows, column_index) for column_index in range(len(sheet.headers))]
    dimension_end = _cell_reference(len(sheet.headers), max(len(all_rows), 1))
    row_xml: list[str] = []
    for row_index, row in enumerate(all_rows, start=1):
        cells: list[str] = []
        style_id = 1 if row_index == 1 else 0
        for column_index, value in enumerate(row, start=1):
            reference = _cell_reference(column_index, row_index)
            cells.append(_cell_xml(reference, value, style_id=style_id))
        row_xml.append(f'<row r="{row_index}">{"".join(cells)}</row>')
    cols_xml = "".join(
        f'<col min="{index}" max="{index}" width="{width:.2f}" customWidth="1"/>'
        for index, width in enumerate(widths, start=1)
    )
    auto_filter_ref = f"A1:{_cell_reference(len(sheet.headers), 1)}"
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<dimension ref="A1:{dimension_end}"/>'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '</sheetView></sheetViews>'
        f"<cols>{cols_xml}</cols>"
        f'<sheetData>{"".join(row_xml)}</sheetData>'
        f'<autoFilter ref="{auto_filter_ref}"/>'
        "</worksheet>"
    )


def _cell_xml(reference: str, value: object, *, style_id: int) -> str:
    if value is None:
        return f'<c r="{reference}" s="{style_id}"/>'
    if isinstance(value, bool):
        return f'<c r="{reference}" s="{style_id}" t="b"><v>{1 if value else 0}</v></c>'
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return f'<c r="{reference}" s="{style_id}"><v>{value}</v></c>'
    text = str(value)
    if _looks_numeric(text):
        return f'<c r="{reference}" s="{style_id}"><v>{escape(text)}</v></c>'
    return f'<c r="{reference}" s="{style_id}" t="inlineStr"><is><t>{escape(text)}</t></is></c>'


def _looks_numeric(value: str) -> bool:
    if not value:
        return False
    try:
        Decimal(value)
    except (InvalidOperation, ValueError):
        return False
    return True


def _column_width(rows: tuple[tuple[object, ...], ...], column_index: int) -> float:
    max_length = max(len(str(row[column_index] if column_index < len(row) else "")) for row in rows)
    return min(max(max_length + 2, 12), 40)


def _cell_reference(column_index: int, row_index: int) -> str:
    label = ""
    current = column_index
    while current > 0:
        current, remainder = divmod(current - 1, 26)
        label = chr(65 + remainder) + label
    return f"{label}{row_index}"


def _content_types_xml(sheet_count: int) -> str:
    overrides = [
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
    ]
    overrides.extend(
        f'<Override PartName="/xl/worksheets/sheet{index}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for index in range(1, sheet_count + 1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'{"".join(overrides)}'
        "</Types>"
    )


def _root_relationships_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        "</Relationships>"
    )


def _app_properties_xml(sheets: tuple[WorkbookSheet, ...]) -> str:
    titles = "".join(f"<vt:lpstr>{escape(sheet.name)}</vt:lpstr>" for sheet in sheets)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        "<Application>Finance MVP</Application>"
        "<DocSecurity>0</DocSecurity>"
        "<ScaleCrop>false</ScaleCrop>"
        "<HeadingPairs><vt:vector size=\"2\" baseType=\"variant\">"
        "<vt:variant><vt:lpstr>Worksheets</vt:lpstr></vt:variant>"
        f"<vt:variant><vt:i4>{len(sheets)}</vt:i4></vt:variant>"
        "</vt:vector></HeadingPairs>"
        f"<TitlesOfParts><vt:vector size=\"{len(sheets)}\" baseType=\"lpstr\">{titles}</vt:vector></TitlesOfParts>"
        "</Properties>"
    )


def _core_properties_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcmitype="http://purl.org/dc/dcmitype/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        "<dc:creator>Codex</dc:creator>"
        "<cp:lastModifiedBy>Codex</cp:lastModifiedBy>"
        "<dc:title>Financial Validation Report</dc:title>"
        "</cp:coreProperties>"
    )


def _workbook_xml(sheets: tuple[WorkbookSheet, ...]) -> str:
    sheet_xml = "".join(
        f'<sheet name="{escape(sheet.name)}" sheetId="{index}" r:id="rId{index}"/>'
        for index, sheet in enumerate(sheets, start=1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>"
        f"{sheet_xml}"
        "</sheets>"
        "</workbook>"
    )


def _workbook_relationships_xml(sheet_count: int) -> str:
    relationships = "".join(
        f'<Relationship Id="rId{index}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{index}.xml"/>'
        for index in range(1, sheet_count + 1)
    )
    relationships += (
        f'<Relationship Id="rId{sheet_count + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{relationships}"
        "</Relationships>"
    )


def _styles_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2">'
        '<font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font>'
        '</fonts>'
        '<fills count="2">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFD9E2F3"/><bgColor indexed="64"/></patternFill></fill>'
        '</fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="1" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
        '</cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        '</styleSheet>'
    )
