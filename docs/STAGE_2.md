# Running the data engineering notebooks

## Prepare workspace files

Use a Databricks Free Edition workspace with serverless notebooks, an accessible catalog and permission to create schemas, managed tables and a managed Volume. The default catalog widget is `workspace`. Choose another existing catalog if needed. The Bronze schema holds input history and the Volume, Silver holds typed passing rows, quarantine holds failures, and Gold holds reports. Keep the four layer schemas distinct.

In Workspace, create a DataGuard folder containing sibling `notebooks`, `src`, `sql` and `tests` folders. Import the numbered Python files as **source notebooks**. Upload the plain Python modules from databricks/src and schemas.json from databricks/sql as **workspace files**, preserving their names. Import tests/verify_customers.py as a notebook under tests. Use serverless compute with PySpark 3.5+ and notebook-directory working directories. No local Spark installation is required for this workflow.

Run notebook 00 once to expose its default widgets and create the default objects if those names suit your workspace. To choose different names before creation, add a first cell defining the catalog, bronze_schema, silver_schema, quarantine_schema, gold_schema and volume text widgets with your chosen defaults before running the setup code. The setup uses CREATE IF NOT EXISTS. Confirm the schemas, uploads Volume and empty Delta tables in Catalog Explorer. Silver tables are created at the first split because their values struct depends on the dataset.

## Prepare the customer batch

From the project root in PowerShell, inspect the IDs and size to use for this manual run.

```powershell
$m = Get-Content -Raw .\datasets\samples\customers_manifest.json | ConvertFrom-Json
$m | Select-Object dataset_id, version_id, batch_id, run_id, source_path
(Get-Item .\datasets\samples\customers.csv).Length
```

In Catalog Explorer open the uploads Volume. Under it create `datasets/<dataset_id>/batches/<batch_id>/` and upload customers.csv there as **source.csv**. Create `datasets/<dataset_id>/runs/<run_id>/` and upload customers_manifest.json there as **manifest.json**. Use the UUIDs printed above. If your catalog, schema, Volume or CSV byte count differs, edit source_path and size_bytes in a local copy of the manifest before upload. Keep each input and manifest immutable once its run starts.

For notebooks 01 through 05 supply the same widgets using notebook parameters or define their text defaults in a first cell. For example, copy this cell into each notebook before its entry point for the shipped sample:

```python
base = "/Volumes/workspace/bronze/uploads/datasets/00000000-0000-4000-8000-000000000001"
path = base + "/runs/00000000-0000-4000-8000-000000000004/manifest.json"
import json
with open(path) as stream:
    m = json.load(stream)
for key in ("dataset_id", "version_id", "batch_id", "run_id"):
    dbutils.widgets.text(key, m[key])
dbutils.widgets.text("manifest_path", path)
```

Use the setup notebook's catalog/schema/volume settings in each processing notebook. Run 01 ingestion, 02 profiling, 03 validation, 04 Silver processing and 05 Gold metrics in that order. Each task records its timing. Use a higher positive attempt widget for a distinct retry attempt. Serialize runs that write the same batch or run. Run verify_customers with the same widgets to check stable Bronze identities after a retry.

## Inspect expected output

For the default configuration inspect these results in the SQL editor. Select the available SQL warehouse and run the statements manually.

```sql
SELECT entry_kind, count(*) FROM workspace.bronze.records
WHERE batch_id='00000000-0000-4000-8000-000000000003' GROUP BY entry_kind;
SELECT total_records, valid_records, invalid_records, quality_score, warning_violations
FROM workspace.gold.dataset_quality WHERE run_id='00000000-0000-4000-8000-000000000004';
SELECT original_json, failures FROM workspace.quarantine.records
WHERE run_id='00000000-0000-4000-8000-000000000004';
SELECT values, notices FROM workspace.silver.validated_00000000000040008000000000000001
WHERE run_id='00000000-0000-4000-8000-000000000004';
```

