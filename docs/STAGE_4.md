# Stage 4 browser verification

This checklist uses the real local FastAPI service and your configured Databricks workspace. The expected counts come from the supplied customer CSV and rules. Record your observed run IDs and counts during verification.

## Start the application manually

1. Follow [SETUP.md](../SETUP.md) for Python, Node, both environment files and the SQLite migrations. Complete [Stage 3 setup](STAGE_3.md) through the job and warehouse configuration. The frontend needs only the public versioned FastAPI URL in frontend/.env.
2. In a PowerShell terminal run:

   ```powershell
   Set-Location 'D:\my_projects\Dataguard\backend'
   .\.venv\Scripts\python.exe -m alembic current
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

   Expect revision 0003_observations at head and the local Uvicorn address.
3. In a second terminal run:

   ```powershell
   Set-Location 'D:\my_projects\Dataguard\frontend'
   npm.cmd install
   npm.cmd run typecheck
   npm.cmd run dev
   ```

   Expect a successful TypeScript exit and Vite at http://127.0.0.1:5173. Open that address. Expand **Connection status** to see the unauthenticated API health response.

## Trace the customer dataset

| Step | Action | Expected observation |
| --- | --- | --- |
| 1 | Create a local account or sign in. Select **Check connection**. | The backend checks workspace identity, Volume access and warehouse SQL. Processing controls become available on success. |
| 2 | Open **Data sources → Register dataset**. Enter a unique name, select datasets/samples/customers.csv, keep the header enabled and choose comma. Submit once. | The browser uploads the file and opens the accepted run. The detail view polls every five seconds while visible and active. Note its local and remote IDs. |
| 3 | Wait for success. Open **Dataset reports** from the run. Inspect **schema**, **preview** for Bronze and Silver, **profile** and **quality**. | The link pins the report to that version and run. With no rules, expect five valid rows. The Bronze preview shows the uploaded fields. |
| 4 | Open **Validation rules**, select this dataset and add the four rules below. | The table lists all four enabled rules. Changes affect the next run. |
| 5 | In **Pipelines** choose the same dataset and **Run pipeline** for version 1. Wait for success and open its reports. | Five evaluated, two valid, three invalid, 40% primary quality and two warning violations. Duplicate passing rows each retain a warning. Violations list rule-specific counts. |
| 6 | Open **Overview**, then **Data profiling**. | The published score appears in quality history. For an isolated account with one source, the overview score is 40%. With multiple sources it is weighted by row count. Inspect a column for null counts and top values. |
| 7 | Open **Quarantine** and select the same dataset. Inspect the record whose original id is 4. In **Correct values**, provide the complete JSON record below and submit. | A new run opens. After successful revalidation, expect three valid rows, two invalid rows and a 60% score. Open the earlier run from pipeline history to verify the original 40% publication. |
| 8 | Open **Exports**, select the same dataset, choose cleaned dataset, enter the corrected run ID, and download CSV. Repeat for quarantine in JSON. | The cleaned export contains three Silver records. The quarantine export contains two rejected records and failure details. |
| 9 | In **Data sources**, open the dataset, upload customers_v2.csv as a new version and inspect version history. | A separate ingestion run and batch ID appear. Data for the earlier version remains selectable. |

Configure these rules with the UI's **Add rule** form:

| Name | Type | Target | Parameters | Severity |
| --- | --- | --- | --- | --- |
| Email required | not null | email | None | error |
| Email format | email | email | None | error |
| Adult age | range | age | min 18, max 100 | error |
| Repeated ID | unique | id | None | warning |

Complete corrected record for step 7:

```json
{"id":"4","email":"four@example.org","age":"34"}
```

## Check interaction and recovery

- In **Settings**, save a table page size of 1. Use Next and Previous on a report. Change the dataset or filter and verify paging restarts at the first result. Analytical pages retain the selected publication while paging.
- Switch themes, collapse the desktop sidebar and use the mobile menu. Navigate forms, section summaries and data tables with the keyboard.
- After an uncertain upload or run submission, retry from the same unchanged form. The action retains its request key while mounted. Editing the form, navigating away or reloading starts a new operation. After navigation, inspect existing runs before submitting again.
- Sign out and confirm the account form replaces workspace data. A backend 401 clears the tab's session and query cache. The local bearer token is kept in sessionStorage for that tab. Workspace credentials stay in the backend.
- With the workspace disconnected, verify that upload, revalidation and execution controls are disabled. Local metadata remains available. After repairing the backend configuration use **Check connection**.
- For a failed run, inspect its task attempts, failure message and **Lakeflow logs** link. Retry after resolving the cause. Cancellation asks for confirmation and polls until Lakeflow reports a terminal outcome.
- In quarantine, **Exclude record** and **Resolve duplicate by exclusion** require confirmation. Use a disposable sample version when checking exclusion. To review events for a specific source run use the API history endpoint described in [API_REFERENCE.md](API_REFERENCE.md).

## Browser test sources

The public-screen tests intercept health responses. Two authenticated tests use a disposable existing local account and intercept the data calls they exercise. They cover paging, expiry, disconnected controls and replaying an unchanged upload after a simulated remote failure. They run when DG_UI_TEST_EMAIL and DG_UI_TEST_PASSWORD are present in the test process. No test needs a live warehouse. Keep both local servers running for the authenticated tests. To run manually in a frontend PowerShell terminal:

```powershell
.\node_modules\.bin\playwright.cmd install chromium
npm.cmd run test:browser
```

Expected result without test credentials is two passing public tests and two skipped authenticated tests. Supplying the two process-local account settings enables all four. The browser suite and live walkthrough are unexecuted.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Sign-in succeeds but a remote action is disabled | Verify the workspace connection in Settings. A fresh page load requires a new check. |
| A report returns 409 | Open the relevant run and wait for success. Confirm the selected version has a published result. |
| A rules or remediation form returns 422 | Match column names, parameter types and complete corrected record fields to the source schema. |
| A saved run is still queued in a list | Open its details to reconcile and poll. Warehouse or workspace failures expose a Retry control. |
| Browser cannot reach FastAPI | Check VITE_API_BASE_URL and exact allowed frontend origin, then restart the process whose environment changed. |
