from __future__ import annotations

from pathlib import Path

from finance_mvp.ui.operations_app import launch_operations_review_app


def main() -> None:
    launch_operations_review_app(Path(__file__).resolve().parent)


if __name__ == "__main__":
    main()
