from __future__ import annotations

import argparse
from pathlib import Path

from finance_mvp.historical.service import (
    generate_financial_validation_report,
    get_financial_validation_report_path,
)
from finance_mvp.services.reconciliation_service import get_available_batches, process_batch, process_latest_batch
from finance_mvp.ui.app import launch_app


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Personal finance reconciliation MVP")
    parser.add_argument("--bank-root", default="bank", help="Path to the bank import folder")
    parser.add_argument("--batch-date", help="Specific YYYYMMDD batch to process")
    parser.add_argument("--list-batches", action="store_true", help="List discovered batches and exit")
    parser.add_argument(
        "--export-validation-workbook",
        action="store_true",
        help="Export the current historical-ledger validation workbook and exit",
    )
    parser.add_argument(
        "--validation-output",
        help="Optional explicit path for the validation workbook .xlsx output",
    )
    parser.add_argument("--no-ui", action="store_true", help="Run processing without opening the desktop UI")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    bank_root = Path(args.bank_root)

    if args.list_batches:
        for batch in get_available_batches(bank_root):
            print(
                f"{batch.batch_date or '<invalid>'}: "
                f"csv={batch.csv_path} pdf={batch.pdf_path} valid={batch.is_valid} issues={list(batch.issues)}"
            )
        return

    if args.export_validation_workbook:
        output_path = (
            Path(args.validation_output)
            if args.validation_output
            else get_financial_validation_report_path(bank_root, batch_date=args.batch_date)
        )
        generated_path = generate_financial_validation_report(bank_root, output_path)
        print(f"Validation workbook exported to {generated_path}")
        return

    if args.no_ui:
        if args.batch_date:
            batch = next((item for item in get_available_batches(bank_root) if item.batch_date == args.batch_date), None)
            if batch is None:
                raise SystemExit(f"Batch {args.batch_date} not found.")
            result = process_batch(batch, bank_root)
        else:
            result = process_latest_batch(bank_root)
        print(f"Processed batch {result.batch.batch_date} into {result.output_directory}")
        return

    launch_app(bank_root)


if __name__ == "__main__":
    main()
