# Web Enrichment Audit

Date: 2026-04-03
Repository: `C:\Users\Administrator\Desktop\FinanceAgentMVP`

## Verdict

- Web enrichment: partially implemented in code, not active in the normal application flow.
- Merchant Mapping screen: empty because the underlying `merchant_category_mappings` table is empty, not because of a binding or rendering failure.

## Current SQLite Snapshot

Database path:

- `bank/categorization.sqlite3`

Observed row counts in the current local database:

- `category_assignments`: 204
- `category_rules`: 15
- `categories`: 17
- `merchant_aliases`: 0
- `merchant_category_mappings`: 0
- `merchant_enrichment_cache`: 0

Observed categorization source counts:

- `manual_override`: 32
- `local_rule`: 110
- `merchant_mapping`: 0
- `web_enrichment`: 0
- `heuristic`: 49
- `uncategorized`: 13

Observed enrichment status counts:

- `not_applicable`: 170
- `not_attempted`: 34

## Evidence: Web Enrichment Implementation

### Implemented code path

The enrichment hook exists in these files:

- `finance_mvp/categorization/services.py`
- `finance_mvp/categorization/web_enrichment.py`
- `finance_mvp/categorization/repository.py`

The lookup path is:

1. `process_batch(...)` in `finance_mvp/services/reconciliation_service.py`
2. `categorize_reconciled_transactions(...)` in `finance_mvp/categorization/services.py`
3. `_build_assignment(...)` in `finance_mvp/categorization/services.py`
4. `OptionalWebMerchantEnricher.lookup(...)` in `finance_mvp/categorization/web_enrichment.py`

### What performs the lookup

Lookup is performed by:

- `OptionalWebMerchantEnricher.lookup(...)`

The caller is:

- `_build_assignment(...)`

### Provider used

No real provider is wired into the production path.

`OptionalWebMerchantEnricher` is only a wrapper around an optional callable:

- `lookup_client: WebLookupClient | None = None`

If no client is supplied, `lookup(...)` returns `None` immediately.

### Real provider or stub

Current production behavior is effectively a placeholder.

Reason:

- `process_batch(...)` calls `categorize_reconciled_transactions(result, bank_root)` with no `web_enricher` argument.
- `categorize_reconciled_transactions(...)` then does `web_enricher or OptionalWebMerchantEnricher()`.
- That default enricher has `lookup_client=None`.

So the runtime app has enrichment plumbing, caching schema, and assignment fields, but no live provider.

### Trigger conditions

Enrichment is only considered when all of the following are true inside `_build_assignment(...)`:

- there is no `manual_override`
- no matching `local_rule`
- no enabled `merchant_mapping`
- no recurring heuristic match
- fallback source is `heuristic` or `uncategorized`
- fallback confidence is below `0.70`

Then it:

1. builds a lookup key from raw description + canonical merchant
2. checks `merchant_enrichment_cache`
3. uses cached enrichment if present
4. otherwise attempts a fresh lookup only if `lookup_client` is not `None`

### Automatic or manual

The designed behavior is automatic after reconciliation and during categorization.

In the shipped application flow, no actual fresh lookup runs because no lookup client is provided.

### Only for uncategorized / low-confidence rows

Yes.

The code only reaches enrichment from the low-confidence fallback branch described above. This matches the intended guardrail.

### Persistence / cache

Web enrichment results are persisted in:

- table: `merchant_enrichment_cache`
- file: `bank/categorization.sqlite3`

Per-transaction visibility is persisted in:

- table: `category_assignments`
- fields: `enrichment_status`, `enrichment_source`, `enrichment_confidence`, `inferred_website`, `inferred_business_type`

There is no separate audit log of attempted lookups. The visible record today is the assignment-level status fields plus cache rows when a lookup succeeds.

## Evidence: Categorization Pipeline Currently In Use

Observed in the current database:

- `manual_override`: in use
- `local_rule`: in use
- `merchant_mapping`: not in use
- `web_enrichment`: not in use
- `heuristic`: in use

Why:

- `category_assignments` contains rows for `manual_override`, `local_rule`, `heuristic`, and `uncategorized`
- `merchant_mapping` count is zero
- `web_enrichment` count is zero
- `merchant_enrichment_cache` has zero rows

## Why The Merchant Mapping Tab Is Empty

Primary cause:

- the underlying `merchant_category_mappings` table is empty

Supporting evidence:

- the UI populates the tab by calling `list_merchant_mappings(self.bank_root)` in `finance_mvp/ui/app.py`
- that call reads directly from `CategorizationRepository.fetch_merchant_mappings()`
- the UI only applies optional merchant/category text filters after reading the rows
- the current database row count for `merchant_category_mappings` is `0`

What is not happening:

- merchant mappings are not auto-generated from assignments
- merchant mappings are not auto-created from aliases
- merchant mappings are not auto-created from web enrichment

How mappings are created today:

- explicitly through `save_merchant_mapping(...)`
- currently exposed from the Merchant Mapping UI editor
- used in tests

Conclusion:

- the empty screen is caused by empty persisted data, not by a UI binding bug

## Relevant Tables

- `categories`
- `category_rules`
- `category_rule_conditions`
- `merchant_aliases`
- `merchant_category_mappings`
- `category_assignments`
- `merchant_enrichment_cache`

## What Is Persisted Today

Persisted:

- category assignments
- category source
- source detail
- rule linkage
- manual override flag
- needs review flag
- merchant aliases
- merchant mappings when explicitly saved
- web enrichment cache when a real lookup succeeds
- enrichment visibility fields per assignment

Not persisted as a standalone log:

- every attempted web lookup event
- every skipped reason as a separate event table

## Diagnostic Addition

Added a read-only helper and script:

- `finance_mvp/categorization/diagnostics.py`
- `diagnostics/print_categorization_diagnostics.py`

Usage:

```powershell
python diagnostics/print_categorization_diagnostics.py
```

This prints:

- current categorization source counts
- merchant mapping row count
- web enrichment cache row count
- uncategorized row count
- enrichment status counts
- active database path
