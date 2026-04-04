# Provider Connectivity Report

## Provider Configuration
- Provider: SafeDuckDuckGoMerchantLookupProvider
- API URL: https://api.duckduckgo.com/
- Endpoint kind: remote
- Host: api.duckduckgo.com
- Port: 443
- Depends on local helper service: False
- Proxy mode: direct
- Loopback proxy detected: True
- Environment proxy detected: True

## Probe
- Raw description: PAUL SAINT LOUIS;68300 ST LOUIS | Debit card payment
- Legacy query: PAUL SAINT LOUIS; ST LOUIS
- New query: PAUL SAINT LOUIS Saint Louis France
- Network attempted: True
- Response status: 200
- Exception type: N/A
- Exception message: N/A
- Failure category: classification_miss
- Provider reason: Provider returned content, but classification did not match a supported category.

## Proxy Targets
```json
[
  {
    "env_var": "HTTP_PROXY",
    "host": "127.0.0.1",
    "is_loopback": true,
    "port": 9,
    "url": "http://127.0.0.1:9"
  },
  {
    "env_var": "HTTPS_PROXY",
    "host": "127.0.0.1",
    "is_loopback": true,
    "port": 9,
    "url": "http://127.0.0.1:9"
  },
  {
    "env_var": "ALL_PROXY",
    "host": "127.0.0.1",
    "is_loopback": true,
    "port": 9,
    "url": "http://127.0.0.1:9"
  }
]
```