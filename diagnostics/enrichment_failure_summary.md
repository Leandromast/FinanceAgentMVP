# Enrichment Failure Summary

## Headline Counts
- Provider configured: True
- Provider class: SafeDuckDuckGoMerchantLookupProvider
- Cache row count: 0
- Failed row count: 34
- Not attempted row count: 0

## Top Failed Canonical Merchants
- PAUL 68300 ST LOUIS: 6
- Wise Payments Limited CH: 4
- IWB Industrielle Werke Basel: 3
- PAUL SAINT LOUIS 68300: 3
- Finanzverwaltung Rheinstrasse 33b 4410: 2
- 45596 ROMA 00148 ROMA: 1
- Fortuna Rechtsschutz Versicherungs Gesellschaft: 1
- GUSTAVO BE BRUSELLS E: 1
- Kevin M Hlheim Haggmattstrasse: 1
- Kloster Metzgerei Haas A: 1

## Top Failed Raw Descriptions
- 45596 ROMA;00148 ROMA | 20692024-0 09/28; Debit card payment | Card transaction amount: -37.40 EUR; Exchange rate: 0.950994; Costs: UBS Debit Card payment - abroad -1.00 CHF; Transaction no. 9930759BN5270561: 1
- Finanzverwaltung;Rheinstrasse 33b; 4410 Liestal; CH | e-banking payment order | Reference no. QRR: 83 48074 07101 52954 15069 30068; Account no. IBAN: CH16 3076 9020 1400 1575 5; Costs: E-Banking domestic; Transaction no. 0334028TO9060501: 1
- Finanzverwaltung;Rheinstrasse 33b; 4410 Liestal; CH | e-banking payment order | Reference no. QRR: 83 48074 07101 52954 25069 30078; Account no. IBAN: CH16 3076 9020 1400 1575 5; Costs: E-Banking domestic; Transaction no. 0434028TO9060511: 1
- Fortuna Rechtsschutz-;Versicherungs-Gesellschaft AG; 8134 Adliswil | e-banking payment order | Reference no. QRR: 00 00803 01653 80046 14388 59007; Account no. IBAN: CH96 3000 0001 8000 3801 6; Costs: E-Banking domestic; Transaction no. 5434265TO9056695: 1
- GUSTAVO;BE BRUSELLS | e-banking payment order | Account no. IBAN: BE98 9673 2158 7193; BIC/BC: TRWIBEB1; Amount paid: -665.00 EUR; Exchange rate: 0.955821; Costs: E-Banking SEPA; Transaction no. ZD81237TO2808661: 1
- IWB Industrielle Werke Basel;Margarethenstrasse 40; 4002 Basel; CH | e-banking payment order | Reference no. QRR: 00 00206 13338 00500 01502 63005; Account no. IBAN: CH50 3000 0001 4000 0065 9; Costs: E-Banking domestic; Transaction no. 5734174TO6339611: 1
- IWB Industrielle Werke Basel;Margarethenstrasse 40; 4002 Basel; CH | e-banking payment order | Reference no. QRR: 00 00206 13338 05000 01105 13001; Account no. IBAN: CH50 3000 0001 4000 0065 9; Costs: E-Banking domestic; Transaction no. 2234049TO3568438: 1
- IWB Industrielle Werke Basel;Margarethenstrasse 40; 4002 Basel; CH | e-banking payment order | Reference no. QRR: 00 00206 13338 09000 01905 27002; Account no. IBAN: CH50 3000 0001 4000 0065 9; Costs: E-Banking domestic; Transaction no. 5734302TO3812632: 1
- Kevin Mühlheim;Haggmattstrasse 7a; 4123 Allschwil; CH | e-banking payment order | Reference no. SCOR: RF57 0000 0000 0000 0000 0001 6; Account no. IBAN: CH58 0840 1000 0791 9783 3; Costs: E-Banking domestic; Transaction no. 9834022TO3160946: 1
- Kloster-Metzgerei Haas A;0614 Zell LU | 20692024-0 09/28; Debit card payment | Transaction no. 9930844BN9950103: 1

