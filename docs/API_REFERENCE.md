# HTTP API

Base URL in local development is `http://127.0.0.1:8000/api/v1`. Interactive documentation at `/docs` and schema at `/openapi.json` describe implemented routes only.

## Available in Stage 1

`GET /health` is public. Success is HTTP 200 with `{"status":"ok","databricks":"unconfigured"}` when the workspace host is absent. With a host present the second field is `"unverified"`, even when credentials or other settings are missing. No database or remote probes are part of this contract.

## Reserved contracts

All paths below are relative to the versioned base. Stages 3–5 will add them. JSON field names use snake_case. Identifiers are UUID strings except for numeric remote job/run IDs. A list response uses `{"items":[],"offset":0,"limit":50,"has_more":false}`. Default limit 50, allowed range 1–200, offset ≥ 0. Use a deterministic secondary ID sort. Overview metrics carry observation timestamps. An unavailable metric is null.

| Method and path | Input | Success contract |
| --- | --- | --- |
| POST /auth/register, /auth/login | email and password | 201 public user; 200 access_token, token_type=bearer and expires_in seconds, respectively |
| GET /auth/me | Bearer token | 200 user ID and email |
| GET /dashboard | Optional date range | 200 owner-scoped counts, trends, recent runs and attention list |
| GET /datasets | Search, archive flag, page | 200 dataset page |
| POST /datasets | Multipart file, name, optional description, CSV options and Idempotency-Key | 202 dataset_id, version_id, batch_id and run_id |
| GET, PATCH /datasets/{id} | UUID; editable metadata or confirmed archive action for PATCH | 200 dataset metadata |
| DELETE /datasets/{id} | Explicit confirmation and authenticated ownership | 204 after supported purge, or 409 when retained history blocks it |
| GET, POST /datasets/{id}/versions | Page; new file plus reader options and Idempotency-Key for POST | 200 version page or 202 accepted upload references |
| GET /datasets/{id}/preview | Version ID, permitted layer, page and run ID for derived data | 200 page of ordered records plus column descriptors |
| GET /datasets/{id}/schema, /profile, /quality | Version ID, optional successful run ID | 200 schema snapshot, page of column profiles, or quality summary |
| GET /datasets/{id}/drift, /freshness | Baseline/current version or check range | 200 drift comparisons or latest status with next expected time (Stage 5) |
| GET, POST /rules | Dataset ID, or rule definition | 200 rule page or 201 rule |
| PATCH, DELETE /rules/{id} | Editable rule fields or confirmed deletion | 200 rule or 204 |
| GET, POST /pipelines | Dataset filter or pipeline configuration | 200 pipeline page or 201 pipeline |
| GET, PATCH /pipelines/{id} | UUID or config edit | 200 pipeline with job reference, task dependencies and scheduling metadata |
| POST /pipelines/{id}/run | Version ID and Idempotency-Key | 202 local run ID and status |
| GET /runs, /runs/{id} | Dataset/state/page filters or a run ID | 200 page or run with remote ID, tasks, UTC timing and sanitized errors |
| POST /runs/{id}/retry, /cancel | Authorized run ID; key for retry | 202 accepted run reference or cancellation request |
| GET /quarantine | Dataset/run, rule ID, severity and page | 200 rejected record page with failures and resolution state |
| POST /remediation | Source run/record IDs, action, optional corrected values and request key | 202 immutable event ID and revalidation reference where applicable |
| GET /lineage | Dataset and optional run ID | 200 application-generated nodes and edges (Stage 5) |
| GET /alerts, PATCH /alerts/{id} | Filters/page or acknowledgement | 200 page or acknowledged alert (Stage 5) |
| GET, PUT /alerts/configurations | Dataset and threshold configuration | 200 authorized alert configuration (Stage 5) |
| GET /exports | Dataset, run, allowlisted report, CSV/JSON and limit | 200 bounded attachment stream. Additional report types in Stage 5. |
| GET, PATCH /settings | Authenticated user or validated non-secret defaults | 200 public settings, including sanitized connection state |

### Shared policies for later routes

- Require an expiring bearer token outside health and authentication entry points. Resolve ownership before remote work. Return 404 for missing or inaccessible objects.
- Uploads stream into a bounded staging flow. Validate extension, content, delimiter, encoding and size; keep user filenames out of path construction. A reused idempotency key with incompatible input returns 409. Failed submissions are recoverable using the stable run identity.
- Rules carry id, dataset_id, name, description, target_columns, rule_type, validated parameters, severity, enabled, created_at and updated_at. Accept known operators and parameter shapes only. Normalize a single target to a one-item list.
- A pending run response contains local id, dataset_id, pipeline_id, version_id, status and nullable remote_run_id. Clients poll until terminal, with backoff. Dataset reports default to the latest published successful run for the selected version and identify it in the response.
- Planned error envelope is `{"error":{"code":"remote_unavailable","message":"Workspace unavailable","request_id":"…"}}`. Use 401 for invalid/expired authentication, 409 for conflicts or unpublished results, 413 for oversized uploads, 422 for input validation, 429 for throttling, 503 for disconnected/unavailable processing, and 504 for remote timeouts. Honor Retry-After where applicable. Stage 1 has no business-error handlers.
