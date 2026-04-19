# FinanceAgentMVP

This repository is a local-first Python desktop application for personal-finance reconciliation, categorization, historical ledgering, and audit review.

## Confirmed In This Snapshot

- Core runtime is a single Python project rooted at `finance_mvp/`.
- Desktop entrypoints:
  - `python launch_operational_review.py` is the recommended daily-use UI.
  - `python main.py` is the legacy UI and CLI surface.
  - `python launch_audit_review.py` is the specialized audit/review UI.
- Bank ingestion is file-based under `bank/` with `YYYYMMDDtransactions.csv` plus matching `.pdf`.
- Card ingestion is file-based under `cards/` with Swisscard and UBS statement families.
- Persistence is SQLite-first:
  - `bank/categorization.sqlite3`
  - `cards/cards.sqlite3`
  - `cards/card_categorization.sqlite3`
  - `audit.sqlite3`
- `audit.sqlite3` owns transaction review state and reusable grouping rules.
- Grouping rules now persist `group_label`, `category`, and `subcategory`.
- Bank batch deletion exists in v1.
- Card statement deletion is intentionally blocked in v1.
- `pytest.ini` defaults pytest to `-p no:cacheprovider`.
- `AGENTS.md` contains a strict focused-test policy for `tests/test_operations_app.py` and `tests/test_operations_data.py`.

## Architecture Map

- `finance_mvp/parser/`: bank batch discovery, CSV parsing, PDF parsing.
- `finance_mvp/reconciliation/`: running-balance integrity logic.
- `finance_mvp/categorization/`: aliases, rules, mappings, deterministic categorization, optional web enrichment, review CSV flows.
- `finance_mvp/cards/`: card discovery, parsing, audit, persistence, categorization.
- `finance_mvp/historical/`: historical ledger persistence, semantic roles, monthly views, review CSV workflows.
- `finance_mvp/reporting/`: JSON, CSV, Markdown, and workbook exports.
- `finance_mvp/services/`: orchestration services, including batch discovery, reconciliation, and bank batch delete.
- `finance_mvp/ui/`: desktop UI layers only. Keep business logic out of these modules.
- `tests/`: unit and focused UI/data tests.

## Data Flow

### Bank flow

1. Discover valid file pairs under `bank/`.
2. Parse CSV as canonical transaction source.
3. Parse PDF as audit/validation source.
4. Normalize and reconcile row-by-row.
5. Persist categorization, historical ledger, semantics, and review state in SQLite.
6. Write batch outputs under `bank/output/<batch-date>/`.

### Card flow

1. Discover supported statement pairs under `cards/`.
2. Parse card CSV as canonical source and PDF as audit source.
3. Preserve issuer, statement, and cardholder traceability.
4. Persist card import history in `cards/cards.sqlite3`.
5. Persist card categorization state separately in `cards/card_categorization.sqlite3`.
6. Write statement outputs under `cards/output/<statement-key>/`.

## Business Rules That Must Stay True

- Reconciliation is the source of truth.
- Categorization is additive and must not overwrite reconciliation integrity fields.
- Historical semantics are additive and must not rewrite base transaction math.
- Grouping/review workflow state in `audit.sqlite3` must remain traceable.
- Bank delete support is limited and conservative.
- Card delete remains blocked in v1.
- Keep desktop-only operator flows intact. Do not reopen web UI work casually.

## Review Hotspots

- `finance_mvp/ui/operations_app.py` and `finance_mvp/ui/operations_data.py`
  Large operational surface with bank/card review, rule governance, grouping, and delete flows.
- `finance_mvp/ui/audit_data.py`
  Owns `audit.sqlite3` review/grouping persistence shape.
- `finance_mvp/historical/service.py`
  Historical ledger, semantics, monthly exports, and review-template flows.
- `finance_mvp/categorization/repository.py`
  Durable categorization behavior and persistence.
- `finance_mvp/services/batch_delete_service.py`
  Bank-delete logic and card-delete guardrail.

## Sensitive Data Warning

- This snapshot contains tracked raw bank and card CSV/PDF files.
- This snapshot also contains tracked generated artifacts under `cards/output/`.
- Local SQLite files may contain real financial state even when ignored.
- Avoid copying data into issue trackers, PR descriptions, or LLM prompts unless explicitly redacted.

## Smoke Commands

Use these low-risk commands first:

```powershell
python main.py --list-batches
python main.py --list-card-statements
python -m py_compile main.py launch_operational_review.py launch_audit_review.py
```

For operational UI/data changes, follow `AGENTS.md` exactly:

1. `python -m py_compile` on changed Python files and changed tests.
2. Run only exact changed test node ids.
3. Do not run broad pytest selections containing `tests/test_operations_app.py` or `tests/test_operations_data.py`.

## Do Not Change Casually

- Reconciliation math and row-order assumptions.
- CSV/PDF source-of-truth split.
- Categorization precedence.
- Historical deduplication and overlap behavior.
- `audit.sqlite3` review/grouping semantics.
- Bank/card persistence boundaries.
- Desktop entrypoint responsibilities.

## Real-Repo Facts Still To Verify Outside This Snapshot

- Remote configuration and default branch.
- Intended upstream branch for review.
- Whether the current large `apps/web-prototype` deletion set is intentional and in-scope.
- Whether tracked raw financial files and tracked generated outputs should remain versioned in the long term.
