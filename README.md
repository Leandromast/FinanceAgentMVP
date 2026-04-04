# Personal Finance Reconciliation MVP

Local-first personal finance application that treats reconciliation as the source of truth and applies categorization only after statement integrity has been validated.

## Phase 1 vs Phase 2 vs Phase 3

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

## Features

- Detects valid statement import batches under `bank/`
- Defaults to the latest valid `YYYYMMDDtransactions.csv` + `YYYYMMDDtransactions.pdf` pair
- Parses the CSV as the canonical transaction source
- Parses the PDF as the audit source for visible balances and statement metadata
- Normalizes transactions and preserves original CSV order
- Reconciles running balances row by row, including opening balance rows
- Categorizes reconciled transactions using deterministic rules, merchant mappings, recurring heuristics, optional cached web enrichment, and manual overrides
- Stores categorization state and historical ledger state in `bank/categorization.sqlite3`
- Provides separate review views for reconciliation and categorization
- Provides a minimal read-only Import History view
- Generates:
  - `bank/output/YYYYMMDD/normalized_transactions.csv`
  - `bank/output/YYYYMMDD/reconciliation_report.json`
  - `bank/output/YYYYMMDD/anomalies.csv`
  - `bank/output/YYYYMMDD/audit_summary.txt`
  - `bank/output/YYYYMMDD/document_comparison.json`
  - `bank/output/YYYYMMDD/categorized_transactions.csv`
  - `bank/output/YYYYMMDD/categorization_rules_export.json`
  - `bank/output/YYYYMMDD/merchant_aliases_export.json`
  - `bank/output/YYYYMMDD/historical_import_report.json`
  - `bank/output/YYYYMMDD/import_overlap_report.json`

## Categorization model

Assignment priority:

1. manual override
2. local rule
3. merchant mapping
4. optional cached web enrichment, then manual live web enrichment for eligible low-confidence rows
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

Source detail is human-readable and explains why a transaction landed in its category, for example `Rule: Swiss Rail SBB`, `Merchant mapping: SBB -> Transport/Public Transport`, or `Manual edit by user`.

Initial categories are Switzerland-first and include `Income`, `Housing`, `Utilities`, `Insurance`, `Transport`, `Groceries`, `Dining`, `Health`, `Shopping`, `Cash`, `Taxes`, `Transfers`, `Investments`, `Fees`, and `Other`.

## Desktop UI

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

## Persistence

Categorization state is stored in a local SQLite database at `bank/categorization.sqlite3`.

Current tables:

- `categories`
- `category_rules`
- `merchant_aliases`
- `merchant_category_mappings`
- `category_assignments`
- `merchant_enrichment_cache`
- `accounts`
- `import_batches`
- `historical_transactions`
- `transaction_fingerprints`
- `batch_transaction_links`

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

## Run

Install the dependency:

```powershell
pip install -r requirements.txt
```

Run the desktop UI:

```powershell
python main.py
```

Process the latest batch without the UI:

```powershell
python main.py --no-ui
```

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
python -m unittest discover -s tests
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
