# Persistence Audit

## Executive Summary

The repository already persists the core cross-run operational state in `bank/categorization.sqlite3`:

- categorization definitions and decisions: `categories`, `category_rules`, `category_rule_conditions`, `merchant_aliases`, `merchant_category_mappings`, `category_assignments`, `merchant_enrichment_cache`
- historical ledger state: `accounts`, `import_batches`, `historical_transactions`, `transaction_fingerprints`, `batch_transaction_links`, `historical_transaction_repairs`
- financial semantics and monthly ledger state: `transaction_financial_semantics`, `transaction_financial_semantic_overrides`, `monthly_account_summary`

That is the right direction. The application already remembers the data that materially changes future product behavior in categorization, deduplication, historical import continuity, semantic overrides, and monthly aggregation.

The following should clearly remain file-based:

- raw bank statement inputs under `bank/`
- batch-scoped audit exports under `bank/output/YYYYMMDD/`
- ad hoc diagnostics under `diagnostics/`
- web prototype snapshot JSON under `apps/web-prototype/src/data/`

The main persistence gap is not the base ledger. It is higher-level derived review state that is still mostly export-driven:

- semantic review queue state and reviewer workflow context
- override impact and review audit snapshots
- richer monthly category and policy-style inclusion views
- diagnostics that may become operational if they start driving repeated analyst workflows

Those datasets currently exist mainly as CSV, JSON, Markdown, or XLSX outputs. They are useful for inspection today, but several of them represent future operational workflow state rather than pure export artifacts.

## Inventory

