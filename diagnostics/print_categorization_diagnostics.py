from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from finance_mvp.categorization.diagnostics import collect_categorization_diagnostics


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Print categorization diagnostics from the local SQLite database.")
    parser.add_argument(
        "--bank-root",
        default="bank",
        help="Path to the bank folder that contains categorization.sqlite3",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    diagnostics = collect_categorization_diagnostics(Path(args.bank_root))
    print(json.dumps(diagnostics, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
