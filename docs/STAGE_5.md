# Stage 5 · Observability walkthrough

Use a disposable sample dataset for the breaking-change check. The expected results below are predictions from the source. Runtime verification is pending.

## Upgrade an existing installation

1. Finish any active runs, stop the local backend and back up the SQLite metadata file. In a PowerShell terminal run:

   ```powershell
   Set-Location 'D:\my_projects\Dataguard\backend'
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m alembic current
   .\.venv\Scripts\python.exe -m alembic check
   ```

   Expect `0003_observations (head)` and no new upgrade operations. The new receipt table records which run has delivered notifications and its ingestion timestamp. Alert settings and acknowledgements use existing metadata tables.
2. Upload the current databricks/src modules and databricks/sql/schemas.json alongside the existing notebooks as described in the [workspace guide](STAGE_2.md). Include comparisons.py, observation.py and the updated runtime.py. Import notebooks 06_schema_drift, 07_data_drift and 08_freshness. Run 00_workspace_setup manually using the same catalog and schema widgets. Inspect the Gold schema for schema_events, data_drift and freshness_checks.
3. Update the **existing job** to match [dataguard.json](../databricks/jobs/dataguard.json), retaining the actual workspace notebook paths and backend job ID. Verify this dependency order in the task graph: ingest → schema_check → profile → evaluate → split → gold → drift → freshness. Leave concurrency at one. The schema gate must finish successfully before Silver processing starts.
4. Use the startup commands in [SETUP.md](../SETUP.md), sign in and select **Check connection**. The connected UI synchronizes notifications every minute while active. **Refresh notifications** performs an immediate sync. Set SCHEDULE_ENABLED=true if monitoring should also run with the browser closed while the single backend process is running. A sync handles bounded groups of ten runs. Additional syncs drain a backlog. Warehouse quota and availability can delay delivery. [Free Edition resource limits](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)

## Verify with the customer samples

| Check | Action and expected result |
| --- | --- |
| Baseline | Register customers.csv and wait for success. Open Schema history. Version 1 has a snapshot and no previous version. The drift page has no comparisons for it. |
| Thresholds | In Data drift expand monitoring settings. Keep the defaults and set expected update interval to 1 minute. Save before uploading the next version. |
| Schema and row counts | Upload customers_v2.csv as a version of the same dataset. After success, select version 2 in Schema history. Expect a nullable region addition. Select its run in Data drift. Expect 5 → 2 rows, a relative change of 0.60 and a drift outcome. Column comparisons with fewer than 30 samples are insufficient. |
| Delivery | Refresh Alerts. With schema-change and data-drift notifications enabled, expect both kinds for the second run. Acknowledge one, refresh twice, and use the acknowledged filter to confirm it appears once. The overview counts open alerts on active datasets. |
| Freshness | Open Freshness and compare the ingestion timestamp and due time. After the due time choose Check now. Expect stale. A revalidation of the same batch retains its original ingestion time. A later successful file version supplies a new one. |
| Lineage | Select the second run in Data lineage. Inspect the file, Bronze, validation, Silver, quarantine and Gold nodes. A successful task supplies observed task state. A configured edge describes the intended flow, including quarantine when its count is zero. |
| Breaking change | Upload the original customers.csv again as a third version. Since version 2 included region, removing it creates a breaking event. Expect schema_check to fail. Select the failed run in Schema history to inspect the saved difference. Version 2 remains available as the latest successful publication. |
| Recovery and export | Supply a new version with the expected columns to resume publication. For an intentional incompatible schema, register a distinct dataset. In Exports select schema changes and enter the failed run ID. Compare that file with the diagnostic page. Export the successful version's drift rows, task metrics or freshness observation using its run ID. |

## Interpretation and limitations

- The API snapshots the highest lower-numbered version with a successful run, choosing its latest successful execution. Comparisons use that pinned batch and run. Threshold edits apply to new submissions. Retries reuse the saved snapshot. For manually constructed manifests, supply the baseline version_id, batch_id and run_id under baseline and the policy under monitoring to reproduce comparisons.
- Schema comparison walks structs, arrays and map types. Removals, type changes, newly required fields and tightened nullability block publication. A unique same-type removed/added pair under the same parent is a rename suggestion. Reordering struct fields alone produces no event. CSV columns retain their lexical string types.
- Row-count change is the absolute count difference divided by the larger of one and the baseline count. Mean and sample-standard-deviation changes divide the absolute difference by the larger of the absolute baseline and 1e-9. The default threshold is 0.25. A near-zero baseline can amplify small changes.
- Null-share increases and categorical-share changes use a default 10 percentage-point threshold. Top-ten categories provide a conservative lower bound for omitted values. Numerical distribution drift uses approximate population stability index (PSI). It projects each histogram onto baseline bin edges with uniform density inside bins and adds 0.5 to each bin before normalizing. PSI sums (current share − baseline share) × ln(current share / baseline share). The default threshold is 0.25. Coarse bins can conceal movement within a bin.
- A threshold must be exceeded. Row count uses both full counts even for small datasets. Column tests default to a minimum of 30 rows on each side, or 30 non-null values for value statistics. Like-typed columns are compared. Unavailable statistics may yield an insufficient outcome or no metric. These are operational thresholds, not significance tests.
- Freshness uses UTC. The due time is successful Bronze ingestion time plus the configured interval. Equality is fresh. A missing interval yields unconfigured and an interval without a successful ingestion yields unknown. Gold stores the run-time check. The live page uses the current clock and interval.
- Acknowledgement persists across repeated syncs. Failure, critical validation, low quality (default below 90%), schema change and drift alerts are keyed per run and kind. A stale alert is keyed by version and interval. Changing alert settings leaves existing inbox history available. Earlier publications can supply baselines and freshness timestamps; old runs have only the observations their original job wrote.
- Lineage is application-generated from dataset, version, pipeline, manifest and task metadata. The workspace's native Unity Catalog lineage service is outside this integration. Analytical exports retain the 5,000-row per-request limit.

## Manual test commands

From the repository root, after preparing the local backend environment, run:

```powershell
Set-Location 'D:\my_projects\Dataguard'
.\backend\.venv\Scripts\python.exe -m pytest -q databricks/tests/test_observability.py
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_observability_api.py tests/test_migration.py
Set-Location ..\frontend
npm.cmd run typecheck
```

The pure comparison tests use bounded synthetic summaries. API tests use temporary SQLite and a mocked warehouse. The manual sample walkthrough checks the actual workspace. If a schema-history page shows a failure without differences, inspect the failed task: ingestion may have failed before a snapshot was written. If synchronization returns 503, check the warehouse and stage-five Gold tables, then retry. Completed delivery receipts suppress duplicate notifications.
