# Personal Finance Reconciliation MVP

Local-first personal finance application that treats reconciliation as the source of truth and applies categorization only after statement integrity has been validated.

## Phase 1 vs Phase 2 vs Phase 3.5

Phase 1 is responsible for statement math:

- batch discovery under `bank/`
- CSV parsing and normalization
- PDF audit parsing
- running-balance reconciliation
- anomaly detection
- audit and comparison outputs

Phase 2 is an additive enrichment layer:

- merchant normalization
- deterministic expense categorization
- merchant mapping visibility and maintenance
- recurring-payment heuristics
- optional manual web enrichment traceability
- explicit bank/card web suggestion review workflow with validation and rejection memory
- SQLite-backed manual overrides, aliases, merchant mappings, and rules
- a separate categorization review screen

Categorization does not change:

- `signed_amount`
- `running_balance`
- `row_type`
- `reconciliation_status`
- `reconciliation_difference`

If reconciliation contains mismatches, categorization is skipped automatically.

Phase 3 is the historical ledger foundation:

- reuses the same local SQLite database at `bank/categorization.sqlite3`
- registers each processed import batch
- matches the batch to an account using statement identity metadata
- persists reconciled transactions into a historical ledger
- fingerprints transactions for explicit duplicate detection
- detects overlap, duplicate-batch cases, continuation candidates, and possible gaps
- adds a read-only Import History view without changing existing reconciliation or categorization screens

Phase 3 does not yet include:

- forecast
- budgeting
- 12-month planning

Phase 3.5 adds financial semantics and monthly ledger summaries:

- classifies persisted historical transactions with additive `financial_role` and `planning_role` fields
- allows manual single-row override of `financial_role` in the historical transactions UI
- keeps semantic traceability through `semantic_source`, `semantic_reason`, and `semantic_detail`
- aggregates monthly history by financial meaning, not only by category
- keeps transfers, card settlements, investments, fees, taxes, refunds, and cash withdrawals separate from normal spending
- adds a Monthly Summary view, a Historical Transactions review view, and export files for semantic and monthly validation
- adds a read-only semantic suspects diagnostic export plus a smaller semantic review-candidates export so manual review can start with the highest-risk semantic cases

Phase 3.5 still does not include:

- full forecast
- full budget engine
- full multi-card cash flow modeling

Phase 4 adds the first additive credit-card ingestion foundation:

- discovers supported statement pairs under `cards/`
- supports Swisscard and UBS credit-card statement families
- parses card CSVs as canonical transaction sources
- parses matching PDFs as audit metadata sources
- preserves issuer, statement, card, and cardholder traceability
- stores card import history and deduplicated card transactions in `cards/cards.sqlite3`
- writes normalized validation outputs under `cards/output/<statement-key>/`

Phase 4B adds the first additive credit-card categorization foundation:

- runs through an explicit `--categorize-cards` CLI flow
- keeps card categorization separate from bank categorization state
- reuses deterministic categorization ideas such as local rules, merchant mappings, and merchant normalization
- preserves non-economic card row types such as `payment`, `opening_balance`, and `adjustment`
- categorizes economic card rows such as `purchase`, `refund`, and `fee`
- stores card categorization state in `cards/card_categorization.sqlite3`
- writes categorized card outputs under `cards/output/<statement-key>/`

Phase 4 still does not include:

- bank/card settlement matching
- a unified bank + card ledger
- card budget or forecast logic
- card UI changes

## Features

