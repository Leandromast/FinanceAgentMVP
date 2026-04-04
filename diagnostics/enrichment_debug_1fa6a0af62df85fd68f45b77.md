# Enrichment Debug Report: 1fa6a0af62df85fd68f45b77

## Transaction
- Source row number: 24
- Transaction number: 9930576BN1876072
- Raw description: PAUL SAINT LOUIS;68300 ST LOUIS | 20692024-0 09/28; Debit card payment | Card transaction amount: -28.40 EUR; Exchange rate: 0.921767; Costs: UBS Debit Card payment - abroad -1.00 CHF; Transaction no. 9930576BN1876072
- Canonical merchant: PAUL SAINT LOUIS 68300
- Payment type: card
- Signed amount: -27.18
- Current category: Other
- Current subcategory: Uncategorized
- Current category source: uncategorized
- Current enrichment status: failed

## Eligibility Check
- Eligible: True
- Reason: Fallback categorization produced uncategorized with confidence 0.00 (Other/Uncategorized)
- Alias used: False
- Recurring candidate: False

## Lookup Input
- Cache key / lookup key: ba47be0a972e1278e4cb2a7c
- Query text sent to provider: PAUL SAINT LOUIS; ST LOUIS
- Canonical merchant value used: PAUL SAINT LOUIS 68300
- Raw description value used: PAUL SAINT LOUIS;68300 ST LOUIS | 20692024-0 09/28; Debit card payment | Card transaction amount: -28.40 EUR; Exchange rate: 0.921767; Costs: UBS Debit Card payment - abroad -1.00 CHF; Transaction no. 9930576BN1876072
- Normalization details:
```json
{
  "merchant_segment": "PAUL SAINT LOUIS;68300 ST LOUIS ",
  "query": "PAUL SAINT LOUIS; ST LOUIS",
  "raw_description": "PAUL SAINT LOUIS;68300 ST LOUIS | 20692024-0 09/28; Debit card payment | Card transaction amount: -28.40 EUR; Exchange rate: 0.921767; Costs: UBS Debit Card payment - abroad -1.00 CHF; Transaction no. 9930576BN1876072",
  "without_long_numbers": "PAUL SAINT LOUIS;  ST LOUIS",
  "without_payment_noise": "PAUL SAINT LOUIS;  ST LOUIS",
  "without_transaction_number": "PAUL SAINT LOUIS;68300 ST LOUIS"
}
```

## Cache Check
- Cache key generated: True
- Cache hit: False
- Cached result exists: False
```json
{}
```

## Provider Execution
- Provider configured: True
- Provider class: SafeDuckDuckGoMerchantLookupProvider
- Provider module: finance_mvp.categorization.web_enrichment
- Network lookup attempted: True
- Response status: N/A
- Exception type: URLError
- Exception message: <urlopen error [WinError 10061] No connection could be made because the target machine actively refused it>

## Provider Output
- Inferred website/domain: N/A
- Inferred business type: N/A
- Suggested category: N/A
- Suggested subcategory: N/A
- Suggestion confidence: N/A
- Valid category mapping: False
```json
{}
```

## Final Decision
- Decision: failed
- Category source after debug: uncategorized
- Reason: Provider request did not return a usable payload.
- Row remained uncategorized: True
- Row remained uncategorized reason: The row stayed on its fallback category because the live enrichment result was empty, invalid, or unmapped.
