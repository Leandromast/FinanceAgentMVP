# Review Scope

## Intended Review Scope

The highest-value review scope for this snapshot is the Python desktop application and its persistence/integrity behavior:

- `finance_mvp/`
- `main.py`
- `launch_operational_review.py`
- `launch_audit_review.py`
- `tests/`
- current project docs that describe runtime behavior and review policy

## High-Value Areas

- reconciliation remains the source of truth
- categorization remains additive
- historical ledger and semantics remain additive
- operational UI orchestration does not leak business logic into the UI
- `audit.sqlite3` review/grouping persistence stays coherent
- bank delete behavior stays conservative and card delete stays blocked

## Noise That Should Not Dominate Review

- tracked raw financial inputs under `bank/` and `cards/`
- tracked generated card artifacts under `cards/output/`
- generated diagnostics under `diagnostics/`
- large tracked deletion set under `apps/web-prototype/`
- plugin-sidecar assets under `plugins/`
- ignored local SQLite files and scratch outputs

These surfaces may matter for repository hygiene, but they should not drown out runtime-review attention unless the change under review explicitly targets them.

## Likely Out Of Scope For A Runtime-Focused Ultrareview

- historical rationale for the removed browser prototype
- plugin packaging details
- broad repository-history cleanup
- whether raw financial files should ever have been committed in earlier snapshots
- cosmetic docs drift outside runtime and review-prep context

## Current High-Risk Areas Worth Reviewer Attention

- `finance_mvp/ui/operations_app.py`
  Large stateful UI surface with transaction edits, review state, grouping, delete preview, and dual bank/card flows.
- `finance_mvp/ui/operations_data.py`
  Boundary layer between UI and persistence-heavy services.
- `finance_mvp/ui/audit_data.py`
  `audit.sqlite3` schema ownership and grouping-rule persistence.
- `finance_mvp/historical/service.py`
  Historical import continuity, semantic review exports, monthly view generation.
- `finance_mvp/categorization/repository.py`
  Durable rule/mapping/assignment behavior.
- `finance_mvp/services/batch_delete_service.py`
  Destructive bank-side workflow and card-delete guardrail.

## Review Lens

Use a bug-and-regression review lens first:

- integrity regressions
- persistence inconsistencies
- UI orchestration mistakes
- stale or misleading operator docs
- test-validation gaps

Do not spend the majority of the review budget on tracked data/output churn unless the repository is first narrowed to make that necessary.
