# Manual setup · Stages 1–5

For an existing installation, follow the [Stage 5 upgrade and verification guide](docs/STAGE_5.md) for the migration, Gold tables and updated eight-task job.

The [Stage 4 browser walkthrough](docs/STAGE_4.md) covers frontend startup, the complete upload-to-report workflow, expected sample results, recovery and manual browser tests.

The [Stage 3 backend walkthrough](docs/STAGE_3.md) covers upgrading an existing installation, configuring a Lakeflow job and warehouse, authentication, uploading a dataset, polling, remediation, exports and tests.

For Stage 2, follow the [workspace setup and manual customer-batch verification](docs/STAGE_2.md). The notebooks run independently of the local API. Use the local setup below to inspect the Stage 1 application.

These steps are for the project owner to run in Windows PowerShell. Stage 1 can be verified locally with the Databricks fields blank. Commands and expected results below have been reviewed as source; runtime verification is pending.

## 1. Open the project and check prerequisites

Open the DataGuard folder in VS Code and open its PowerShell terminal. If needed, manually install Python 3.11 (including the Windows launcher), Node.js 22.12 or later on a supported LTS line with npm, and VS Code from their official distributions. Python 3.11 is the reference version for the declared dependencies. Vite is the local TypeScript/React development server. [Vite prerequisites](https://vite.dev/guide/)

```powershell
Set-Location 'D:\my_projects\Dataguard'
py -3.11 --version
node --version
npm.cmd --version
Get-ChildItem -Name
```

Expect Python 3.11.x, a compatible Node version, a numeric npm version, and the backend, frontend, databricks, datasets and docs directories. If installed elsewhere, substitute the actual repository path here and in new terminals.

## 2. Prepare the local backend

```powershell
Set-Location .\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Expect the installation to finish successfully. All subsequent Python commands use the virtual environment executable explicitly. If activation is blocked by PowerShell policy, skip the activation command and use that executable directly.

## 3. Prepare the frontend and configuration

From the backend directory, copy examples only for an initial setup. Keep any existing local settings.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
Set-Location ..\frontend
if (!(Test-Path .env)) { Copy-Item .env.example .env }
npm.cmd install
npm.cmd run typecheck
Set-Location ..\backend
```

Expect npm to resolve package.json and write a local lockfile on first installation. TypeScript should exit successfully. The checked-in ranges have not been installed or resolved in this workspace. Keep Databricks credentials in backend/.env or the named local CLI profile. VITE-prefixed variables are browser-visible. The frontend example points to the versioned local API.

## 4. Inspect and initialize the local metadata database

Alembic applies versioned schema changes. In a fresh installation the upgrade below creates backend/dataguard.db and its metadata tables. Run from backend/. Before upgrading an existing database, close active writers and make a backup.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head --sql
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
```

The first command prints SQL without connecting. The second applies all pending revisions. Expect current to include `0003_observations (head)` and check to report no new upgrade operations. The health endpoint itself does not depend on database initialization.

## 5. Start both local processes

In the backend terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Expect Uvicorn's startup message. In a second PowerShell terminal:

```powershell
Set-Location 'D:\my_projects\Dataguard\frontend'
npm.cmd run dev
```

Expect the Vite address `http://127.0.0.1:5173`. Open it and expand **Connection status** on the sign-in screen. With blank remote settings expect **Local API · Responding** and **Databricks · unconfigured**. Use **Check again** to refresh. End either process with Ctrl+C in its terminal.

## 6. Verify the contract and run the foundation tests manually

Use a third PowerShell terminal for the following checks.

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health' | ConvertTo-Json -Compress
```

With blank remote settings expect `{"status":"ok","databricks":"unconfigured"}`. Open `http://127.0.0.1:8000/docs` to inspect the route. Stop the backend, click **Check again** and expect an error with **Retry**. Restart the backend and retry to recover. A configured host produces **Databricks · unverified**. Sign in and select **Check connection** for the live probe.

```powershell
Set-Location 'D:\my_projects\Dataguard\backend'
.\.venv\Scripts\python.exe -m pytest -q tests/test_health.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_migration.py
```

Expect passing tests. The first uses an in-process HTTP client. The second upgrades and downgrades a temporary SQLite file. Neither check needs a Databricks account. No tests have been executed during source development.

## Remote setup sequence for later stages

Stage 1 needs no cloud setup. The later setup sequence is ordered below to explain how the reserved settings fit together. Resource-specific commands, notebook imports, table definitions, job parameters and acceptance examples belong to the stages that supply those artifacts.

1. With Stage 2 source available, sign in to a Free Edition learning workspace. In Catalog Explorer, identify an accessible catalog (a namespace), schemas for the four layers, and a managed Volume (file storage) in the Bronze schema. Record the names in the backend example's matching fields. Use serverless notebook compute.
2. Import Stage 2 notebooks and reusable modules together. Review the setup source, create the declared Delta tables manually and verify object names in Catalog Explorer. Delta tables retain transaction history for the medallion layers.
3. With Stage 3 source available, select a supported authentication method for the backend. For the planned OAuth CLI-profile route use DATABRICKS_HOST and DATABRICKS_CONFIG_PROFILE naming the owner's authenticated profile. For PAT authentication use DATABRICKS_HOST and DATABRICKS_TOKEN only where the workspace permits PATs. For service-principal OAuth use DATABRICKS_HOST, DATABRICKS_CLIENT_ID and DATABRICKS_CLIENT_SECRET where supported. Configure one method. No credentials are needed to open the local health page. [Databricks unified authentication](https://docs.databricks.com/aws/en/dev-tools/auth/unified-auth)
4. In Jobs & Pipelines create the parameterized job using the Stage 3 template. Record its numeric job ID. In SQL Warehouses use the available serverless warehouse for analytical reads. Find its server hostname and HTTP path under Connection Details and copy the warehouse ID. Ensure the host corresponds to the intended workspace. Do not assume unlimited quota or classic compute. [SQL connector connection details](https://docs.databricks.com/aws/en/dev-tools/python-sql-connector) · [Free Edition limits](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
5. After the Stage 4 UI is available, register and upload a supplied sample, configure rules and run validation. Verify raw rows in Bronze, passing rows in Silver, rejected rows and reasons in quarantine, and counts/score in Gold before comparing the dashboard.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Python launcher cannot find 3.11 | Run `py -0p` to identify installed interpreters and install the reference version manually if needed. |
| Activation or npm PowerShell shim is blocked | Use the explicit virtual-environment python.exe and npm.cmd commands above. |
| Alembic cannot find scripts, or database appears empty | Run from backend/ with its alembic.ini. Confirm DATABASE_URL in backend/.env and the resolved working directory before applying migrations. |
| Vite reports the port is busy | Stop the existing process using the port, or select a different port and add its exact origin to backend CORS_ORIGINS. Restart after changing configuration. |
| Browser says Unavailable | Check /health directly, confirm the API base ends in /api/v1 and the frontend origin is allowed. Restart the relevant process after editing .env. |
| Workspace remains unverified | Stage 1 reports the presence of a host. Live permission, warehouse and job verification belongs to Stage 3. |
| Dependency resolution fails | Check interpreter and Node versions, package registry access and the first resolver error against the manifests. Do not start either service until dependencies resolve. |