## Sample Failed Rows
```json
[
  {
    "canonical_merchant": "SERAFE AG Summelenweg 91",
    "category": "Transfers",
    "category_source": "heuristic",
    "enrichment_source": "lookup_failed",
    "enrichment_status": "failed",
    "raw_description": "SERAFE AG;Summelenweg 91; 8808 Pf\u00e4ffikon SZ; CH | e-banking payment order | Reference no. QRR: 27 86003 17142 70105 09396 10019; Reason for payment: Abgabeperiode: 01.02.2026 - 31.12.2026 Abgabeperiode: 01.01.2027 - 31.01.2027; Account no. IBAN: CH89 3000 5202 1149 1010 B; Costs: E-Banking domestic; Transaction no. 8034075TO3664387",
    "source_row_number": 22,
    "subcategory": "",
    "transaction_key": "1b902f08be376444878c63d3"
  },
  {
    "canonical_merchant": "PAUL SAINT LOUIS 68300",
    "category": "Other",
    "category_source": "uncategorized",
    "enrichment_source": "lookup_failed",
    "enrichment_status": "failed",
    "raw_description": "PAUL SAINT LOUIS;68300 ST LOUIS | 20692024-0 09/28; Debit card payment | Card transaction amount: -28.40 EUR; Exchange rate: 0.921767; Costs: UBS Debit Card payment - abroad -1.00 CHF; Transaction no. 9930576BN1876072",
    "source_row_number": 24,
    "subcategory": "Uncategorized",
    "transaction_key": "1fa6a0af62df85fd68f45b77"
  },
  {
    "canonical_merchant": "Wengernalpbahn AG CH Interlaken",
    "category": "Transfers",
    "category_source": "heuristic",
    "enrichment_source": "lookup_failed",
    "enrichment_status": "failed",
    "raw_description": "Wengernalpbahn AG;CH Interlaken 3800 | e-banking payment order | Reason for payment: Grindelwald Grund Registrier-Nr. 24685; Account no. IBAN: CH39 0900 0000 3000 3266 6; Costs: E-Banking domestic; Transaction no. 7734068TO9516352",
    "source_row_number": 26,
    "subcategory": "",
    "transaction_key": "de083404124b0cc2e15b09a1"
  },
  {
    "canonical_merchant": "PAUL SAINT LOUIS 68300",
    "category": "Other",
    "category_source": "uncategorized",
    "enrichment_source": "lookup_failed",
    "enrichment_status": "failed",
    "raw_description": "PAUL SAINT LOUIS;68300 ST LOUIS | 20692024-0 09/28; Debit card payment | Card transaction amount: -12.50 EUR; Exchange rate: 0.918062; Costs: UBS Debit Card payment - abroad -1.00 CHF; Transaction no. 9930571BN4827342",
    "source_row_number": 27,
    "subcategory": "Uncategorized",
    "transaction_key": "1c4396d23e4161bb733dd4fa"
  },
  {
    "canonical_merchant": "PAUL 68300 ST LOUIS",
    "category": "Other",
    "category_source": "uncategorized",
    "enrichment_source": "lookup_failed",
    "enrichment_status": "failed",
    "raw_description": "PAUL;68300 ST LOUIS | 20692024-0 09/28; Debit card payment | Card transaction amount: -11.60 EUR; Exchange rate: 0.919228; Costs: UBS Debit Card payment - abroad -1.00 CHF; Transaction no. 9930569BN2184198",
    "source_row_number": 28,
    "subcategory": "Uncategorized",
    "transaction_key": "ff04cd131306942db6dfa5b1"
  },
  {
    "canonical_merchant": "Universit Tsspital Basel Hebelstrasse",
    "category": "Transfers",
    "category_source": "heuristic",
    "enrichment_source": "lookup_failed",
    "enrichment_status": "failed",
    "raw_description": "Universit\u00e4tsspital Basel;Hebelstrasse 36; 4031 Basel; CH | e-banking payment order | Reference no. QRR: 89 95747 60396 72161 01450 61757; Account no. IBAN: CH51 3000 0002 4000 0080 1; Costs: E-Banking domestic; Transaction no. 7534063TO6425343",
    "source_row_number": 33,
    "subcategory": "",
    "transaction_key": "80c545f82faf5b8fc1d2d207"
  },
  {
    "canonical_merchant": "SC Swisscaution SA Chemin",
    "category": "Transfers",
    "category_source": "heuristic",
    "enrichment_source": "lookup_failed",
    "enrichment_status": "failed",
    "raw_description": "SC, SwissCaution SA;Chemin de la Redoute 54; 1260 Nyon; CH | e-banking payment order | Reference no. QRR: 00 00001 00061 85580 06731 97426; Account no. IBAN: CH04 3000 5243 FS15 8408 1; Costs: E-Banking domestic; Transaction no. 5134056TO7700163",
    "source_row_number": 44,
    "subcategory": "",
    "transaction_key": "3dcf044c07a1d7fc998c2e43"
  },
  {
    "canonical_merchant": "PAUL 68300 ST LOUIS",
    "category": "Other",
    "category_source": "uncategorized",
    "enrichment_source": "lookup_failed",
    "enrichment_status": "failed",
    "raw_description": "PAUL;68300 ST LOUIS | 20692024-0 09/28; Debit card payment | Card transaction amount: -17.00 EUR; Exchange rate: 0.929473; Costs: UBS Debit Card payment - abroad -1.00 CHF; Transaction no. 9930555BN1714728",
    "source_row_number": 46,
    "subcategory": "Uncategorized",
    "transaction_key": "33c3d320e31307a4424f3771"
  }
]
```
