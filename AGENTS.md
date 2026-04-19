# Personal Finance Reconciliation MVP

## Objective
Build a local-first personal finance MVP that starts with statement integrity before any advanced analytics.

This project always works with bank-statement import batches stored in a fixed file structure.

Each import batch is stored under:
- bank/YYYYMMDDtransactions.csv
- bank/YYYYMMDDtransactions.pdf

Example:
- bank/20260403transactions.csv
- bank/20260403transactions.pdf

The CSV is the canonical source for transaction-level data and calculations.
The PDF is the audit source for statement metadata, balances, period validation, and special rows.

## Product priorities
Phase 1 priorities, in order:
1. Parsing correctness
2. Transaction normalization
3. Running-balance reconciliation
4. CSV/PDF cross-validation
5. Anomaly detection
6. Auditability
7. Minimal review UI

Do not start with dashboards, forecasting, or advanced categorization.

## Required product scope
The system must include:
- import flow based on bank/ files
- automatic detection of the latest valid import batch
- reconciliation engine
- anomaly detection
- statement-level audit summary
- a minimal desktop review screen showing all transactions

## Import file convention
The root import folder is:
- bank/

Inside bank/, each import batch is represented by exactly two files with the same date prefix in YYYYMMDD format and the suffix `transactions`.

Example:
- bank/20260403transactions.csv
- bank/20260403transactions.pdf

The system must:
- scan the bank/ folder
- detect available import batches based on filename pattern
- recognize only files matching:
  - YYYYMMDDtransactions.csv
  - YYYYMMDDtransactions.pdf
- pair files by the same YYYYMMDD prefix
- default to the most recent valid import batch
- allow manual selection of another valid batch in the UI
- fail clearly if a batch is incomplete or duplicated

A valid import batch must contain exactly:
- one CSV file named YYYYMMDDtransactions.csv
- one PDF file named YYYYMMDDtransactions.pdf

Invalid cases include:
- CSV exists without matching PDF
- PDF exists without matching CSV
- invalid filename pattern
- multiple CSVs for the same date
- multiple PDFs for the same date

## Output folder convention
Processing outputs must be written under:
- bank/output/YYYYMMDD/

The system must create the output folder if it does not exist.

Generated artifacts:
- normalized_transactions.csv
- reconciliation_report.json
- anomalies.csv
- audit_summary.txt
- document_comparison.json

## UI requirement
Even in Phase 1, the project must provide a minimal local desktop UI.

The minimum UI must allow the user to:
- detect available import batches under bank/
- see which batch is selected
- see which CSV and PDF were detected for the selected batch
- run reconciliation
- view all statement transactions
- inspect anomalies
- inspect statement summary
- inspect CSV/PDF consistency results

The transaction review screen must show at least:
- source row number
- booking date
- value date
- raw description
- counterparty guess
- debit
- credit
- signed amount
- running balance
- row type
- reconciliation status
- reconciliation difference

Rows with anomalies or failed reconciliation must be visually highlighted.
Opening balance rows such as "Balance brought forward" must be visually distinct and clearly labeled as excluded from income/expense analytics.

## Architecture rules
Use a modular architecture with clear boundaries:
- parser/
- domain/
- reconciliation/
- validation/
- reporting/
- services/
- ui/
- tests/

Prefer pure Python business logic separated from UI code.
Keep reconciliation logic fully testable without the UI.

## Bank statement rules
Assume:
- the CSV is the canonical source
- the PDF is the audit source
- transactions may be in descending order
- balance may be shown after each transaction
- special rows like "Balance brought forward" may exist
- opening balance may be represented in a transaction row rather than only in statement metadata

## Reconciliation rules
Always:
- preserve original CSV row order
- normalize a signed_amount field
- detect opening balance rows
- include opening balance rows in reconciliation
- exclude opening balance rows from income/expense analytics
- validate running balances row by row
- compare CSV-derived balances against PDF-visible balances

Never treat "Balance brought forward" as salary or income.

## Delivery rules
When implementing:
- start with backend/domain/tests first
- then add the minimal desktop review UI
- then wire outputs and summaries together

Always create:
- clear domain models
- unit tests
- sample execution instructions
- readable audit outputs

## Quality bar
Prefer correctness over speed.
Prefer explicit business rules over clever shortcuts.
Prefer auditability over abstraction.
Never let UI code contain reconciliation logic.

