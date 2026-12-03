# DataGuard HTTP API

Local base URL is `http://127.0.0.1:8000/api/v1`. Use `/docs` for interactive request schemas. Dates in SQLite represent UTC. Application IDs are UUIDs. Provider run and job IDs are integers.

## Authentication and configuration

| Method and path | Request and response |
| --- | --- |
| GET /health | Public liveness. Returns status=ok and databricks=unconfigured or unverified based on the workspace host setting. |
| POST /auth/register | JSON email and password (10–256 characters). Returns 201 public user. |
| POST /auth/login | Same credentials. Returns access_token, token_type=bearer and expires_in seconds. |
| GET /auth/me | Returns authenticated user ID, email and creation time. |
| GET /settings | Returns page-size default, remote configuration indicator and scheduler availability. |
| PATCH /settings | JSON page_size (1–200). Returns saved defaults. |
| POST /settings/connection-check | Performs workspace, Volume and warehouse checks. Returns connected or a sanitized error. |

All other endpoints require `Authorization: Bearer <token>`. Sessions store a token digest and expiry in SQLite. Dataset ownership applies before all remote data reads and submissions. The local service assumes a single trusted workstation and a single backend worker. Bind it to loopback.

## Datasets, rules and pipelines

| Method and path | Request and response |
| --- | --- |
| GET /datasets | search, archived (default false), offset and limit. Returns dataset page. |
| POST /datasets | Multipart file, name, optional description and reader_options JSON string. Creates dataset, version, default pipeline and initial run; returns 202 submission references. |
| GET /datasets/{id} | Dataset metadata. |
| PATCH /datasets/{id} | Editable name/description or archive boolean with confirm=true in the JSON body. |
| DELETE /datasets/{id}?confirm=true | 204 for a deletable dataset, 409 for retained metadata. |
| GET, POST /datasets/{id}/versions | Version history page or multipart file and reader_options. POST returns 202. |
| GET, POST /rules | Filter list by dataset_id. Create with dataset_id, name, description, rule_type, target_columns, parameters, severity and enabled. Returns 201 rule. |
| PATCH, DELETE /rules/{id} | Partial rule fields including enabled. Delete requires confirm=true query. |
| GET, POST /pipelines | Filter list by dataset_id. Create with dataset_id and name. Backend assigns the configured job ID. |
| GET, PATCH /pipelines/{id} | Detail includes ordered task keys. Edit name and/or interval_minutes. Null removes schedule. |
| POST /pipelines/{id}/run | JSON version_id. Returns 202 submission references. |
| GET /runs | Filter by dataset_id or status. Returns stored execution references. |
| GET /runs/{id} | Reconcile with Lakeflow and return run, task attempts, timing, sanitized error and duration_seconds. Poll this endpoint while active. |
| POST /runs/{id}/retry | Retry a failed, canceled or skipped execution with its saved manifest snapshot. Returns 202. |
| POST /runs/{id}/cancel | Request cancellation. Returns 202; poll until the provider reports a terminal outcome. |

All upload, run, retry and remediation requests require an **Idempotency-Key** header (1–64 ASCII letters, digits, dash, dot, underscore or colon). Use a fresh key per distinct operation. Replaying the same operation recovers the stored run identity. A conflicting body returns 409. A 202 contains dataset_id, version_id, batch_id, run_id and status. View the remote ID in run detail. Pending file reservations require the original file or correction to resume.

CSV options are header (boolean), delimiter and encoding. JSON accepts multiLine (boolean). Parquet uses empty options. File names are restricted to simple names and the file size is bounded by UPLOAD_LIMIT_BYTES and the 50 MiB processing ceiling. Content parsing and quarantine take place in Spark.

## Published analytical data

| Method and path | Request and response |
| --- | --- |
| GET /dashboard | Owner-scoped active dataset count, counts and weighted quality across latest successful runs, pipeline success rate, recent runs, up to 30 successful run metrics and datasets with rejects. active_alerts counts unacknowledged notifications for active datasets. |
| GET /datasets/{id}/preview | layer=bronze or silver, optional version_id and run_id. Returns ordered records plus source_columns. Silver typed records appear under values. |
| GET /datasets/{id}/schema | Spark schema snapshots, with schema_json as serialized StructType JSON. |
| GET /datasets/{id}/profile | Column profile rows. |
| GET /datasets/{id}/quality | Dataset quality summary as a one-item report page. |
| GET /datasets/{id}/violations | Rule-level counts from Gold. |
| GET /quarantine | Required dataset_id, optional version_id, run_id, highest severity (severity), failed rule_id, offset and limit. |
| GET /remediation | Required source_run_id, optional pagination. Returns immutable local event references and revalidation run IDs. |
| POST /remediation | JSON source_run_id, record_id, action and complete corrected_values for correct. Other actions are exclude and resolve_duplicate. Returns 202 with event_id and run references. |
| GET /exports | Required dataset_id and report (silver, quarantine, profile, quality, violations, runs, schema, schema_events, drift, freshness_checks, task_metrics, alerts, lineage, remediation_history). Optional run_id, format=csv/json, offset and limit. Returns an attachment. |

Report reads default to the latest successful run, optionally within the chosen version. Pin the run ID when paging. Analytical responses include dataset_id, version_id and run_id. All list pages include items, offset, limit and has_more; default page size is 50 and the limit is 200. Exports default to 1,000 rows with a maximum of 5,000 per request. Analytical exports fetch 100 rows per warehouse query. Repeat with offset and the same run ID for larger extracts. Discard an interrupted download and replay it.

Errors include error.code, error.message and error.request_id. Common HTTP statuses are 401 for authentication, 404 for unavailable objects, 409 for conflicts or unpublished output, 413 for upload limits, 422 for invalid input and 503 for unavailable dependencies. Unavailable and unowned dataset IDs return the same response. Provider diagnostics stay in Lakeflow.

## Observability endpoints

| Method and path | Contract |
| --- | --- |
| GET /datasets/{id}/schema-history | Paginated terminal runs with version and pinned baseline identifiers. |
| GET /datasets/{id}/schema_events, /drift, /freshness_checks, /task_metrics | Ordered report pages. Supply run_id for reproducibility. Schema snapshots, schema events and task diagnostics also accept owner-scoped failed terminal runs. |
| GET /datasets/{id}/freshness | Live UTC status, last successful ingestion, configured interval and next due time. |
| GET /lineage | Required dataset_id and optional run_id. Returns origin=application, nodes, edges and execution state. |
| GET, PUT /alerts/configurations | Required dataset_id. PUT replaces the policy containing interval_minutes, quality_floor, drift thresholds and enabled_kinds. See the walkthrough for units and defaults. |
| GET /alerts | Filter by dataset_id, severity, kind and status (open, acknowledged or all). Paginated owner inbox. |
| POST /alerts/sync | Reconcile bounded runs and capture notifications. Returns processed and open counts. |
| PATCH /alerts/{id} | Send {"acknowledged":true} to record the owner and time. Repeating the request preserves the first acknowledgement. |

See the [Stage 5 walkthrough](STAGE_5.md) for comparison semantics and diagnostic access.

Follow the [Stage 3 walkthrough](STAGE_3.md) for complete PowerShell examples.
