# Operations UI Operator Checklist

## Entrypoint Positioning

- `launch_operational_review.py` is the recommended daily-use desktop entrypoint.
- `main.py` remains available as the legacy UI for deeper historical, reconciliation, and full rule-authoring workflows.
- `launch_audit_review.py` remains available for specialized audit/review work.
- The operations UI now shows a read-only `UI Navigation` strip that reminds operators when to stay in this surface and when to switch to legacy or audit review.

## Transactions Tab

- Bank transaction filters now support operator maintenance slices for `uncategorized`, `needs review`, `low confidence (<0.80)`, `recurring candidate`, and `duplicate overlap flagged` rows.
- Bank transaction filters now support bank-specific `batch` and `account` scope narrowing using the loaded row metadata.
- Category and Subcategory can be edited directly in the transaction grid by double-clicking either cell. The direct edit still goes through the same confirmation preview and manual override save path as the button workflow.
- The selected transaction detail panel and maintenance actions now sit below the transaction grids so the bank/card grids remain the dominant working surface.
- `Bulk Apply To Visible Rows` sits directly below the filters and applies Category/Subcategory to the rows currently visible in the active bank or card grid after a preview/confirmation step.
- `Save Category/Subcategory Only`: shows a preview/confirmation, then persists a manual category/subcategory override for the selected bank or card transaction rows.
- `Save Category/Subcategory + Create Narrow Rule`: uses the same category/subcategory save path, then creates a narrow local rule from the selected transaction context. This action is limited to exactly one selected transaction so the operator knows which row seeds the rule.
- Card category writes in both the selected-rows flow and the visible-rows bulk flow remain limited to economic rows only and reject non-economic row types such as `payment`, `opening_balance`, and `adjustment`.
- `Save as Alias`: persists a merchant alias in the source-specific categorization database.
- `Save as Merchant Mapping`: persists a canonical merchant to category/subcategory mapping in the source-specific categorization database.
- `Create Narrow Rule Only`: persists a source-specific narrow local rule from the selected transaction context without changing the current category/subcategory override.
- `Set Review Validated` / `Set Review Pending` / `Set Review Rejected`: persist operator review state in `audit.sqlite3`. In the transactions tab, this review status is explicitly labeled as review workflow state, not payment settlement state.
- `Save Group`: persists the recurrence/group override in `audit.sqlite3`.

## Suggestions Tab

- Filter controls support triage by `review status`, `source`, `provider`, `pending vs reviewed`, and free-text search over merchant/description/evidence when present.
- `Validate`: persists the suggestion review decision, promotes local alias/mapping knowledge when applicable, and re-runs the relevant source processing path.
- `Reject`: persists the suggestion review decision and prevents the same rejected suggestion from remaining pending.
- `Defer`: persists the suggestion review decision without promoting new categorization knowledge.

## Rules Tab

- Rules && Mappings now starts with an operator-facing maintenance summary instead of leading with raw persistence grids.
- `Needs Attention` surfaces merchant maintenance pressure plus disabled local inventory that is still stored and available for review.
- `Merchant-Oriented Maintenance` centralizes merchants with current activity, showing coverage state (`mapping active`, `rule active`, `manual only`, `disabled setup`, `no local setup`) and a simple attention tier.
- `Grouping Rule Builder` is the primary operator path for reusable grouping maintenance. It starts from Merchant-Oriented Maintenance when possible and supports only three constrained templates: `Merchant`, `Merchant + Description contains`, and `Merchant + Description contains + Amount`.
- Grouping rules support explicit `Applies to` scope values of `Bank`, `Card`, and `Both`. Amount matching is labeled and interpreted using absolute transaction amount (`abs(signed_amount)`).
- `Preview Matches` shows total, bank, and card match counts plus cheap sample rows before save.
- Rules still show a condensed governance view with `rule_id`, `name`, `enabled`, `source`, first-condition summary, target category/subcategory, and priority.
- Detailed rule and mapping inventories remain available below the maintenance views for precise enable/disable/delete/clone work.
- Rule actions support `enable`, `disable`, `delete`, and `clone` for lightweight governance without opening the legacy rule editor.
- Mapping enable/disable and delete actions persist to the source-specific categorization database.

## What Persists

- Bank categorization state: `bank/categorization.sqlite3`
- Card categorization state: `cards/card_categorization.sqlite3`
- Card ledger/import state: `cards/cards.sqlite3`
- Review-state annotations: project-root `audit.sqlite3`
- Reusable grouping rules: project-root `audit.sqlite3`

## Delete Import Guardrails

- Bank batch delete exists in v1 and is intentionally preview-first.
- Delete preview reports imported rows, canonical rows removed or rehomed, duplicate-link impact, semantic-review rows removed, suggestion rows removed, category-assignment rows removed, and generated output paths removed.
- Raw bank CSV/PDF files are intentionally left on disk by the delete flow.
- Card statement deletion is intentionally blocked in v1 and should remain blocked unless a dedicated safe design is implemented.

## What Remains Audit-Only

- Overview and output text panes are read-only views over generated audit/report files.
- Duplicate and overlap panels surface diagnostics; selecting a row shows batch/source context and any resolved canonical transaction target.
- `Jump to Canonical Transaction` focuses the related bank or card transaction row when the ledger can resolve one.
- Duplicate diagnostics do not change canonical historical rows.
- The main bank transaction grid continues to show canonical active historical transactions, not duplicate repair rows.