- Detects valid statement import batches under `bank/`
- Defaults to the latest valid `YYYYMMDDtransactions.csv` + `YYYYMMDDtransactions.pdf` pair
- Parses the CSV as the canonical transaction source
- Parses the PDF as the audit source for visible balances and statement metadata
- Normalizes transactions and preserves original CSV order
- Reconciles running balances row by row, including opening balance rows
- Categorizes reconciled transactions using deterministic rules, merchant mappings, recurring heuristics, optional cached web enrichment, and manual overrides
- Generates additive bank/card web categorization suggestions for eligible uncategorized or low-confidence spend-like rows
- Requires human validation before web suggestions become durable local categorization knowledge
- Remembers rejected web suggestions so the same bad recommendation is not emitted repeatedly
- Stores categorization state and historical ledger state in `bank/categorization.sqlite3`
- Supports additive card ingestion under `cards/` using a separate `cards/cards.sqlite3` database
- Supports additive card categorization under `cards/` using a separate `cards/card_categorization.sqlite3` database
- Stores manual `financial_role` overrides locally and reapplies them after automatic semantic refreshes
- Provides separate review views for reconciliation, categorization, and historical financial semantics
- Provides a minimal read-only Import History view
- Provides a Monthly Summary view and a Historical Transactions view for semantic review
- Presents the desktop UI in Portuguese
- Generates:
  - `bank/output/YYYYMMDD/normalized_transactions.csv`
  - `bank/output/YYYYMMDD/reconciliation_report.json`
  - `bank/output/YYYYMMDD/anomalies.csv`
  - `bank/output/YYYYMMDD/audit_summary.txt`
  - `bank/output/YYYYMMDD/document_comparison.json`
  - `bank/output/YYYYMMDD/categorized_transactions.csv`
  - `bank/output/YYYYMMDD/categorization_rules_export.json`
  - `bank/output/YYYYMMDD/merchant_aliases_export.json`
  - `bank/output/YYYYMMDD/categorization_review_queue.csv`
  - `bank/output/YYYYMMDD/historical_import_report.json`
  - `bank/output/YYYYMMDD/import_overlap_report.json`
  - `bank/output/YYYYMMDD/financial_semantics_report.json`
  - `bank/output/YYYYMMDD/semantic_suspects.csv`
  - `bank/output/YYYYMMDD/semantic_review_candidates.csv`
  - `bank/output/YYYYMMDD/semantic_review_candidates_template.csv`
  - `bank/output/YYYYMMDD/semantic_override_impact_report.md`
  - `bank/output/YYYYMMDD/semantic_override_impact.csv`
  - `bank/output/YYYYMMDD/monthly_summary.json`
  - `bank/output/YYYYMMDD/monthly_category_summary.csv`
  - `bank/output/YYYYMMDD/financial_validation_report.xlsx`
  - `cards/output/<statement-key>/normalized_card_transactions.csv`
  - `cards/output/<statement-key>/card_statement_report.json`
  - `cards/output/<statement-key>/card_audit_summary.txt`
  - `cards/output/<statement-key>/card_document_comparison.json`
  - `cards/output/<statement-key>/card_import_overlap_report.json`
  - `cards/output/<statement-key>/categorized_card_transactions.csv`
  - `cards/output/<statement-key>/card_categorization_report.json`
  - `cards/output/<statement-key>/categorization_review_queue.csv`

## Portuguese UI and stable internals

The desktop UI is now presented in Portuguese, including:

- tab names
- buttons and labels
- financial-role labels shown in the UI
- validation workbook sheet names and headers

Internal technical identifiers remain stable in English where persistence and compatibility matter, including:

- SQLite schema and table names
- internal `financial_role` enum values
- reconciliation and categorization field names
- JSON export keys

This keeps the presentation layer localized without risking regressions in reconciliation, categorization precedence, web enrichment, deduplication, or historical semantics storage.

## Manual financial_role override

Manual `financial_role` override is additive and limited to historical transactions:

- select a row in the `Transações Históricas` tab
- choose the desired financial role from the Portuguese dropdown
- save the override for that single row

The application then:

- persists the override locally in SQLite
- marks the semantic trace as `manual_override`
- records `semantic_reason` and `semantic_detail`
- refreshes monthly summaries using the overridden `financial_role`

The override does not change:

