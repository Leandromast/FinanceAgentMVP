# Fingerprint Migration Report

- account: `CH730023423415812440K`
- account_key: `iban:CH730023423415812440K`
- historical transactions (active): `204`
- historical transactions (all): `207`
- v1 fingerprint rows: `207`
- v2 fingerprint rows: `204`
- repair rows recorded: `3`
- v2 aliases upserted this run: `204`
- duplicate groups detected this run: `0`
- repaired overlap rows this run: `0`
- repaired batches this run: `none`

## Current dedupe behavior

- preferred fingerprint version: `v2`
- legacy fingerprint version kept readable: `v1`
- new imports check stable v2 fingerprints first and only coexist with legacy v1 rows for auditability
- repaired duplicates are invalidated in-place and their batch links are rewritten to the canonical historical transaction