## Output expectations
The implementation must generate:
- normalized_transactions.csv
- reconciliation_report.json
- anomalies.csv
- audit_summary.txt
- document_comparison.json

## Future extensibility
Design the code so it can later support:
- manual transaction corrections
- editable categorization rules
- recurring expense detection
- salary/fixed-cost recognition
- family/shared account logic
- richer desktop UI

## Phase 2 expansion rule: categorization must not break reconciliation

Phase 2 adds expense categorization and a separate categorization screen.

This phase must extend the existing project without breaking or rewriting the current reconciliation engine.

### Non-negotiable preservation rules
Do not break, replace, or redesign the existing:
- CSV parsing logic
- PDF parsing logic
- signed amount normalization
- running balance reconciliation
- anomaly detection
- statement-level audit outputs
- existing review screen for reconciled transactions

Reconciliation remains the source of truth.
Categorization is a second-layer enrichment step applied only after transactions have already been normalized and reconciled.

### Separation of concerns
Keep categorization logic separate from reconciliation logic.

Required module separation:
- parser/ remains responsible only for file parsing
- reconciliation/ remains responsible only for balance integrity
- categorization/ must be a new module responsible for category enrichment
- ui/ may add a separate categorization screen, but must not move reconciliation logic into the UI

### Immutable transaction integrity fields
The categorization layer must never overwrite or alter:
- signed_amount
- running_balance
- row_type
- reconciliation_status
- reconciliation_difference
- transaction identity fields needed for auditability

Categorization must only append or manage additional fields such as:
- category
- subcategory
- category_confidence
- category_source
- rule_id
- canonical_merchant
- user_override
- needs_review

### Categorization strategy
Phase 2 must start with deterministic categorization, not LLM-first categorization.

Preferred categorization order:
1. merchant normalization
2. deterministic rules
3. recurring pattern heuristics
4. manual user override
5. future intelligent classification only after the rule engine works

### Switzerland-first practical assumptions
Most transactions are from Switzerland.
The system should therefore prioritize categorization patterns for:
- e-bill
- standing order
- debit card payment
- ATM withdrawal
- health insurance
- transport
- groceries
- mobile phone
- utilities
- taxes
- investment transfers
- salary
- card bill payments

### Merchant normalization
Create a merchant normalization layer so similar raw descriptions map to a canonical merchant.

Examples of future canonical merchant use cases:
- different text variants of the same merchant
- noise reduction from payment processor text
- normalization of ATM, card, and e-bill descriptions

### Persistence and learning
Phase 2 should introduce a local persistence layer for categorization data.

Preferred approach:
- keep existing file outputs for audit/export
- add a local SQLite database for categorization rules, overrides, merchant aliases, and category assignments

Suggested tables:
- category_rules
- merchant_aliases
- category_assignments
- categories

### UI requirement for Phase 2
Add a separate screen for categorization review.

This screen must not replace the reconciliation review screen.

The categorization screen must allow the user to:
- review categorized and uncategorized transactions
- filter uncategorized transactions
- filter low-confidence assignments
- search by merchant or description
- assign category/subcategory manually
- apply a category to one transaction only
- apply a category to all similar transactions
- create or update a rule from a manual correction

### Rule traceability
Each categorization decision must be traceable.

The UI and stored data should show:
- assigned category
- confidence
- source of categorization
- applied rule
- whether the assignment was manually overridden

### Delivery rule for Phase 2
Implement Phase 2 as an additive expansion.
Prefer small, modular changes over broad refactors.
Do not redesign working components unless strictly necessary.

## Phase 2.5 guardrails: rules management and optional merchant enrichment

This phase extends the categorization layer only.
It must remain additive and must not break reconciliation or statement integrity.

### Immutable reconciliation/base transaction fields
Never overwrite or alter:
- signed_amount
- running_balance
- row_type
- reconciliation_status
- reconciliation_difference
- raw imported date fields
- base transaction identity fields

### Categorization precedence
Always apply categorization in this order:
1. manual_override
2. enabled local rule
3. merchant alias / canonical merchant local mapping
4. cached web enrichment
5. uncategorized

Web enrichment must never override manual overrides or enabled local rules.

### Web enrichment policy
Internet-based merchant enrichment is optional.
It must:
- run only after reconciliation
- be used only for uncategorized or low-confidence rows
- fail gracefully if unavailable
- never be required for the application to work
- store results in local cache/persistence
- map only into existing categories/subcategories
- never create new categories automatically