- `signed_amount`
- `running_balance`
- `row_type`
- `reconciliation_status`
- `reconciliation_difference`
- raw imported fields
- transaction identity fields

## Categorization model

Assignment priority:

1. manual override
2. local rule
3. merchant mapping
4. optional cached or live web suggestion generation for eligible uncategorized or low-confidence spend-like rows
5. heuristic or uncategorized fallback

Merchant alias normalization remains separate from categorization precedence. It helps normalize raw descriptions into a canonical merchant, and that canonical merchant can then be used by rules or merchant mappings.

Every categorized transaction records:

- category
- subcategory
- confidence
- category source
- source detail
- rule id when applicable
- rule name when applicable
- canonical merchant
- user override flag
- needs review flag
- recurring candidate flag
- enrichment status
- enrichment confidence when available
- inferred website or business type when available

Supported categorization sources include:

- `manual_override`
- `local_rule`
- `merchant_mapping`
- `web_enrichment`
- `heuristic`
- `uncategorized`

Web suggestions are additive review artifacts, not final truth:

- they are generated only after the local categorization path leaves a row uncategorized or low-confidence
- they are limited to economically meaningful spend-like candidates and exclude structural, transfer, credit-card-payment, investment, and card settlement rows
- they persist provider evidence, confidence, review status, and review note in SQLite
- validated suggestions promote merchant aliases, merchant mappings, and a narrow exact-merchant rule when the merchant signal is stable enough
- rejected suggestions are remembered so the same rejected lookup result is not proposed again blindly

Source detail is human-readable and explains why a transaction landed in its category, for example `Rule: Swiss Rail SBB`, `Merchant mapping: SBB -> Transport/Public Transport`, or `Manual edit by user`.

Initial categories are Switzerland-first and include `Income`, `Housing`, `Utilities`, `Insurance`, `Transport`, `Groceries`, `Dining`, `Health`, `Shopping`, `Cash`, `Taxes`, `Transfers`, `Investments`, `Fees`, and `Other`.

## Financial semantics

Category and subcategory answer "what kind of merchant or spending bucket is this?"

Financial semantics answer "what does this movement mean in cash-flow terms?"

The historical ledger now stores additive semantic fields for each active historical transaction:

- `financial_role`
- `planning_role`
- `semantic_source`
- `semantic_reason`
- `semantic_detail`

Supported `financial_role` values include:

- `income`
- `expense`
- `transfer`
- `credit_card_payment`
- `investment`
- `fee`
- `tax`
- `refund`
- `cash_withdrawal`
- `unknown`

Supported `planning_role` values include:

- `fixed_recurring`
- `variable_recurring`
- `discretionary`
- `settlement`
- `non_operational`
- `ignore_for_budget`
- `unknown`

These fields are additive only. They do not overwrite or recalculate:

- `signed_amount`
- `running_balance`
- `row_type`
- `reconciliation_status`
- `reconciliation_difference`
- category assignments
- categorization precedence

The semantic layer is deterministic and local-first. It uses persisted historical transaction data such as category, subcategory, canonical merchant, payment type, amount, row type, and raw description to classify financial meaning with an explainable reason string.

This is important because monthly summaries should not treat:

- transfers as regular spending
- credit card bill settlements as groceries or dining
- investment funding as operating cash flow
- fees and taxes as ordinary merchant expenses

## Desktop UI

Three desktop entrypoints remain intentionally available:

- `python launch_operational_review.py`: recommended daily-use surface for normal operations
- `python main.py`: legacy UI kept intact for deeper reconciliation, historical ledger review, and full rule-authoring workflows
- `python launch_audit_review.py`: specialized audit and review surface for cross-source review queues, duplicates, and audit-oriented inspection

Exploratory browser prototype surfaces have been removed. Supported operator surfaces are desktop-only through the three entrypoints above.

