# Working on DataGuard

Read this file, IMPLEMENTATION_PLAN.md and PROJECT_STATUS.md before each development session. Inspect existing work and preserve user changes.

## Authorization

The initial request authorizes Stage 1. The owner advances one completed stage with the exact message `Start next stage development` or `Start next stage devlopement`. Silence, questions, fixes, reviews, and requests to continue an incomplete stage grant no advancement. Runtime verification is the owner's responsibility and is optional for advancing a source-complete stage.

1. Foundation and architecture
2. Databricks and core data engineering
3. FastAPI backend and orchestration
4. React frontend and end-to-end MVP
5. Advanced observability
6. Quality, security and final documentation

Before implementing, record the authorized scope, deliverables and acceptance criteria in the plan. Write only the current stage, including relevant test sources. Interfaces for later stages are permitted in Stage 1. At each gate review sources statically, update SETUP.md and PROJECT_STATUS.md, record changed files, assumptions, outstanding work and unexecuted tests, then stop. If incomplete, report the remaining current-stage work. For completed stages 1–5 end the report with “Stage N source implementation complete. Runtime verification pending. Waiting for your instruction: Start next stage development.” Stage 6 requires the final inventory, feature status, decisions, limitations, test list, setup requirements, exact first step and links to setup and status.

## Execution restrictions

- Write source, manifests, migration definitions, notebook source, tests, samples and documentation only. Inspect files non-destructively.
- Never install packages or software, run package bootstrap/install commands (including npm install/ci, npx, pip install or uv sync), create a virtual environment, change PATH or system environment variables, or modify the OS.
- Never run builds needing installation, run tests, start servers, run generators, initialize a live database, or execute migrations.
- Never create accounts, deploy, configure a workspace, provision remote catalogs, schemas, volumes, compute, warehouses or jobs, run notebooks, or call Databricks APIs.
- Never download datasets or external assets, generate fake credentials, commit or push. Supply manual Windows PowerShell instructions for the owner.
- Keep secrets in ignored local configuration. Keep backend and frontend dependency declarations and both configuration examples up to date.

## Architecture and code

React/Vite calls versioned FastAPI endpoints. SQLite holds identity, ownership, configuration and execution references. Unity Catalog Volumes hold input files. Spark/Lakeflow produces Bronze, Silver, quarantine and Gold Delta tables. The backend alone uses the SDK and SQL connector. Return explicit disconnected states. Keep analytical rows out of SQLite and credentials out of the browser.
Use typed Python and TypeScript, readable names, modular code and stable contracts. Parameterize values, allowlist identifiers and rule operators, enforce ownership before remote access, bound uploads and reads, and preserve raw data and audit history. Avoid sample metrics, unrestricted SQL, dynamic code evaluation, and inert controls. Record verification honestly.