### Rules management policy
The application must provide a dedicated Rules tab for maintaining categorization rules.

Rules must support:
- enabled/disabled
- explicit priority
- traceable source
- local persistence
- text operators
- numeric operators
- at least ALL logic for multiple conditions

### Minimum flexible rule support
Rules should support at least these fields:
- canonical_merchant
- raw_description
- signed_amount
- payment_type

Rules should support at least these operators:
- equals
- contains
- regex
- greater_than
- greater_or_equal
- less_than
- less_or_equal
- between

### UI safety rule
Changes to categorization UI must not redesign or weaken:
- reconciliation review
- transaction integrity
- base parsing behavior
- audit outputs

## Phase 3 guardrails: historical ledger foundation

Phase 3 must extend the application from single-batch processing to historical account-ledger persistence.

This phase must remain additive and must not break the existing reconciliation, categorization, rules, merchant mapping, or enrichment flows.

### Non-negotiable preservation rules
Do not break, replace, or redesign:
- CSV parsing logic
- PDF parsing logic
- batch reconciliation behavior
- anomaly detection
- categorization logic
- rules behavior
- manual overrides
- merchant mapping behavior
- web enrichment behavior
- existing UI screens

### Historical ledger objective
Phase 3 must introduce a persistent historical ledger for imported bank statement batches.

The system must:
- register imported batches
- identify the target account
- persist reconciled transactions historically
- prevent duplicate transaction insertion
- detect batch overlap
- support future monthly aggregation

### Source of truth rules
Raw files in bank/ remain the raw source and audit trail.
Existing output artifacts remain valid audit/export outputs.
SQLite becomes the application source of truth for historical ledger persistence.

### Historical import rules
Future imports must be treated as continuation candidates of the same account history.

The system must:
- detect whether a new batch belongs to an existing account
- detect whether the batch period overlaps a previously imported batch
- prevent duplicate transaction insertion
- preserve linkage between transactions and source batch

### Immutable transaction integrity fields
Historical persistence must never alter:
- signed_amount
- running_balance
- row_type
- reconciliation_status
- reconciliation_difference
- raw imported date fields
- base transaction identity fields

### Dedupe and overlap policy
Transaction deduplication must be explicit and auditable.
Do not silently discard rows without recording why.

The system should store:
- transaction fingerprint
- batch linkage
- duplicate reason if skipped
- overlap detection summary

### Scope constraint
Do not implement forecast, budget, or 12-month cash flow in Phase 3.
This phase is only the historical ledger foundation required before those later capabilities.

## Phase 3.5 guardrails: financial semantics and monthly ledger

Phase 3.5 must extend the historical ledger with financial meaning and monthly aggregation.

This phase must remain additive and must not break:
- reconciliation
- parsing
- categorization
- rules
- merchant mapping
- web enrichment
- historical deduplication
- existing UI screens

### Objective
The system must evolve from a historical technical ledger into a financial ledger that can distinguish:
- real income
- real expense
- transfer
- settlement
- fee
- tax
- refund
- investment
- unknown

### Financial semantics rule
In addition to category/subcategory, each historical transaction should support explicit financial interpretation fields such as:
- financial_role
- planning_role

These fields must be additive and must not overwrite reconciliation/base transaction fields.

### Monthly ledger objective
The system must support monthly aggregation across historical transactions.

Monthly aggregation must not rely only on category.
It must respect financial semantics so that:
- transfers are not treated like normal expenses
- card settlements are distinguishable from real consumption
- investment movements are distinguishable from operating cash flow

### Scope constraint
Do not implement full forecast, budget, or 12-month planning yet.
This phase is only the semantic and monthly-ledger foundation required before those later capabilities.

## Validation export rule

The application should support a structured Excel validation export for manual review.

This export must be additive and must not change:
- reconciliation logic
- parsing logic
- categorization logic
- rules behavior
- merchant mapping behavior
- web enrichment behavior
- historical deduplication behavior
- financial semantics behavior

Preferred output:
- bank/output/<latest_batch_or_run>/financial_validation_report.xlsx

The workbook should help validate:
- import history
- historical transactions
- monthly summaries
- category summaries
- diagnostics/coverage

## Operational UI / Data Test Validation Policy

This is a permanent repository rule for operational UI/data changes.