Use the operations UI by default for day-to-day batch selection, operational transaction review, suggestions, and lightweight rule or mapping governance. Switch to the legacy UI when you need the broader historical and legacy reconciliation screens that are still concentrated there. Use the audit UI when the task is explicitly audit-centric rather than daily operations.

The reconciliation review remains unchanged as the integrity screen.

The categorization tab is separate and adds:

- transaction list with category metadata and traceability
- explicit source, source detail, rule, merchant, confidence, review, and enrichment visibility
- source summary counts for `manual_override`, `local_rule`, `merchant_mapping`, `web_enrichment`, `heuristic`, and `uncategorized`
- filters for category source, uncategorized, low-confidence, needs-review, merchant, payment type, and recurring candidates
- search by description, merchant, or transaction number
- manual assignment for one transaction
- apply-to-similar action
- deterministic rule creation from manual correction
- merchant alias updates
- exclusion from categorization when appropriate
- a manual `Run Web Enrichment` action for eligible unknown or low-confidence rows

The Merchant Mapping tab is separate from manual overrides. It is used to manage reusable canonical-merchant defaults:

- `canonical_merchant`
- `default_category`
- `default_subcategory`
- `mapping_source`
- `linked_rule_count`
- `last_used`
- `last_updated`
- `enabled`

The tab supports sorting, merchant/category filtering, mapping edits, new mappings, safe disable/enable, and deletion. Merchant mappings are persisted locally and only apply after manual overrides and local rules.

The Merchant Mapping tab is not auto-generated by web enrichment. This step only stores cache rows and per-transaction enrichment visibility; it does not create merchant mappings automatically.

The Import History tab is intentionally minimal and shows:

- imported batches
- matched account
- statement period
- inserted historical rows
- duplicate rows skipped
- overlap status

The Monthly Summary tab is also intentionally minimal and shows:

- month
- income
- expense
- transfers
- card payments
- investments
- fees
- taxes
- cash withdrawals
- net operating cashflow

Web enrichment visibility is explicit in the categorization view:

- `not_attempted` means no live enrichment lookup was run, usually because the user did not trigger it, the app stayed offline, or the transaction already had a stronger source
- `cached` means a previously stored enrichment result was reused
- `success` means a fresh lookup was used for categorization
- `failed` means an attempted lookup did not yield a usable category
- `not_applicable` means enrichment was irrelevant for that transaction

Live web enrichment is optional and safe by default:

- it is triggered manually from the Categorization tab
- it only checks rows that are still uncategorized or low-confidence
- it never overrides manual overrides, local rules, or merchant mappings
- it reuses `merchant_enrichment_cache` before attempting a fresh lookup
- it fails safely when no provider is configured or the network is unavailable
- the app continues to work fully offline without web enrichment

The new CSV review workflow is explicit, automatic on normal runs, and separate from the desktop UI:

- every normal bank run writes `bank/output/<batch>/categorization_review_queue.csv`
- every normal card run writes `cards/output/<statement-key>/categorization_review_queue.csv`
- the legacy filename `categorization_web_review_candidates.csv` is still mirrored for compatibility
- reviewers edit `review_decision` and `review_note`
- validated suggestions promote durable local knowledge instead of directly becoming final truth
- rejected suggestions are stored and suppress repeated emission of the same rejected suggestion fingerprint

Standard recurring loop:

- run import and categorization
- inspect the generated review queue CSV
- mark rows as `validated`, `rejected`, or optionally `deferred`
- apply the review CSV
- rerun categorization and observe local knowledge reuse with fewer pending rows

## Persistence

Categorization state is stored in a local SQLite database at `bank/categorization.sqlite3`.

Current tables:

- `categories`
- `category_rules`
- `merchant_aliases`
- `merchant_category_mappings`
- `category_assignments`
- `merchant_enrichment_cache`
- `web_categorization_suggestions`
- `accounts`
- `import_batches`
- `historical_transactions`
- `transaction_fingerprints`
- `batch_transaction_links`
- `transaction_financial_semantics`
- `monthly_account_summary`

