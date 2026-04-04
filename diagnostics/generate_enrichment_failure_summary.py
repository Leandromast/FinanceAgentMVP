from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from finance_mvp.categorization.diagnostics import write_enrichment_failure_summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate a local markdown summary for failed web enrichment rows.")
    parser.add_argument(
        "--bank-root",
        default="bank",
        help="Path to the bank folder that contains categorization.sqlite3",
    )
    parser.add_argument(
        "--sample-limit",
        type=int,
        default=8,
        help="How many failed rows to include in the sample section.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    summary = write_enrichment_failure_summary(Path(args.bank_root), sample_limit=args.sample_limit)
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
