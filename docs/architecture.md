# Architecture

## Repo Map

- `finance_mvp/`: primary Python application.
- `main.py`: legacy UI plus CLI/export surface.
- `launch_operational_review.py`: recommended daily-use desktop entrypoint.
- `launch_audit_review.py`: specialized audit/review desktop entrypoint.
- `bank/`: raw bank statement inputs plus bank outputs and bank SQLite state.
- `cards/`: raw card statement inputs plus card outputs and card SQLite state.
- `diagnostics/`: generated diagnostics and helper scripts.
- `tests/`: unit, integration, and focused UI/data tests.
- `apps/`: sidecar area; current snapshot shows tracked `web-prototype` churn, not primary runtime.
- `plugins/`: sidecar/plugin assets, not part of the core Python runtime path.

## Bank Pipeline

1. Discover latest valid `bank/YYYYMMDDtransactions.csv` plus matching `.pdf`.
2. Parse CSV as canonical transaction source.
3. Parse PDF as audit source for statement metadata and visible balances.
4. Normalize signed amounts and detect special rows.
5. Reconcile running balances row-by-row.
6. Persist categorization, historical ledger, semantics, and review state.
7. Write outputs under `bank/output/YYYYMMDD/`.

## Card Pipeline

1. Discover supported `cards/` statement families conservatively.
2. Parse card CSV as canonical source.
3. Parse matching PDF as audit source.
4. Preserve issuer, statement, account, and cardholder traceability.
5. Persist card import history in `cards/cards.sqlite3`.
6. Persist card categorization separately in `cards/card_categorization.sqlite3`.
7. Write outputs under `cards/output/<statement-key>/`.

## Categorization And Review

- Reconciliation completes before categorization meaningfully matters.
- Categorization is deterministic-first: manual override, local rule, merchant mapping, optional cached/web enrichment, fallback.
- Review queues and grouping/review workflow state are persisted separately in `audit.sqlite3`.
- Grouping rules are reusable and now include `group_label`, `category`, and `subcategory`.

## Historical Ledger, Semantics, Monthly Flow

- Historical bank-ledger state lives in `bank/categorization.sqlite3`.
- Historical imports register batches, accounts, dedupe fingerprints, and batch-to-transaction links.
- Financial semantics are additive to reconciled transactions.
- Monthly summaries and validation exports are generated from persisted historical state.

## `audit.sqlite3`

`audit.sqlite3` is a focused operational-review store, separate from the bank/card categorization stores.

It currently holds at least:

- transaction review state
- reusable grouping rules

Do not casually merge this database into other persistence layers.

## UI Responsibilities

- `main.py` / legacy UI:
  broader reconciliation, historical, and legacy workflows.
- `launch_operational_review.py` / operations UI:
  recommended day-to-day review and lightweight governance.
- `launch_audit_review.py` / audit UI:
  specialized audit/review and duplicate-oriented inspection.
