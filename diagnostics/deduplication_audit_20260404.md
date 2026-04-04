# Deduplication Audit For Real Overlap Between `20260403` and `20260404`

## Scope

This audit only covers the real overlap between:

- batch `20260403` (`import_batch_id = 1`)
- batch `20260404` (`import_batch_id = 33`)

Observed persisted result for `20260404`:

- `total_rows = 3`
- `inserted_transactions = 3`
- `duplicate_transactions = 0`
- overlap status = `date_range_overlap`

The three inserted `20260404` rows all have matching candidate rows already present from `20260403`.

## Root Cause Summary

Duplicate detection during historical import is driven by an exact fingerprint lookup in `transaction_fingerprints`.

What the database shows:

- `transaction_fingerprints` currently contains `207` rows, all `fingerprint_version = 'v1'`
- `transaction_fingerprints` contains `0` rows for `fingerprint_version = 'v2'`
- the current stable fingerprint recomputation for each old/new pair is identical
- the persisted old `v1` fingerprint and the persisted new `v1` fingerprint are different

Practical consequence:

- the `20260404` importer looked for an exact fingerprint match
- the older `20260403` rows only had stale `v1` hashes available
- no `v2` alias rows existed to bridge old rows to the current stable identity
- each `20260404` row was treated as a new insert instead of a duplicate

## Pair 1

### 20260404 inserted row

- batch: `20260404`
- source row: `11`
- historical transaction id: `3265`
- transaction number: `9934592LK9379782`
- booking date: `2026-04-02`
- value date: `2026-04-02`
- trade date: `2026-04-02`
- signed amount: `-372.15`
- running balance: `18797.74`
- row type: `standing_order`
- raw description: `Banca Migros SA;Seidengasse 12; 8001 Zurigo; CH | OPUS; Standing order | Reference no. QRR: 81 53290 00045 17845 10617 89802; Account no. IBAN: CH16 3013 2000 0668 2114 2; Costs: Standing order domestic; Transaction no. 9934592LK9379782`

### Matching candidate already present from 20260403

- batch: `20260403`
- source row: `11`
- historical transaction id: `1`
- transaction number: `9934592LK9379782`
- booking date: `2026-04-02`
- value date: `2026-04-02`
- trade date: `2026-04-02`
- signed amount: `-372.15`
- running balance: `18797.74`
- row type: `standing_order`

### Old fingerprint vs new fingerprint

- old persisted fingerprint (`20260403`): `0c5dd40f92ad197a7a0f76e08fbfc8fae0097fe932962b8a3d85027e2244c7e2`
- new persisted fingerprint (`20260404`): `80f170508ffdcb103ead9c16ef3c51617b4ef474c1e45109deae91fe25038f3a`
- current stable recomputed fingerprint for both rows: `9f1c65d7e4f2611cb4502441cb54c318971f636a85cde3d21cd5b44a62ad6517`

### Fields that differ

Base transaction identity fields do not differ.

Differing persisted fields:

- `historical_transaction_id`: `1` vs `3265`
- `first_seen_batch_id`: `1` vs `33`
- `fingerprint`: `0c5dd40f...` vs `80f17050...`
- `categorization_transaction_key`: `e161661d5625f4ea7f066b32` vs `c7d30339efaf2be986cc7369`
- `category_confidence`: `1.00` vs `0.96`
- `category_source`: `manual_override` vs `local_rule`

### Why duplicate was not detected

- the old row was only registered under the stale `v1` fingerprint `0c5dd40f...`
- the new row was looked up using the new persisted fingerprint `80f17050...`
- exact fingerprint lookup therefore found no match
- the stable recomputed identity for both rows is the same (`9f1c65d7...`), but no `v2` alias row exists in `transaction_fingerprints` to make that match discoverable

## Pair 2

### 20260404 inserted row

- batch: `20260404`
- source row: `12`
- historical transaction id: `3266`
- transaction number: `9930594BN7923001`
- booking date: `2026-04-06`
- value date: `2026-04-02`
- trade date: `2026-04-02`
- signed amount: `-110.00`
- running balance: `19169.89`
- row type: `cash_withdrawal`
- raw description: `EINKAUFSZENTRUM GORENMAT;T | 20692024-0 09/28; ATM Withdrawal | Costs: Cash withdrawal at a non-UBS ATM or Postomat in Switzerland; Transaction no. 9930594BN7923001`

### Matching candidate already present from 20260403

- batch: `20260403`
- source row: `12`
- historical transaction id: `2`
- transaction number: `9999092BN1809827`
- booking date: `NULL`
- value date: `2026-04-02`
- trade date: `2026-04-02`
- signed amount: `-110.00`
- running balance: `19169.89`
- row type: `cash_withdrawal`
- raw description: `EINKAUFSZENTRUM GORENMATTBINNINGEN | 20692024-0 09/28; ATM Withdrawal | Transaction no. 9999092BN1809827`

### Old fingerprint vs new fingerprint