This database survives application restarts and is used both for categorization learning and for historical ledger persistence without changing reconciliation outputs.

## Historical ledger

Historical imports are additive and only persist transaction rows after reconciliation succeeds.

Batch registration stores:

- batch date from the filename
- CSV and PDF paths
- detected statement period
- matched account
- import timestamp
- processing status
- source row count
- inserted historical transaction count
- duplicate row count
- overlap status and warning summary

Account matching currently prefers:

1. IBAN
2. account number
3. a batch-scoped fallback key when neither statement identifier is available

This avoids silently mixing unrelated accounts into one ledger.

Duplicate detection uses a stable fingerprint built from:

- matched account identity
- booking, value, and trade dates
- signed amount
- normalized description basis
- row type
- running balance

Duplicates are not silently discarded. The application records the batch-to-transaction link and whether a row was inserted or skipped as a duplicate.

Fingerprint versioning is explicit:

- `v1` is the legacy persisted fingerprint shape kept for auditability and backward compatibility.
- `v2` is the current stable identity model used for new imports and preferred dedupe lookups.
- Historical maintenance backfills missing `v2` rows into `transaction_fingerprints` without deleting legacy `v1` rows.
- Overlapping imports now check `v2` first, so an old batch stored only with `v1` can still match a new overlapping row once the `v2` alias is materialized.
- If an older overlap already inserted duplicate historical rows before `v2` aliases existed, maintenance records a repair entry, invalidates the later duplicate historical row, rewrites its batch link to the canonical row, and updates the affected batch counts.

Overlap detection summarizes whether a new batch appears to be:

- a first import
- a continuation candidate
- a partial overlap
- a full duplicate batch
- a possible gap in history

The overlap summary is written to `bank/output/YYYYMMDD/import_overlap_report.json`, and the full batch import result is written to `bank/output/YYYYMMDD/historical_import_report.json`.

## Monthly ledger summaries

Monthly summaries are generated from the persisted historical ledger after reconciliation and categorization have already completed.

They aggregate by month and account using `financial_role`, not only category, and currently track:

- total income
- total expense
- total transfers
- total credit card payments
- total investments
- total fees
- total taxes
- total cash withdrawals
- total refunds
- net operating cashflow
- top expense categories per month

Net operating cashflow currently uses:

- income plus refunds
- minus expenses
- minus fees
- minus taxes

It intentionally excludes transfers, credit card settlements, investments, and cash withdrawals from operating totals so those movements remain visible but do not distort the operating view.

## Official monthly financial view

The project now also exports an additive official monthly financial view from the current persisted historical transactions plus persisted semantic roles.

This is a cash-flow and budget interpretation layer, not a schema redesign. It keeps the existing monthly summary intact and adds a separate file:

- `bank/output/YYYYMMDD/monthly_financial_view.json`

Each month row includes at least:

- `month_key`
- `transaction_count`
- `structural_row_count`
- `total_income`
- `total_real_spending`
- `total_transfer_in`
- `total_transfer_out`
- `total_credit_card_payments`
- `total_investments`
- `total_fees`
- `total_taxes`
- `total_refunds`
- `net_cash_flow`
- `net_spending`
- `budget_relevant_spending`

It also includes:

- `total_cash_withdrawals`
- `total_unknown_inflow`
- `total_unknown_outflow`
- `total_structural_inflow`
- `total_structural_outflow`
- `gross_cash_in`
- `gross_cash_out`
- `financial_role_counts`

The policy is explicit and deterministic:

- `income` counts as cash in
- `expense` counts as real spending, net spending, and budget-relevant spending
- `transfer` is split into `total_transfer_in` and `total_transfer_out` and is not treated as spending
- `credit_card_payment` is treated as cash out settlement, not real spending
- `investment` is treated as separate non-spending cash out
- `fee` is tracked separately and included in `net_spending`, but not in `budget_relevant_spending`
- `tax` is tracked separately and included in `net_spending`, but not in `budget_relevant_spending`
- `refund` is tracked as explicit cash in and subtracts from both `net_spending` and `budget_relevant_spending`
- `cash_withdrawal` is tracked separately as cash out, but not treated as budget-relevant spending
- structural ledger rows such as opening balances, balance-brought-forward rows, and carry-forward lines are tracked separately and excluded from operational cash-flow and spending metrics

Metric definitions:

- `net_cash_flow` is the signed month change from operational persisted active historical transactions for that account-month; structural ledger initialization rows are excluded
- `net_spending` is `real spending + fees + taxes - refunds`
- `budget_relevant_spending` is `real spending - refunds`

Export the monthly financial view without changing stored data:

```powershell
python main.py --export-monthly-financial-view
```

By default this writes `bank/output/<latest_batch_or_run>/monthly_financial_view.json`. You can also target a specific batch output folder or explicit path:

```powershell
python main.py --export-monthly-financial-view --batch-date 20260430
python main.py --export-monthly-financial-view --monthly-financial-view-output bank/output/20260430/monthly_financial_view.json
```

## Run

Install the dependency:

```powershell
pip install -r requirements.txt
```

Run the desktop UI:

```powershell
python main.py
```

This remains the legacy desktop surface. Keep using it for deeper legacy reconciliation, historical-ledger inspection, monthly-summary review, semantic review, and full rule-authoring workflows that are not yet centered in the operations UI.

Run the new parallel operations desktop UI without replacing the legacy UI:

```powershell
python launch_operational_review.py
```

This is the recommended daily-use desktop UI. It reuses the existing bank and card services and focuses on:

- operational overview across bank batches and card statements
- combined bank/card transaction review with manual category, alias, group, and validation updates
- suggestion queue review for bank and card web-categorization candidates
- reconciliation and statement output inspection
- recurrence and monthly ledger visibility
- live rules and merchant-mapping visibility without removing the legacy rule editor

The operations UI now includes a read-only navigation strip that points operators to the legacy and audit entrypoints when deeper or more specialized work is needed.

Run the specialized audit desktop UI:

```powershell
python launch_audit_review.py
```

Use this surface for specialized audit/review work such as duplicate diagnostics, review-queue triage, and audit-oriented transaction inspection across bank and card data.

Process the latest batch without the UI:

```powershell
python main.py --no-ui
```

List discovered credit-card statement pairs without changing stored data:

```powershell
python main.py --list-card-statements
```

Ingest supported credit-card statements from `cards/`:

```powershell
python main.py --ingest-cards --cards-root cards
```

This additive Phase 4 flow writes outputs under `cards/output/<statement-key>/` and persists import history plus deduplicated card transactions in `cards/cards.sqlite3`.

Categorize supported credit-card statements from `cards/` without changing the bank pipeline:

```powershell
python main.py --categorize-cards --cards-root cards
```

This additive Phase 4B flow reprocesses discovered card statements safely, preserves statement deduplication, writes categorized card outputs under `cards/output/<statement-key>/`, and persists card categorization state in `cards/card_categorization.sqlite3`.

Generate additive bank-side web categorization review candidates:

```powershell
python main.py --generate-bank-web-review-candidates
python main.py --generate-bank-web-review-candidates --batch-date 20260404
```

This writes `bank/output/<batch>/categorization_review_queue.csv` for the selected or latest valid bank batch.

Generate additive card-side web categorization review candidates:

```powershell
python main.py --generate-card-web-review-candidates
python main.py --generate-card-web-review-candidates --card-statement-key 202601_UBSCCinvoice_0000700027861090_20260108
```

This writes `cards/output/<statement-key>/categorization_review_queue.csv` for the selected or latest valid card statement.

Apply reviewed bank web categorization decisions:

```powershell
python main.py --apply-bank-web-review-csv bank/output/20260404/categorization_review_queue.csv
```

