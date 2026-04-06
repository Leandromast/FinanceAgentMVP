# Desktop To Web Mapping

The current desktop UI in `finance_mvp/ui/app.py` was used as the structural source of truth for this prototype pass.

## Tab Mapping

- Desktop `Transactions` -> Web `Transactions`
  Equivalent: same leading review surface, same transaction-first priority, same core columns, same opening-balance and reconciliation highlighting.
  Web change: row selection is only used for table emphasis; no backend action is triggered.

- Desktop `Anomalies` -> Web `Anomalies`
  Equivalent: dedicated anomaly table with the same review purpose and column set.
  Web change: severity is rendered with badges for faster scanning.

- Desktop `Statement Summary` -> Web `Statement Summary`
  Equivalent: read-only text panel for statement-level audit output.
  Web change: shown in a scrollable `<pre>` area styled like a desktop text pane.

- Desktop `CSV/PDF Comparison` -> Web `CSV/PDF Comparison`
  Equivalent: read-only comparison output focused on integrity and variance review.
  Web change: none beyond browser text rendering.

- Desktop `Batch Diagnostics` -> Web `Batch Diagnostics`
  Equivalent: discovery and batch-validation diagnostics remain a plain text audit surface.
  Web change: none beyond browser text rendering.

- Desktop `Import History` -> Web `Import History`
  Equivalent: historical import status remains a read-only audit view.
  Web change: kept as text, matching the desktop text-tab pattern rather than the earlier prototype table redesign.

- Desktop `Monthly Summary` -> Web `Monthly Summary`
  Equivalent: monthly ledger output remains a text review surface.
  Web change: kept as a text panel instead of summary cards.

- Desktop `Historical Transactions` -> Web `Historical Transactions`
  Equivalent: override editor above the table, then dense historical rows underneath.
  Web change: controls are visible but disabled because the prototype is read-only.

- Desktop `Categorization` -> Web `Categorization`
  Equivalent: filters, dense categorization table, bulk actions, manual actions, and traceability panel all remain in the same order.
  Web change: filters are local UI-only; action buttons are disabled.

- Desktop `Merchant Mapping` -> Web `Merchant Mapping`
  Equivalent: search panel, mapping table, then mapping editor.
  Web change: editor remains visible but disabled.

- Desktop `Rules` -> Web `Rules`
  Equivalent: rules table first, then rule editor, ALL conditions, preview, and test panels.
  Web change: editor and test actions are disabled.

## Shell Mapping

- Desktop top batch controls -> Web top toolbar with batch selector, `Refresh Batches`, `Run Reconciliation`, and `Export Validation Workbook`.
- Desktop `Selected Batch` detail box -> Web `Selected Batch` panel with the same audit-oriented file/path summary.
- Desktop notebook mental model -> Web horizontal tab strip instead of the earlier sidebar-led product navigation.

## Data Boundary

- All screens remain fixture-driven from `src/data/*.json`.
- No Python service calls were added.
- No SQLite access was added.
- No writes are performed.
