# Commands And Validation

## Install

```powershell
pip install -r requirements.txt
```

## Launch

Recommended daily-use UI:

```powershell
python launch_operational_review.py
```

Legacy UI plus CLI/export surface:

```powershell
python main.py
```

Audit/review UI:

```powershell
python launch_audit_review.py
```

## Safe Smoke Commands

List discovered bank batches:

```powershell
python main.py --list-batches
```

List discovered card statements:

```powershell
python main.py --list-card-statements
```

Low-risk compile validation:

```powershell
python -m py_compile main.py launch_operational_review.py launch_audit_review.py
```

## Common CLI Exports

Validation workbook:

```powershell
python main.py --export-validation-workbook
```

Monthly financial view:

```powershell
python main.py --export-monthly-financial-view
```

Semantic suspects:

```powershell
python main.py --export-semantic-suspects-csv
```

Semantic review template:

```powershell
python main.py --export-semantic-review-candidates-template
```

Card ingestion:

```powershell
python main.py --ingest-cards --cards-root cards
```

Card categorization:

```powershell
python main.py --categorize-cards --cards-root cards
```

## Focused Test Policy

`pytest.ini` already defaults to:

```ini
[pytest]
addopts = -p no:cacheprovider
```

For operational UI/data changes, follow the repository rule in `AGENTS.md`:

1. run `python -m py_compile` on changed Python files and changed tests
2. inspect changed tests and identify only the exact node ids added or modified
3. run only those exact node ids with:

```powershell
python -m pytest <exact node ids> -q -p no:cacheprovider
```

Do not run broad pytest selections containing:

- `tests/test_operations_app.py`
- `tests/test_operations_data.py`

## Commands Not Yet Established As Repository Standards

- no confirmed lint command
- no confirmed type-check command
- no confirmed formatter command

If you add any of those later, document the exact command and scope explicitly before making them part of review expectations.
