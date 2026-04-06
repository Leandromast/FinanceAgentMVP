# FinanceAgentMVP Web Prototype

This folder contains an isolated, read-only web prototype for FinanceAgentMVP.

It is intentionally separate from the desktop app and current Python runtime.

## Scope

- Prototype-only web shell for the agreed migration direction
- React + TypeScript frontend with fixture JSON
- No backend integration
- No database access
- No calls into current FinanceAgentMVP Python services
- No writes to files or SQLite

## What this demonstrates

- Desktop-faithful browser translation of the current Tkinter UI
- Top batch toolbar plus selected-batch detail panel
- Notebook-style tab structure matching the desktop workflow
- Read-only screens for:
  - Transactions
  - Anomalies
  - Statement Summary
  - CSV/PDF Comparison
  - Batch Diagnostics
  - Import History
  - Monthly Summary
  - Historical Transactions
  - Categorization
  - Merchant Mapping
  - Rules

## What this does not do

- It does not replace the desktop UI
- It does not run reconciliation
- It does not run categorization
- It does not read historical ledger state
- It does not edit rules, mappings, or semantic overrides
- It does not connect to production logic

## Install

```bash
cd apps/web-prototype
npm install
```

## Run

```bash
cd apps/web-prototype
npm run dev
```

Then open the local Vite URL shown in the terminal, typically:

```text
http://127.0.0.1:5173
```

## Optional production build

```bash
cd apps/web-prototype
npm run build
npm run preview
```

## Prototype data

All data is static fixture data stored in `src/data/`.

These JSON files are shaped to resemble the FinanceAgentMVP domain, but they are not loaded from the real app:

- `shell.json`
- `imports.json`
- `transactions.json`
- `anomalies.json`
- `text_panels.json`
- `historical_transactions.json`
- `categorization.json`
- `merchant_mapping.json`
- `rules.json`

See `DESKTOP_MAPPING.md` for the desktop-to-web structure mapping used in this pass.

## Safety statement

This prototype is additive only. It does not modify the existing FinanceAgentMVP desktop app, runtime behavior, or business logic.
