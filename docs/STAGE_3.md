# Stage 3 manual backend walkthrough

## Local metadata

Use the local Python environment and PowerShell instructions in [SETUP.md](../SETUP.md). Stop the backend and back up an existing dataguard.db before upgrading. From backend/ run:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
```

Expect `0003_observations (head)` and an empty schema diff. Revision 0002 adds expiring local sessions and request reservations. Revision 0003 adds observation receipts. It retains earlier metadata and leaves the original migration intact.

## Configure the workspace and job

1. Complete the [Stage 2 setup](STAGE_2.md). Upload the current src directory including remediation.py and the updated bronze.py and outputs.py. Keep notebooks/, src/ and sql/ together. Run setup notebook 00 manually for the configured schemas and Volume.
2. In Jobs & Pipelines create a serverless Lakeflow job from [dataguard.json](../databricks/jobs/dataguard.json). In the job editor use the JSON settings where available, or add the eight notebook tasks in the template's order. Replace every notebook path with its exact workspace path. Preserve task names, dependencies, retry settings and job parameters. Use one concurrent run and enable queuing. Leave the native schedule unset. Each application launch allocates fresh run IDs and immutable manifest paths. For a manually managed CLI workflow with an authenticated CLI profile and reviewed paths, the equivalent command from the project root is `databricks jobs create --json @databricks/jobs/dataguard.json` (quote the @file argument in PowerShell).
3. Copy the numeric job ID to backend/.env as DATABRICKS_JOB_ID. In SQL Warehouses select the available warehouse and copy its HTTP path and matching workspace host. Set DATABRICKS_HTTP_PATH and DATABRICKS_HOST (HTTPS workspace origin). Record DATABRICKS_WAREHOUSE_ID for operator reference. Set DATABRICKS_CATALOG, the four DATABRICKS_*_SCHEMA fields and DATABRICKS_VOLUME to the exact setup identifiers.
4. Configure one authentication method from backend/.env.example. The workspace identity needs workspace file access, permission to run the job, use the warehouse, use the catalog/schemas, read/write the Volume, and read/write the relevant tables as appropriate to the job run identity. To use a CLI profile, authenticate manually with `databricks auth login --host <workspace-url> --profile dataguard` and set DATABRICKS_CONFIG_PROFILE=dataguard. Token and service principal options depend on workspace support. Backend ownership is separate from the shared workspace identity. [Workspace SDK](https://docs.databricks.com/aws/en/dev-tools/sdk-python) · [SQL connector](https://docs.databricks.com/aws/en/dev-tools/python-sql-connector)
5. For optional interval scheduling set SCHEDULE_ENABLED=true and run **one backend process**. The worker checks configured intervals once per minute, processes the latest version, skips busy versions and uses a durable key per pipeline and UTC time bucket. Downtime and quota limits may skip intervals. Set interval_minutes to null to remove a schedule.
6. Start the backend from backend/ with `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`. Open /docs on that origin for the request schemas.

## Register, upload and poll

In a second PowerShell terminal start at the project root. Choose a local email and a password of at least ten characters. Registration returns a public user, login returns an eight-hour bearer token, and the connection check verifies workspace identity, Volume visibility and a warehouse query.

```powershell
$api = 'http://127.0.0.1:8000/api/v1'
$cred = Get-Credential -Message 'Choose DataGuard email and password'
$body = @{email=$cred.UserName; password=$cred.GetNetworkCredential().Password} | ConvertTo-Json
Invoke-RestMethod "$api/auth/register" -Method Post -ContentType application/json -Body $body
$session = Invoke-RestMethod "$api/auth/login" -Method Post -ContentType application/json -Body $body
$headers = @{Authorization="Bearer $($session.access_token)"}
Invoke-RestMethod "$api/settings/connection-check" -Method Post -Headers $headers
$key = [guid]::NewGuid().ToString()
$upload = curl.exe -sS -X POST "$api/datasets" -H "Authorization: $($headers.Authorization)" -H "Idempotency-Key: $key" -F "name=Customers" -F "file=@datasets/samples/customers.csv" | ConvertFrom-Json
$upload
```

Expect HTTP 202 with dataset_id, batch_id, version_id and run_id. Save the upload key to replay the same request if its response is lost. A different body with that key returns 409. Retrying a partially staged upload requires its original bytes. A job submission timeout can be reconciled through the run-details endpoint once the manifest is ready.

```powershell
function Wait-DataGuardRun($id) {
    do {
        $r = Invoke-RestMethod "$api/runs/$id" -Headers $headers
        $r | Select-Object id,status,remote_run_id
        if ($r.status -in @('succeeded','failed','skipped','canceled')) { break }
        Start-Sleep -Seconds 5
    } while ($true)
    if ($r.status -ne 'succeeded') { throw "Inspect Lakeflow run $($r.remote_run_id) and its failed task" }
}
Wait-DataGuardRun $upload.run_id
$id = $upload.dataset_id
Invoke-RestMethod "$api/datasets/$id/quality" -Headers $headers
```

With no enabled rules and the supplied customers file, expect five passing rows. Register the four rules from the Stage 2 example against the actual dataset UUID, then submit the same version again.

```powershell
$sample = Get-Content -Raw datasets/samples/customers_manifest.json | ConvertFrom-Json
foreach ($rule in $sample.rules) {
    $definition = @{dataset_id=$id; name=$rule.name; target_columns=$rule.target_columns; rule_type=$rule.rule_type; parameters=$rule.parameters; severity=$rule.severity}
    Invoke-RestMethod "$api/rules" -Method Post -Headers $headers -ContentType application/json -Body ($definition | ConvertTo-Json -Depth 8)
}
$pipeline = (Invoke-RestMethod "$api/pipelines?dataset_id=$id" -Headers $headers).items[0]
$write = $headers.Clone()
$write['Idempotency-Key'] = [guid]::NewGuid().ToString()
$run = Invoke-RestMethod "$api/pipelines/$($pipeline.id)/run" -Method Post -Headers $write -ContentType application/json -Body (@{version_id=$upload.version_id} | ConvertTo-Json)
Wait-DataGuardRun $run.run_id
Invoke-RestMethod "$api/datasets/$id/quality?run_id=$($run.run_id)" -Headers $headers
$bad = (Invoke-RestMethod "$api/quarantine?dataset_id=$id&run_id=$($run.run_id)" -Headers $headers).items
$bad | Select-Object record_id,original_json,highest_severity
```

Expect two valid rows, three rejected rows, two warning violations and a 40% primary score. Submit a complete corrected record for the customer whose age was unknown:

```powershell
$row = $bad | Where-Object { ($_.original_json | ConvertFrom-Json).id -eq '4' } | Select-Object -First 1
$write['Idempotency-Key'] = [guid]::NewGuid().ToString()
$fix = @{source_run_id=$run.run_id; record_id=$row.record_id; action='correct'; corrected_values=@{id='4';email='four@example.org';age='34'}}
$fixed = Invoke-RestMethod "$api/remediation" -Method Post -Headers $write -ContentType application/json -Body ($fix | ConvertTo-Json -Depth 8)
Wait-DataGuardRun $fixed.run_id
Invoke-RestMethod "$api/datasets/$id/quality?run_id=$($fixed.run_id)" -Headers $headers
Invoke-WebRequest "$api/exports?dataset_id=$id&report=silver&format=csv&run_id=$($fixed.run_id)" -Headers $headers -OutFile cleaned-customers.csv
```

Expect three valid rows and a 60% score. The previous run retains its 40% score. Inspect the event through GET /remediation?source_run_id=… and the outcome in quarantine.remediation_history by revalidation_run_id. The original Bronze record remains available. Exclude and resolve_duplicate remove the selected row from the new evaluated population and retain the audit event. A correction containing incompatible typed values can fail revalidation. Queries expose only successful runs.

## Isolated manual checks

From backend/ run `.\.venv\Scripts\python.exe -m pytest -q tests`. The HTTP tests use disposable SQLite and mock the workspace. The adapter tests check the submission arguments, status mapping, error redaction and bound SQL parameters. The tests and live walkthrough are pending execution.

| Symptom | Recovery |
| --- | --- |
| 401 after a previous login | Log in again and replace the bearer header. |
| 503 during register/login | Check the local DB path and migrate it to head. |
| 503 during upload or run polling | Check credentials, job permissions, notebook paths, Volume access and compute quota. Replay with the original request key. |
| 409 on revalidation | Poll the existing active run to a terminal state and select the latest successful run for remediation. |
| A job fails in an early task | Inspect the named task in Lakeflow. Fix the configuration and use POST /runs/{id}/retry with a fresh request key. Retrying uses the saved rule snapshot. |
| SQL preview fails after a successful job | Check warehouse startup, SQL access, catalog/schema settings and matching published run parameters. |
| Archived dataset deletion returns 409 | Retained versions protect processing history. Use confirmed archive/unarchive. |
