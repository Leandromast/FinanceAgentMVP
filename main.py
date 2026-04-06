from __future__ import annotations

import argparse
import json
from pathlib import Path

from finance_mvp.cards.categorization import categorize_cards, summarize_card_categorization_results
from finance_mvp.cards.service import get_available_card_statements, ingest_cards, summarize_card_results
from finance_mvp.categorization.web_review import (
    apply_bank_web_review_csv,
    apply_card_web_review_csv,
    generate_bank_web_review_candidates,
    generate_card_web_review_candidates,
)
from finance_mvp.historical.service import (
    apply_semantic_review_csv,
    export_monthly_financial_view,
    export_semantic_review_candidates_template_csv,
    export_semantic_suspects_csv,
    generate_financial_validation_report,
    get_financial_validation_report_path,
    get_monthly_financial_view_path,
    get_semantic_override_impact_markdown_path,
    get_semantic_review_candidates_template_csv_path,
    get_semantic_suspects_csv_path,
    report_semantic_override_impact,
)
from finance_mvp.services.reconciliation_service import get_available_batches, process_batch, process_latest_batch
from finance_mvp.ui.app import launch_app


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Personal finance reconciliation MVP")
    parser.add_argument("--bank-root", default="bank", help="Path to the bank import folder")
    parser.add_argument("--cards-root", default="cards", help="Path to the credit-card import folder")
    parser.add_argument("--batch-date", help="Specific YYYYMMDD batch to process")
    parser.add_argument(
        "--ingest-cards",
        action="store_true",
        help="Ingest supported credit-card statements from cards/ without touching the bank pipeline",
    )
    parser.add_argument(
        "--list-card-statements",
        action="store_true",
        help="List discovered credit-card statement pairs and exit",
    )
    parser.add_argument(
        "--categorize-cards",
        action="store_true",
        help="Run additive card categorization on discovered card statements and write categorized card outputs",
    )
    parser.add_argument(
        "--generate-bank-web-review-candidates",
        action="store_true",
        help="Generate additive bank-side web categorization suggestion review candidates for the selected or latest batch",
    )
    parser.add_argument(
        "--generate-card-web-review-candidates",
        action="store_true",
        help="Generate additive card-side web categorization suggestion review candidates for the selected or latest statement",
    )
    parser.add_argument(
        "--card-statement-key",
        help="Specific card statement_key to target for additive card review flows",
    )
    parser.add_argument(
        "--apply-bank-web-review-csv",
        help="Apply validated or rejected bank web categorization review decisions from a CSV file and reprocess the affected batch",
    )
    parser.add_argument(
        "--apply-card-web-review-csv",
        help="Apply validated or rejected card web categorization review decisions from a CSV file and reprocess the affected statement",
    )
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
    parser.add_argument(
        "--export-monthly-financial-view",
        action="store_true",
        help="Export the official monthly financial view JSON and exit",
    )
    parser.add_argument(
        "--monthly-financial-view-output",
        help="Optional explicit path for the monthly financial view .json output",
    )
    parser.add_argument(
        "--export-semantic-suspects-csv",
        action="store_true",
        help="Export prioritized historical semantic suspects to CSV and exit",
    )
    parser.add_argument(
        "--semantic-suspects-output",
        help="Optional explicit path for the semantic suspects .csv output",
    )
    parser.add_argument(
        "--export-semantic-review-candidates-template",
        action="store_true",
        help="Export an editable semantic review template for the narrowed review candidates and exit",
    )
    parser.add_argument(
        "--apply-semantic-review-csv",
        help="Apply review_financial_role overrides from a semantic review CSV file and exit",
    )
    parser.add_argument(
        "--report-semantic-override-impact",
        action="store_true",
        help="Export a read-only report comparing current manual semantic overrides against an in-memory no-override baseline",
    )
    parser.add_argument("--no-ui", action="store_true", help="Run processing without opening the desktop UI")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    bank_root = Path(args.bank_root)
    cards_root = Path(args.cards_root)

    if args.list_card_statements:
        for statement in get_available_card_statements(cards_root):
            print(
                f"{statement.statement_key}: "
                f"csv={statement.csv_path} pdf={statement.pdf_path} valid={statement.is_valid} issues={list(statement.issues)}"
            )
        return

    if args.ingest_cards:
        results = ingest_cards(cards_root)
        summary = summarize_card_results(results)
        print(
            "Card ingestion completed: "
            f"statements={summary['statement_count']} "
            f"transactions={summary['transaction_count']}"
        )
        print(f"Issuer counts: {json.dumps(summary['issuer_counts'], sort_keys=True)}")
        print(f"Row type counts: {json.dumps(summary['row_type_counts'], sort_keys=True)}")
        print(f"UBS cardholder counts: {json.dumps(summary['ubs_cardholder_counts'], sort_keys=True)}")
        for output_path in summary["output_directories"]:
            print(f"Output: {output_path}")
        return

    if args.categorize_cards:
        results = categorize_cards(cards_root)
        summary = summarize_card_categorization_results(results)
        print(
            "Card categorization completed: "
            f"statements={summary['statement_count']} "
            f"rows={summary['total_rows']} "
            f"eligible={summary['eligible_rows']} "
            f"excluded={summary['excluded_rows']} "
            f"uncategorized={summary['uncategorized_rows']}"
        )
        print(f"Categorization source counts: {json.dumps(summary['source_counts'], sort_keys=True)}")
        print(f"Top uncategorized: {json.dumps(summary['top_uncategorized'], ensure_ascii=False)}")
        for output_path in summary["output_paths"]:
            print(f"Output: {output_path}")
        return

    if args.generate_bank_web_review_candidates:
        summary = generate_bank_web_review_candidates(bank_root, batch_date=args.batch_date)
        print(
            "Bank web review candidates generated: "
            f"batch={summary['batch_reference']} "
            f"candidate_inputs={summary['candidate_input_count']} "
            f"suggestions={summary['suggestion_row_count']} "
            f"pending={summary['pending_count']} "
            f"cached_hits={summary['cached_hits']} "
            f"fresh_hits={summary['fresh_hits']} "
            f"rejected_suppressed={summary['rejected_suppressed_count']}"
        )
        print(f"Top suggested merchants: {json.dumps(summary['top_suggested_merchants'], ensure_ascii=False)}")
        print(f"Output: {summary['output_path']}")
        return

    if args.generate_card_web_review_candidates:
        summary = generate_card_web_review_candidates(cards_root, statement_key=args.card_statement_key)
        print(
            "Card web review candidates generated: "
            f"statement={summary['batch_reference']} "
            f"candidate_inputs={summary['candidate_input_count']} "
            f"suggestions={summary['suggestion_row_count']} "
            f"pending={summary['pending_count']} "
            f"cached_hits={summary['cached_hits']} "
            f"fresh_hits={summary['fresh_hits']} "
            f"rejected_suppressed={summary['rejected_suppressed_count']}"
        )
        print(f"Top suggested merchants: {json.dumps(summary['top_suggested_merchants'], ensure_ascii=False)}")
        print(f"Output: {summary['output_path']}")
        return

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

    if args.export_monthly_financial_view:
        output_path = (
            Path(args.monthly_financial_view_output)
            if args.monthly_financial_view_output
            else get_monthly_financial_view_path(bank_root, batch_date=args.batch_date)
        )
        generated_path = export_monthly_financial_view(bank_root, output_path)
        print(f"Monthly financial view exported to {generated_path}")
        return

    if args.export_semantic_suspects_csv:
        output_path = (
            Path(args.semantic_suspects_output)
            if args.semantic_suspects_output
            else get_semantic_suspects_csv_path(bank_root, batch_date=args.batch_date)
        )
        generated_path = export_semantic_suspects_csv(bank_root, output_path)
        print(f"Semantic suspects CSV exported to {generated_path}")
        return

    if args.export_semantic_review_candidates_template:
        output_path = get_semantic_review_candidates_template_csv_path(bank_root, batch_date=args.batch_date)
        generated_path = export_semantic_review_candidates_template_csv(bank_root, output_path)
        print(f"Semantic review candidates template exported to {generated_path}")
        return

    if args.apply_semantic_review_csv:
        summary = apply_semantic_review_csv(bank_root, Path(args.apply_semantic_review_csv))
        print(
            "Semantic review CSV applied: "
            f"file={summary['csv_path']} "
            f"total_rows={summary['total_rows']} "
            f"blank_review_rows={summary['blank_review_rows']} "
            f"unchanged_rows={summary['unchanged_rows']} "
            f"applied_rows={summary['applied_rows']} "
            f"review_state_updated_rows={summary['review_state_updated_rows']} "
            f"review_event_rows={summary['review_event_rows']} "
            f"invalid_rows={len(summary['invalid_rows'])}"
        )
        for message in summary["invalid_rows"]:
            print(f"Invalid row: {message}")
        return

    if args.apply_bank_web_review_csv:
        summary = apply_bank_web_review_csv(bank_root, Path(args.apply_bank_web_review_csv))
        print(
            "Bank web review CSV applied: "
            f"file={summary['csv_path']} "
            f"total_rows={summary['total_rows']} "
            f"blank_rows={summary['blank_rows']} "
            f"validated_rows={summary['validated_rows']} "
            f"rejected_rows={summary['rejected_rows']} "
            f"mapping_promotions={summary['mapping_promotions']} "
            f"alias_promotions={summary['alias_promotions']} "
            f"rule_promotions={summary['rule_promotions']} "
            f"invalid_rows={len(summary['invalid_rows'])}"
        )
        for message in summary["invalid_rows"]:
            print(f"Invalid row: {message}")
        return

    if args.apply_card_web_review_csv:
        summary = apply_card_web_review_csv(cards_root, Path(args.apply_card_web_review_csv))
        print(
            "Card web review CSV applied: "
            f"file={summary['csv_path']} "
            f"total_rows={summary['total_rows']} "
            f"blank_rows={summary['blank_rows']} "
            f"validated_rows={summary['validated_rows']} "
            f"rejected_rows={summary['rejected_rows']} "
            f"mapping_promotions={summary['mapping_promotions']} "
            f"alias_promotions={summary['alias_promotions']} "
            f"rule_promotions={summary['rule_promotions']} "
            f"invalid_rows={len(summary['invalid_rows'])}"
        )
        for message in summary["invalid_rows"]:
            print(f"Invalid row: {message}")
        return

    if args.report_semantic_override_impact:
        markdown_path = get_semantic_override_impact_markdown_path(bank_root, batch_date=args.batch_date)
        payload = report_semantic_override_impact(bank_root, markdown_path)
        print(
            "Semantic override impact report exported: "
            f"markdown={payload['markdown_path']} "
            f"csv={payload['csv_path']} "
            f"overrides={payload['summary']['total_manual_overrides']}"
        )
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
