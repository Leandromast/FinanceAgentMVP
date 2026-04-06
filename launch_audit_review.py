from __future__ import annotations

from pathlib import Path

from finance_mvp.ui.audit_app import launch_audit_review_app


def main() -> None:
    launch_audit_review_app(Path(__file__).resolve().parent)


if __name__ == "__main__":
    main()