Expect five records and one batch marker, two passing rows, three rejected rows, a 40% score and two warning violations. Both copies of ID 1 pass with a uniqueness warning. ID 2 fails email and age, ID 3 fails required email, and ID 4 fails numeric parsing. Rerunning the same batch preserves the five record IDs. Revalidation with different rules requires a fresh run UUID and manifest.

Other samples provide independent verification cases. Orders contains a missing customer reference and an invalid calendar date. Products contains a negative price. Inventory contains an unknown SKU and a nonnumeric stock count. Transactions includes a null amount. Customers v2 adds region and shifts ages upward. Drift detection is scheduled for Stage 5. For another sample supply new UUIDs, correct format/size/path and appropriate rules. Referential integrity uses an authorized, published Silver dataset, batch and run UUID plus its target column.

For a larger deterministic CSV, choose 1000, 10000, 100000 or 1000000 rows and a fresh output path:

```powershell
py -3.11 datasets/generate_sample_data.py --rows 10000 --output customers-10000.csv
```

## Rule and score semantics

The exact 18 rule names and parameter keys are in [rules.py](../databricks/src/rules.py). Targets are simple identifiers. Column comparison takes two targets and eq/ne/lt/le/gt/ge; duplicate_record takes none. Numeric bounds and length bounds are inclusive. Expected types allow int, bigint, double, string, timestamp, date and boolean. Date formats support yyyy-MM-dd, dd/MM/yyyy and MM/dd/yyyy. Regex uses Spark regex matching; patterns must also parse in Python. Required-column absence flags every present row. Nulls skip all value checks except not_null and not_empty. A null comparison operand skips the comparison. Not_empty also rejects trimmed blanks. Duplicate-record detection flags every member of a repeated parsed row group. Severity determines routing; parser failures are critical. Silver trims strings and casts targets of blocking expected_type rules. Use a consistent target type per column.

All percentages are on a 0–100 scale. Quality and validity count rows without critical/error failures divided by all rows. Completeness counts non-null cells divided by total cells. Uniqueness counts distinct original JSON representations divided by rows. Consistency counts rows passing all comparison/reference rules divided by rows, or null without such rules. Freshness remains null until Stage 5 supplies an interval and measurement. Zero denominators return null. Rule results count all inspected rows and each failed rule independently.

Profiles describe Bronze input. CSV retains lexical strings, while JSON and Parquet supply inferred or declared numeric types for means, sample standard deviations and up to ten equal-width distribution bins. Unique count counts non-null values occurring once; approximate distinct uses Spark's default relative standard deviation. Top frequencies are limited to ten. Nested values use JSON representations for frequency and extrema comparisons. Empty strings and nulls are separate where the source format preserves them.

## Manual tests and limitations

The pure configuration/scoring cases and Spark execution cases in databricks/tests require pytest and PySpark 3.5+ in a separately prepared Spark test environment. Run `python -m pytest databricks/tests/test_engine.py databricks/tests/test_rule_execution.py` there. The notebook verification uses a real workspace and writes only the selected sample batch on retry. Use a dedicated learning catalog or schemas.

Check the workspace directory layout and notebook working directory if imports fail. A Delta schema mismatch stops the write for review. Check the authorized reference run and column if a reference read fails. Use a header-only CSV or schema-bearing Parquet for zero-row batches. The CSV reader handles quoted multiline fields, records uneven widths and malformed quotes, and retains original text for quarantine. It reads one upload of up to 50 MiB per worker and emits batches of 2,048 rows through the runtime's pandas/Arrow support. Empty CSV fields become null. JSON reserves _dg_corrupt for parser evidence. Unreadable binary files or undecodable text fail ingestion. Serialize overlapping attempts. Stage 3 must enforce owner checks, immutable manifests, reference authorization and publication after all tasks succeed. [Delta transaction identifiers](https://docs.databricks.com/aws/en/structured-streaming/delta-lake)
