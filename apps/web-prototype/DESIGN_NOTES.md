# Design Notes

## Screen structure

The prototype now mirrors the current desktop notebook structure instead of the earlier sidebar-led SaaS layout:

- `Transactions`
- `Anomalies`
- `Statement Summary`
- `CSV/PDF Comparison`
- `Batch Diagnostics`
- `Import History`
- `Monthly Summary`
- `Historical Transactions`
- `Categorization`
- `Merchant Mapping`
- `Rules`

Each screen remains a review surface first, with edit controls shown only as read-only placeholders where the desktop app already exposes them.

## Navigation

- The desktop top toolbar is preserved as the primary orientation surface.
- The desktop notebook tabs are translated into a horizontal browser tab strip.
- The selected batch detail box remains directly above the tabs to preserve audit context.

## Read-only intent

This prototype intentionally keeps all actions non-destructive:

- filters are local UI-only state
- detail panels are informational only
- badges and statuses demonstrate traceability
- no mutations are persisted
- no real application services are invoked

Where the desktop app exposes editors, the web prototype shows those same sections in disabled form rather than redesigning the workflow.

## Later migration phases

This folder still only covers:

1. browser shell aligned to the desktop application
2. read-only web views using fixture data only

Later phases would add controlled actions only after structural parity is accepted.

## Intentional omissions

- no API layer
- no Python bridge
- no SQLite reads
- no synchronization with the desktop UI
- no logic migration from the existing runtime