Apply reviewed card web categorization decisions:

```powershell
python main.py --apply-card-web-review-csv cards/output/202601_UBSCCinvoice_0000700027861090_20260108/categorization_review_queue.csv
```

Current web review apply behavior is intentionally conservative:

- blank `review_decision` rows are ignored
- accepted values such as `validated`, `approve`, or `accepted` promote local knowledge
- rejected values such as `rejected` or `reject` persist rejection memory
- deferred values such as `deferred` or `defer` keep the suggestion persisted without promoting it
- bank applies reprocess the affected bank batch after promotion
- card applies reprocess the affected card statement after promotion
- validated suggestions create merchant mappings and aliases, and create an exact-merchant local rule only when the merchant signal is stable enough

Export the current historical-ledger validation workbook without changing stored data:

```powershell
python main.py --export-validation-workbook
```

The workbook is written to `bank/output/<latest_batch_or_run>/financial_validation_report.xlsx` by default. You can also target a specific output folder name or path:

```powershell
python main.py --export-validation-workbook --batch-date 20260430
python main.py --export-validation-workbook --validation-output bank/output/20260430/financial_validation_report.xlsx
```

Export a prioritized semantic suspects CSV without changing stored data:

```powershell
python main.py --export-semantic-suspects-csv
```

By default this writes `bank/output/<latest_batch_or_run>/semantic_suspects.csv`. You can also target a specific batch output folder or an explicit path:

```powershell
python main.py --export-semantic-suspects-csv --batch-date 20260430
python main.py --export-semantic-suspects-csv --semantic-suspects-output bank/output/20260430/semantic_suspects.csv
```

This export now writes two additive files in the same output folder:

- `semantic_suspects.csv` keeps the broad diagnostic list and now includes `review_bucket`, `review_priority_score`, `review_priority_rank`, and `exclusion_reason`
- `semantic_review_candidates.csv` contains the smaller review-first subset, excludes structural non-review rows such as opening balances or carry-forward lines, and stays sorted by review priority descending

Export an editable manual-review template for only the narrowed semantic review candidates:

```powershell
python main.py --export-semantic-review-candidates-template
```

By default this writes `bank/output/<latest_batch_or_run>/semantic_review_candidates_template.csv`.

The template is additive and review-only:

- it contains only the current semantic review candidates, not the full suspects list
- it preserves the current semantic context fields used for human review
- it adds blank editable columns `review_financial_role` and `review_note`
- it does not apply overrides automatically or change any stored `financial_role`
- it is intended to stay compatible with manual review flows that key off `transaction_id` plus reviewer-entered override columns

Apply reviewer-entered `review_financial_role` values from a semantic review CSV:

```powershell
python main.py --apply-semantic-review-csv bank/output/20260404/semantic_review_candidates_template.csv
```

Current apply behavior is intentionally narrow and additive:

- rows with blank `review_financial_role` are ignored
- rows where `review_financial_role` already matches `financial_role` still count as an explicit review and now persist review lifecycle state without creating a semantic override
- only valid `financial_role` values are accepted
- applied rows use the existing manual override persistence path
- `review_note` is now persisted as semantic review workflow context
- review lifecycle state is now stored in SQLite tables `semantic_review_state` and `semantic_review_events`
- the CSV/template flow remains the human work surface; diagnostics and candidate exports are still file-based

Semantic review workflow persistence is intentionally minimal and additive:

- `semantic_review_state` stores the current workflow state per transaction, including `status`, `current_note`, `last_review_financial_role`, `last_review_source`, and `last_reviewed_at`
- `semantic_review_events` stores append-only review lifecycle history for state changes such as CSV-applied reviews and deterministic backfill of existing manual overrides
- existing rows in `transaction_financial_semantic_overrides` are backfilled conservatively as `reviewed` entries with source `override_backfill` when the new tables are first created
- this does not replace manual override persistence, semantic suspect scoring, workbook exports, or the existing desktop and web review surfaces