### Prohibited broad pytest runs

Never run broad pytest selections over:
- `tests/test_operations_app.py`
- `tests/test_operations_data.py`
- both files together
- any broad selection that includes those files

### Required validation order

For operational UI/data changes, always validate in this order:
1. run `python -m py_compile` on changed Python files and changed test files
2. inspect changed tests and identify only the exact tests added or modified for the current change
3. run only those exact node ids with `python -m pytest <exact node ids> -q -p no:cacheprovider`
4. optionally run only a tiny non-GUI smoke when needed

### Reason

Broad runs on these operational UI/data files are not reliable in this environment.
They often hang or linger after useful output.
Focused validation is the project standard unless a broader run is explicitly requested.

### Default validation standard

`py_compile` plus focused exact-test execution is the default validation path for small additive FinanceAgentMVP changes.
Broader regression runs must be explicitly justified.

## Persistence / Database Guardrails

This project is not in a database rewrite phase. Persistence changes must be conservative, additive, and backward-compatible.

### Core principles

- Keep raw bank CSV/PDF files as file-based inputs and audit trail.
- Keep human-facing exports (validation workbook, review CSVs, diagnostics) file-based unless explicitly promoted later.
- Treat SQLite as the operational source of truth for durable derived state.
- Do not replace SQLite.
- Do not introduce PostgreSQL, server infrastructure, or broad persistence refactors in this phase.

### What must be preserved

- Do not change reconciliation behavior.
- Do not change parsing behavior.
- Do not change categorization behavior.
- Do not change historical deduplication behavior.
- Do not change semantic role assignment behavior unless the task explicitly requires it.
- Do not break existing CLI flows, workbook exports, or CSV review flows.

### Schema and migration rules

- No schema change without an explicit migration step.
- Migrations must be additive and backward-compatible.
- Avoid destructive changes, renames, or table removals unless explicitly requested.
- Prefer introducing new tables or nullable/additive columns over rewriting existing structures.
- Any backfill must be deterministic, documented, and low-risk.
- If backfill assumptions are uncertain, do not backfill automatically; document the gap instead.

### Persistence decision rule

Only promote a dataset to SQLite when all of the following are true:
1. it represents operational state the system should remember across runs,
2. it materially affects future financial behavior, review workflow, or product logic,
3. it should not depend on reopening a generated export file.

### Review workflow persistence rule

For semantic review work:
- Persist workflow state and governance, not every diagnostic artifact.
- CSV review files may remain as human work surfaces.
- Review lifecycle state, provenance, and decision history are valid SQLite candidates.
- Diagnostic rankings and temporary review exports should remain derived unless explicitly promoted.

### Implementation style

- Make the smallest useful change possible.
- Reuse existing repository/service patterns.
- Preserve current behavior first; strengthen persistence second.
- Prefer one small migration at a time.
- Do not combine persistence upgrades with UI redesign, reporting refactors, or semantic logic changes in the same step.

### Validation requirements for persistence work

Before and after persistence-related changes:
- run targeted tests for the touched area,
- run full pytest,
- validate the relevant CLI flow if one exists,
- verify that existing exports still work,
- document any new table, migration, and backfill behavior.

### Definition of done for persistence changes

A persistence change is only complete when:
- runtime behavior remains intact unless explicitly requested otherwise,
- the migration is additive and documented,
- tests pass,
- existing review/export flows still work,
- the new persisted state is clearly explained in code and/or README.

## Phase 4 – Credit Card Ingestion Foundation

### Goal

Build the first additive credit-card ingestion foundation using files under `cards/`, without disturbing the existing bank-account pipeline or current financial outputs.

### Folder convention

- `bank/` remains the root for bank account statements.
- `cards/` is the root for credit card statements.
- Credit card statements follow the same project philosophy as bank ingestion:
  - CSV is the canonical ingestion source
  - PDF is the audit / validation source

Expected examples:
- `cards/YYYYMM_SCinvoice.csv`
- `cards/YYYYMM_SCinvoice.pdf`
- `cards/YYYYMM_UBSCCinvoice.csv`
- `cards/YYYYMM_UBSCCinvoice.pdf`

### Supported statement families in v1

Support only these statement families in this phase:

1. Swisscard / Swiss Miles & More Gold / Swisscard AECS GmbH
2. UBS credit card statements