| artifact_or_dataset | current_location | current_format | classification | survives_across_runs | affects_future_financial_logic | should_be_persisted_in_sqlite | priority | rationale |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bank CSV statements | `bank/YYYYMMDDtransactions.csv` | CSV | raw_input | yes | yes, as raw import source | no | none | Canonical transaction import source and audit trail. Should stay immutable and file-based. |
| Bank PDF statements | `bank/YYYYMMDDtransactions.pdf` | PDF | raw_input | yes | yes, as audit validation source | no | none | Audit document, statement metadata source, and evidence file. Should stay file-based. |
| Batch discovery state | scanned from `bank/` at runtime | filenames/directories | raw_input | yes | yes | no | none | Discovery is deterministic from filesystem and should not be duplicated into another source of truth. |
| Categories | SQLite `categories` | SQLite table | operational_state | yes | yes | already persisted | none | Shared reference data for categorization and rule validation. |
| Category rules | SQLite `category_rules`, `category_rule_conditions` | SQLite tables | operational_state | yes | yes | already persisted | none | Directly changes future categorization behavior and must survive across runs. |
| Merchant aliases | SQLite `merchant_aliases` | SQLite table | operational_state | yes | yes | already persisted | none | Merchant normalization memory. Operational state, not a report. |
| Merchant default mappings | SQLite `merchant_category_mappings` | SQLite table | operational_state | yes | yes | already persisted | none | Reusable categorization behavior with enable/disable state and last-used metadata. |
| Transaction category assignments | SQLite `category_assignments` | SQLite table | operational_state | yes | yes | already persisted | none | Persistent categorization decisions, manual overrides, review flags, enrichment trace, recurring-candidate flags. |
| Web enrichment cache | SQLite `merchant_enrichment_cache` | SQLite table | operational_state | yes | yes | already persisted | none | Optional but operational because it changes future categorization without network dependence. |
| Accounts | SQLite `accounts` | SQLite table | operational_state | yes | yes | already persisted | none | Stable account identity across imports. |
| Import batch registry | SQLite `import_batches` | SQLite table | operational_state | yes | yes | already persisted | none | Historical import continuity, overlap analysis, and batch-level audit metadata. |
| Historical transactions | SQLite `historical_transactions` | SQLite table | operational_state | yes | yes | already persisted | none | First-class historical ledger and basis for semantics, monthly summaries, and dedupe. |
| Fingerprint registry | SQLite `transaction_fingerprints` | SQLite table | operational_state | yes | yes | already persisted | none | Explicit deduplication state used in future imports. |
| Batch-to-transaction linkage | SQLite `batch_transaction_links` | SQLite table | operational_state | yes | yes | already persisted | none | Auditability for inserted vs duplicate rows and batch lineage. |
| Historical repair log | SQLite `historical_transaction_repairs` | SQLite table | operational_state | yes | yes | already persisted | none | Important for auditable dedupe repair history. |
| Financial semantics | SQLite `transaction_financial_semantics` | SQLite table | operational_state | yes | yes | already persisted | none | Operational semantic classification used by monthly aggregation and review screens. |
| Manual semantic overrides | SQLite `transaction_financial_semantic_overrides` | SQLite table | operational_state | yes | yes | already persisted | none | Explicit manual decisions that must survive refreshes and future runs. |
| Monthly account summaries | SQLite `monthly_account_summary` | SQLite table | operational_state | yes | yes | already persisted | none | Materialized monthly ledger state already treated as first-class persistence. |
| Normalized batch transactions export | `bank/output/YYYYMMDD/normalized_transactions.csv` | CSV | human_export | no | not directly | no | none | Batch-scoped review/export of normalized reconciliation rows. Derived from raw files and runtime logic. |
| Reconciliation report | `bank/output/YYYYMMDD/reconciliation_report.json` | JSON | human_export | no | not directly | no | none | Human-readable batch snapshot. Useful audit artifact, not operational memory. |
| Anomalies export | `bank/output/YYYYMMDD/anomalies.csv` | CSV | human_export | no | not directly | maybe later | low | Current anomaly rows are batch diagnostics. Persist only if future workflow needs anomaly lifecycle tracking. |
| Audit summary | `bank/output/YYYYMMDD/audit_summary.txt` | text | human_export | no | not directly | no | none | Readable statement audit output; better as file. |
| CSV/PDF document comparison | `bank/output/YYYYMMDD/document_comparison.json` | JSON | human_export | no | not directly | maybe later | low | Batch validation artifact. Could remain export-only unless future batch approval workflow depends on historical comparison state. |
| Categorized transactions export | `bank/output/YYYYMMDD/categorized_transactions.csv` | CSV | human_export | no | not directly | no | none | Export view of persisted `category_assignments` plus batch rows. Redundant with SQLite state. |
| Categorization rules export | `bank/output/YYYYMMDD/categorization_rules_export.json` | JSON | human_export | no | indirectly | no | none | Read-only snapshot of already persisted rules. |
| Merchant aliases export | `bank/output/YYYYMMDD/merchant_aliases_export.json` | JSON | human_export | no | indirectly | no | none | Read-only snapshot of already persisted alias state. |
| Historical import report | `bank/output/YYYYMMDD/historical_import_report.json` | JSON | human_export | no | indirectly | no | none | Exported view of already persisted import-batch state. |
| Import overlap report | `bank/output/YYYYMMDD/import_overlap_report.json` | JSON | derived_snapshot | no | indirectly | maybe later | low | Snapshot of overlap analysis already summarized inside `import_batches.overlap_summary_json`. File export is appropriate. |
| Financial semantics report | `bank/output/YYYYMMDD/financial_semantics_report.json` | JSON | human_export | no | indirectly | no | none | Report of already persisted semantics. |
| Monthly summary export | `bank/output/YYYYMMDD/monthly_summary.json` | JSON | derived_snapshot | no | yes | already persisted at summary level | none | Export is redundant with `monthly_account_summary`. Keep file as batch-scoped snapshot. |
| Monthly category summary export | `bank/output/YYYYMMDD/monthly_category_summary.csv` | CSV | derived_snapshot | no | yes | yes | medium | Not persisted directly. It is recomputed from historical rows and categories and may become useful first-class state if future screens/filtering depend on it. |
| Financial validation workbook | `bank/output/YYYYMMDD/financial_validation_report.xlsx` | XLSX | human_export | no | not directly | no | none | Manual validation pack assembled from persisted/imported data. This should remain a file artifact. |
| Semantic suspects list | `bank/output/YYYYMMDD/semantic_suspects.csv` | CSV | temporary_diagnostic | no | indirectly | maybe later | medium | Currently diagnostic output. If semantic review becomes an iterative workflow, queue membership and scoring may deserve persistence. |
| Semantic review candidate subset | `bank/output/YYYYMMDD/semantic_review_candidates.csv` | CSV | temporary_diagnostic | no | indirectly | yes | high | This is the current review queue, but it only exists as an export. If reviewer workflow expands, queue state should move into SQLite. |
| Semantic review template | `bank/output/YYYYMMDD/semantic_review_candidates_template.csv` | CSV | human_export | no | indirectly | maybe later | medium | Template itself should stay file-based, but reviewer workflow metadata behind it likely should not remain file-only. |
| Semantic override impact CSV/Markdown | `bank/output/YYYYMMDD/semantic_override_impact.csv`, `semantic_override_impact_report.md` | CSV/Markdown | derived_snapshot | no | indirectly | yes | medium | Currently recomputed on demand. If override governance or audit history matters, summarized impact history should be persisted separately. |
| Batch discovery report | `diagnostics/batch_discovery_report.md` | Markdown | temporary_diagnostic | no | no | no | none | Debug/reporting aid only. |
| Web enrichment debug/failure reports | `diagnostics/*.md`, `diagnostics/*.json` | Markdown/JSON | temporary_diagnostic | no | no | no | none | Diagnostics for provider behavior, not operational product state. |
| Fingerprint migration report | `diagnostics/fingerprint_migration_report.md` | Markdown | temporary_diagnostic | no | indirectly | no | none | Human-readable maintenance output. Underlying repair/fingerprint state is already persisted. |
| Deduplication repair report | `diagnostics/deduplication_repair_*.md` | Markdown | temporary_diagnostic | no | indirectly | no | none | Human-readable report over already persisted repair rows and batch-link updates. |
| Web prototype data snapshots | `apps/web-prototype/src/data/*.json` | JSON | derived_snapshot | no | no | no | none | Static presentation snapshots for the prototype, not authoritative state. Should not be treated as persistence. |
| Reviewer notes from semantic template | only present in exported template column `review_note`; not persisted | CSV column | derived_snapshot | no | potentially | yes | high | Reviewer-entered context is currently discarded. If manual semantic review becomes operational, this should become first-class persisted review state. |
| Semantic review status lifecycle | implied by suspects/candidates exports; not persisted | n/a | operational_state | no | yes | yes | high | There is no persisted notion of reviewed, dismissed, queued, deferred, or rationale-linked semantic cases. |
| Monthly policy / inclusion views | implied by monthly summaries and workbook diagnostics; not persisted separately | derived in memory / exports | derived_snapshot | no | yes | yes | medium | Current monthly totals are persisted, but not richer role-based policy slices that future planning/reporting likely needs. |
| Recurrence candidates | only embedded as `is_recurring_candidate` per assignment in `category_assignments` | SQLite field | operational_state | yes | yes | partly already persisted | low | Per-transaction recurring-candidate signal is persisted, but there is no canonical recurring-series entity yet. Add only when actual recurring workflow arrives. |