- old persisted fingerprint (`20260403`): `450f80d23a05eeb52e8e51594f249edb9e2cd693584e3aacd116e41d23a99fa8`
- new persisted fingerprint (`20260404`): `cd10d517eaa3a84918b12298049bb7894fef3bff87e2243795d6dd39842450d9`
- current stable recomputed fingerprint for both rows: `19f95596b2444c70c8ef08072049aa6525851b629e0b20a652f5c98aecbbc946`

### Fields that differ

Base transaction fields that differ:

- `transaction_number`: `9999092BN1809827` vs `9930594BN7923001`
- `booking_date`: `NULL` vs `2026-04-06`
- `raw_description`:
  - old: `EINKAUFSZENTRUM GORENMATTBINNINGEN | 20692024-0 09/28; ATM Withdrawal | Transaction no. 9999092BN1809827`
  - new: `EINKAUFSZENTRUM GORENMAT;T | 20692024-0 09/28; ATM Withdrawal | Costs: Cash withdrawal at a non-UBS ATM or Postomat in Switzerland; Transaction no. 9930594BN7923001`
- `counterparty_guess`: `EINKAUFSZENTRUM GORENMATTBINNINGEN` vs `EINKAUFSZENTRUM GORENMAT`

Categorization and persistence fields that differ:

- `historical_transaction_id`: `2` vs `3266`
- `first_seen_batch_id`: `1` vs `33`
- `fingerprint`: `450f80d2...` vs `cd10d517...`
- `categorization_transaction_key`: `84cb78654a1784a8de95f56e` vs `3c2336d65f964a56612a14d9`
- `subcategory`: `Withdrawal` vs ``
- `category_confidence`: `1.00` vs `0.95`
- `category_source`: `manual_override` vs `local_rule`

### Why duplicate was not detected

- the persisted old `v1` fingerprint and persisted new `v1` fingerprint differ, so exact lookup failed
- the current stable recomputation shows both rows now collapse to the same identity (`19f95596...`)
- that stable match works because fingerprinting prefers `canonical_merchant = "Cash Withdrawal"` and `payment_type = "cash"`, so the changed booking date, changed transaction number, and changed raw description do not prevent identity convergence
- however, because no `v2` alias rows exist in `transaction_fingerprints`, the importer had nothing to match against and inserted a new row

## Pair 3

### 20260404 inserted row

- batch: `20260404`
- source row: `13`
- historical transaction id: `3267`
- transaction number: `0734091DJ3881979`
- booking date: `2026-04-01`
- value date: `2026-04-01`
- trade date: `2026-04-01`
- signed amount: `-1181.75`
- running balance: `19279.89`
- row type: `payment`
- raw description: `CONCORDIA Schweizerische Kranken- und Unfallversicherung;Bundesplatz 15; 6002 Luzern; CH | E-BILL; PayNet Order | Reference no. QRR: 10 06047 81056 20001 53527 90003; Reason for payment: QRR; Account no. IBAN: CH49 3000 0001 6000 1574 4; Costs: E-Banking domestic; Transaction no. 0734091DJ3881979`

### Matching candidate already present from 20260403

- batch: `20260403`
- source row: `13`
- historical transaction id: `3`
- transaction number: `0734091DJ3881979`
- booking date: `2026-04-01`
- value date: `2026-04-01`
- trade date: `2026-04-01`
- signed amount: `-1181.75`
- running balance: `19279.89`
- row type: `payment`

### Old fingerprint vs new fingerprint

- old persisted fingerprint (`20260403`): `3df06e5cbe2dbec492c497718ec1c7be1e59da8efc00e8c460339c1a8895955d`
- new persisted fingerprint (`20260404`): `04945ef0aef7b0833150816b6457fe3d15af35730fa1709ca43d1ff99b4215b9`
- current stable recomputed fingerprint for both rows: `7bfc982e983834a6d9cc4ebef085afbe38dc1d2f27d16349aec1d412f3a7d11d`

### Fields that differ

Base transaction identity fields do not differ.

Differing persisted fields:

- `historical_transaction_id`: `3` vs `3267`
- `first_seen_batch_id`: `1` vs `33`
- `fingerprint`: `3df06e5c...` vs `04945ef0...`
- `categorization_transaction_key`: `584fc918b0a6d7e67c05e532` vs `a1a35469d62d1d61e095c795`

The following fields are the same across both rows:

- `canonical_merchant = Concordia`
- `payment_type = e_bill`
- `category = Insurance`
- `subcategory = ""`
- `category_confidence = 0.95`
- `category_source = local_rule`

### Why duplicate was not detected

- this is the clearest stale-fingerprint case: the old and new rows are effectively the same transaction, but the persisted `v1` fingerprints differ
- exact fingerprint lookup therefore missed
- the current stable recomputation for both rows is identical (`7bfc982e...`)
- again, the miss exists because that stable identity was not present in `transaction_fingerprints` as a `v2` alias row

## Bottom Line

The real overlap is:

- `20260404` row `11` matches existing `20260403` row `11`
- `20260404` row `12` matches existing `20260403` row `12`
- `20260404` row `13` matches existing `20260403` row `13`

Duplicates were not detected because the historical dedupe lookup only had stale `v1` fingerprints available, while the stable fingerprint shape that would unify the old and new rows was not materialized in `transaction_fingerprints` as `v2` alias rows.