Export a read-only semantic override impact report:

```powershell
python main.py --report-semantic-override-impact
```

This writes two additive files in the latest batch output folder:

- `semantic_override_impact_report.md` for human-readable review
- `semantic_override_impact.csv` for structured inspection

The impact report does not require a persisted before-snapshot. For transactions with manual semantic overrides, it recomputes an in-memory baseline without the override, compares current suspect score and rank against that baseline, and highlights the highest-priority review candidates that still remain after the first override pass.

Optional environment settings for the default live lookup path:

```powershell
$env:FINANCE_MVP_DISABLE_WEB_ENRICHMENT = "1"
$env:FINANCE_MVP_WEB_ENRICHMENT_PROVIDER = "duckduckgo"
$env:FINANCE_MVP_WEB_ENRICHMENT_API_URL = "https://api.duckduckgo.com/"
$env:FINANCE_MVP_WEB_ENRICHMENT_TIMEOUT_SECONDS = "4"
$env:FINANCE_MVP_WEB_ENRICHMENT_USE_ENV_PROXY = "0"
```

Provider configuration notes:

- the default provider path is `finance_mvp/categorization/web_enrichment.py`
- `SafeDuckDuckGoMerchantLookupProvider` targets `https://api.duckduckgo.com/` by default
- configuration comes from `FINANCE_MVP_WEB_ENRICHMENT_PROVIDER`, `FINANCE_MVP_WEB_ENRICHMENT_API_URL`, `FINANCE_MVP_WEB_ENRICHMENT_TIMEOUT_SECONDS`, and `FINANCE_MVP_WEB_ENRICHMENT_USE_ENV_PROXY`
- if loopback proxy variables such as `HTTP_PROXY=http://127.0.0.1:9` are present, the provider now defaults to a direct connection unless `FINANCE_MVP_WEB_ENRICHMENT_USE_ENV_PROXY=1` is set explicitly
- the provider stays optional and the app still works offline when the lookup path is unavailable

Test provider connectivity and write a diagnostics report:

```powershell
python diagnostics/test_web_enrichment_provider.py
```

This writes `diagnostics/provider_connectivity_report.md` and shows:

- the active provider
- effective endpoint and port
- whether the endpoint is localhost or remote
- whether a loopback proxy was detected and bypassed
- the legacy query versus the improved query used for probing

List discovered batches:

```powershell
python main.py --list-batches
```

Run tests:

```powershell
python -m pytest
python -m unittest discover -s tests
```

Pytest now defaults to `-p no:cacheprovider` via repo-level `pytest.ini` so normal runs do not create `.pytest_cache` and related cache-provider temp surfaces.

If empty root-level `pytest-cache-files-*` directories were left behind by earlier runs, remove only those empty directories with:

```powershell
python scripts/cleanup_empty_pytest_temp_dirs.py
```

## Extending categorization

To improve categorization quality over time:

- add or edit rules in SQLite or through the UI actions
- create merchant aliases for noisy descriptions
- maintain canonical-merchant defaults in the Merchant Mapping tab
- use manual overrides for one-off corrections
- use "Apply To Similar" when a merchant pattern is stable
- use "Create Rule" when a manual correction should become deterministic behavior
- inspect categorization source and enrichment fields before assuming web enrichment was involved

This keeps categorization additive while preserving the existing reconciliation engine and audit trail.

## Local-first enrichment suppression

Obvious recurring merchants should not consume live enrichment attempts when local logic can classify them first.

The current baseline local handling covers recurring merchants such as:

- `IWB Industrielle Werke Basel`
- `SERAFE`
- `Finanzverwaltung`
- `Universitatsspital Basel`
- `SwissCaution`
- `PAUL Saint Louis`

These baseline mappings run locally before cached or live web enrichment and reduce unnecessary lookup attempts without changing reconciliation fields or categorization precedence.
