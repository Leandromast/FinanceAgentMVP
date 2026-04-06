# Batch Discovery Report

- Configured bank root: `C:\Users\Administrator\Desktop\FinanceAgentMVP\bank`
- Resolved bank root: `C:\Users\Administrator\Desktop\FinanceAgentMVP\bank`
- Latest valid batch: `20260404`
- Valid batch count: `2`
- Total entries scanned: `6`

## All Entries Found In bank/
- `20260403transactions.csv` -> Matched expected batch file pattern for 20260403 (CSV)
- `20260403transactions.pdf` -> Matched expected batch file pattern for 20260403 (PDF)
- `20260404transactions.csv` -> Matched expected batch file pattern for 20260404 (CSV)
- `20260404transactions.pdf` -> Matched expected batch file pattern for 20260404 (PDF)
- `categorization.sqlite3` -> Ignored because the filename does not match YYYYMMDDtransactions.csv or YYYYMMDDtransactions.pdf
- `output` -> Ignored directory entry; only top-level files are considered for batch discovery

## Files Matching Expected Batch Naming Convention
- `20260403transactions.csv` -> batch `20260403` (csv)
- `20260403transactions.pdf` -> batch `20260403` (pdf)
- `20260404transactions.csv` -> batch `20260404` (csv)
- `20260404transactions.pdf` -> batch `20260404` (pdf)

## Batches Considered Valid
- `20260404` -> CSV `C:\Users\Administrator\Desktop\FinanceAgentMVP\bank\20260404transactions.csv` | PDF `C:\Users\Administrator\Desktop\FinanceAgentMVP\bank\20260404transactions.pdf`
- `20260403` -> CSV `C:\Users\Administrator\Desktop\FinanceAgentMVP\bank\20260403transactions.csv` | PDF `C:\Users\Administrator\Desktop\FinanceAgentMVP\bank\20260403transactions.pdf`

## Files Ignored And Why
- `categorization.sqlite3` -> Ignored because the filename does not match YYYYMMDDtransactions.csv or YYYYMMDDtransactions.pdf
- `output` -> Ignored directory entry; only top-level files are considered for batch discovery

## Invalid Or Incomplete Batches
- No invalid or incomplete batches.