## Recommended Next Persistence Upgrades

Ordered conservatively and without changing current runtime behavior.

1. Persist semantic review workflow state.
   Current gap:
   `semantic_review_candidates.csv` and `semantic_review_candidates_template.csv` are the practical review queue, but queue membership, reviewer status, and reviewer notes are not first-class state.
   Why first:
   This is the clearest case where a derived export is already acting like an operational workflow surface.
   Suggested future shape:
   A small SQLite review table keyed by `historical_transaction_id` with fields such as `review_status`, `last_reviewed_at`, `review_note`, `review_source_export_batch`, and `resolved_financial_role`.
   Risk note:
   Do not let persisted review state overwrite `transaction_financial_semantics` or manual override semantics automatically without an explicit apply step.

2. Persist reviewer notes and semantic-review provenance separately from manual overrides.
   Current gap:
   `review_note` exists in the template but is intentionally not persisted.
   Why next:
   Analysts will lose context between review passes, which makes repeated exports brittle.
   Suggested future shape:
   A review-comments or semantic-review-events table rather than storing notes inside the core semantics tables.
   Risk note:
   Keep this additive. Notes should not become required for override application.

3. Persist monthly category summary as first-class aggregate state if it becomes a real product surface.
   Current gap:
   `monthly_category_summary.csv` is recomputed for exports and workbook generation, but there is no persisted month/category/subcategory aggregate table.
   Why next:
   It is a natural future dependency for filters, historical category trends, richer validation screens, and planning layers.
   Risk note:
   Only add after there is a concrete query or UI need. Do not duplicate monthly aggregates prematurely.

4. Persist semantic override impact history only if override governance becomes recurring.
   Current gap:
   `semantic_override_impact.csv` and `semantic_override_impact_report.md` are recomputed snapshots with no historical memory.
   Why useful:
   Helpful for audit trails if the team later wants to know whether overrides reduced risk over time or which overrides have little effect.
   Risk note:
   This should be a separate historical snapshot/event table, not a mutation of core semantics rows.

5. Persist anomaly/review lifecycle only when anomalies become actionable tasks.
   Current gap:
   `anomalies.csv` and semantic suspect exports are review artifacts, but the app has no cross-run issue-tracking concept.
   Why candidate:
   If the product later needs “acknowledged”, “false positive”, or “resolved” states, export-only artifacts will be insufficient.
   Risk note:
   Keep this out of the core reconciliation ledger until there is a concrete triage workflow.

## Explicit Non-Goals

The following should not be migrated now:

- raw bank CSV and PDF files
- existing batch-scoped reconciliation exports such as `normalized_transactions.csv`, `reconciliation_report.json`, `audit_summary.txt`, and `document_comparison.json`
- validation workbook output
- diagnostics under `diagnostics/`
- prototype snapshot JSON under `apps/web-prototype/src/data/`
- existing SQLite schema or runtime persistence behavior
- any persistence of transient UI state for the desktop app or web prototype
- any forecast, budget, or planning persistence beyond the current semantic and monthly ledger already implemented

## Read-Only Findings From Current Repository State

Current database file:

- `bank/categorization.sqlite3`

Observed non-system tables and row counts in this checkout:

| table | rows |
| --- | ---: |
| `accounts` | 1 |
| `batch_transaction_links` | 207 |
| `categories` | 17 |
| `category_assignments` | 207 |
| `category_rule_conditions` | 4 |
| `category_rules` | 15 |
| `historical_transaction_repairs` | 3 |
| `historical_transactions` | 207 |
| `import_batches` | 2 |
| `merchant_aliases` | 0 |
| `merchant_category_mappings` | 0 |
| `merchant_enrichment_cache` | 0 |
| `monthly_account_summary` | 11 |
| `transaction_financial_semantic_overrides` | 9 |
| `transaction_financial_semantics` | 204 |
| `transaction_fingerprints` | 411 |

This confirms that the repository already persists the core operational surfaces. The largest remaining gaps are workflow-oriented derived datasets rather than missing ledger fundamentals.