Important:
- UBS statements may contain multiple cardholders under the same statement/account.
- Preserve cardholder-level traceability.
- Do not flatten away issuer / statement / cardholder distinctions.

### Core implementation rules

- Do not force card files into the existing bank ingestion logic.
- Build card ingestion as a dedicated additive path.
- Keep card data separate from bank-account data in this phase.
- Do not create a unified bank + card ledger yet.
- Do not solve card-to-bank settlement matching yet.
- Do not attempt forecast or budget logic in this phase.
- Do not change current bank monthly financial view behavior in this phase.

### Card data modeling rules

Card ingestion must distinguish clearly between:

- statement metadata rows
- settlement / payment rows
- purchase / spend rows
- refund rows
- surcharge / fee rows
- adjustment / miscellaneous rows

Additional rules:
- Do not treat statement-level payment/debit rows as purchase transactions.
- Preserve issuer, statement, card product, card account, and cardholder context.
- Preserve raw description and normalized description when possible.
- Preserve enough source metadata for later auditability.

### Persistence rules

- Schema changes must be additive and backward-compatible.
- Do not refactor existing bank tables.
- Prefer a minimal dedicated persistence model for:
  - card statements
  - card transactions
- Do not replace SQLite.
- Do not introduce broad persistence redesign in this phase.
- Do not merge card transactions into the current bank operational monthly view yet.

### File pairing / discovery rules

- Discover credit card statements from `cards/`.
- Pair CSV and PDF conservatively by naming convention.
- If a file pair is incomplete:
  - do not fail silently
  - either skip with a clear diagnostic or fail with a clear message, depending on repository conventions

### Validation outputs

Create additive normalized outputs for card ingestion, similar in spirit to bank ingestion, under a separate card output area.

Examples:
- `cards/output/<statement-key>/normalized_card_transactions.csv`
- `cards/output/<statement-key>/card_statement_report.json`
- `cards/output/<statement-key>/card_audit_summary.txt`
- `cards/output/<statement-key>/card_document_comparison.json`

Exact file set may vary, but outputs must be clear, auditable, and separate from bank outputs.

### Testing and validation requirements

Before and after card-ingestion changes:

- run targeted tests for Swisscard parsing
- run targeted tests for UBS parsing
- run targeted tests for multi-cardholder UBS handling
- run targeted tests for row-type classification
- run targeted tests for file pairing/discovery
- run full pytest
- execute the card-ingestion CLI flow against real files in `cards/`

Validation summary must include:
- supported issuer formats detected
- number of statements ingested
- number of normalized transaction rows
- row counts by issuer
- row counts by row_type
- UBS row counts by cardholder
- output file paths generated
- conservative limitations intentionally kept in v1

### Non-goals for Phase 4

- no unified bank + card financial view yet
- no settlement matching yet
- no double-counting resolution yet
- no recurrence rewrite yet
- no forecast yet
- no budget yet
- no desktop UI changes
- no web UI work
- no redesign of current bank ingestion behavior

### Definition of done for Phase 4

Phase 4 is complete when:

- the project has a first additive credit-card ingestion path using `cards/`
- Swisscard and UBS statement families are supported in v1
- CSV remains canonical and PDF remains audit trail
- issuer / statement / cardholder traceability is preserved
- row types are classified conservatively
- minimal useful card detail is persisted
- normalized outputs are generated for validation
- the existing bank-account pipeline remains untouched

## Ultrareview Prep Guidance

This repository may be prepared for deep review in Claude Code or Codex. Keep review-prep changes conservative and low-noise.

### Current desktop surfaces

- `launch_operational_review.py` is the recommended daily-use desktop surface.
- `main.py` is the legacy UI plus CLI/export surface.
- `launch_audit_review.py` is the specialized audit/review surface.

### Review-scope prioritization

Default review focus should stay on:

- `finance_mvp/`
- desktop entrypoints
- tests
- high-signal runtime docs

Do not let review effort get dominated by unrelated sidecar churn such as:

- browser prototype deletions under `apps/web-prototype`
- plugin assets under `plugins/`
- tracked generated outputs
- raw financial files unless they are the explicit review target

### Sensitive-data caution

Treat these as potentially sensitive:

- raw bank statement files under `bank/`
- raw card statement files under `cards/`
- generated outputs under `bank/output/` and `cards/output/`
- local SQLite state

Prefer redacted examples in external review contexts.
