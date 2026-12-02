# Architecture and stage interfaces

## Current execution path

React's query client calls the versioned health route. FastAPI reads server-side settings and returns two public fields. Startup and health checks perform no database initialization or workspace I/O. The settings page and authenticated workflows belong to later stages.

## Planned execution path

```mermaid
flowchart TB
    subgraph Local["Windows workstation"]
        React -->|HTTP JSON| API[FastAPI]
        API -->|SQLAlchemy| Meta[(SQLite)]
    end
    subgraph Remote["Databricks workspace"]
        Volume --> Bronze
        Bronze --> Validate[Profile and validate]
        Validate --> Silver
        Validate --> Quarantine
        Silver --> Gold
        Quarantine --> Gold
        Gold --> Warehouse[SQL Warehouse]
    end
    API -->|Files API| Volume
    API -->|Lakeflow Jobs| Validate
    API -->|SQL connector| Warehouse
```

```mermaid
sequenceDiagram
    actor User
    participant UI as React
    participant API as FastAPI
    participant DB as SQLite
    participant Vol as UC Volume
    participant Job as Lakeflow/Spark
    participant SQL as SQL Warehouse
    User->>UI: Upload a dataset version
    UI->>API: Authorized multipart request + idempotency key
    API->>DB: Check owner and reserve batch/version
    API->>Vol: Stream source to immutable batch path
    API->>DB: Reserve local run identity
    API->>Vol: Write immutable run manifest
    API->>Job: Submit with local run ID as idempotency token
    Job-->>API: Remote run ID
    API->>DB: Persist remote reference
    API-->>UI: 202 and local run ID
    Job->>Vol: Read manifest and source
    Job->>Job: Bronze → profile/validate → Silver + quarantine → Gold
    UI->>API: Poll local run ID
    API->>Job: Refresh nonterminal status
    API->>DB: Record task attempts and safe outcome
    UI->>API: Read results for successful run
    API->>SQL: Owner-scoped, bounded query for published run
    SQL-->>API: Result page
    API-->>UI: Typed JSON
```

## Responsibilities and handoff

| Component | Contract |
| --- | --- |
| Browser | Sends public dataset/version/run UUIDs. Submits a client idempotency key for retryable writes. Treats pending work as asynchronous. |
| FastAPI | Resolves authenticated owner before constructing remote identifiers. Allocates immutable versions and a batch UUID per upload. Controls credentials and schema/table allowlists. |
| SQLite | Records the version's batch/path and each run's manifest path, request key, state and remote ID. A run refers to one version and pipeline of the same dataset. |
| Unity Catalog Volume | Holds unmodified source files, immutable run manifests and remediation payloads at backend-generated paths under the configured Bronze volume. |
| Spark | Uses the persisted batch as the Bronze retry boundary. Writes run-scoped derived outputs. Records multiple failed rules per row. |
| SQL Warehouse | Reads published results by dataset, batch and run. Uses ordered pagination and native parameters for values. |
| Local adapter boundary | `backend/app/integrations/databricks/contracts.py` defines upload, access checks, submission, status, cancellation and analytical pages. Stage 3 supplies implementations. |

### Job input v1

Pass string notebook/job parameters `contract_version=1`, `dataset_id`, `version_id`, `batch_id`, `run_id` and `manifest_path`. The UUIDs correspond to local metadata. Use a server-built path under `/Volumes/<catalog>/<bronze_schema>/<volume>/datasets/<dataset_id>/`. Use `batches/<batch_id>/source.<format>` for input and `runs/<run_id>/manifest.json` for configuration. Retain the original filename separately. File sources and future connectors both produce immutable source objects and reader options.

The versioned manifest contains those UUIDs, schema version (`contract_version`), source name/path/format/size, reader options, a snapshot of enabled rules with UUIDs and severities, resolved reference dataset batch/run IDs, and optional remediation event IDs. Capture config before submission so edits during execution cannot change a run's meaning. Validate paths, identifiers, event ownership, reference ownership and manifest version. Store UTC instants and use ISO 8601 UTC in JSON. Credentials are backend-only.

### Publication, failures and retries

- Reserve a stable identity before each external side effect. Stage 3 must persist/reconcile upload request keys and incomplete uploads (extend metadata by migration where needed). Only complete uploads are eligible for execution.
- Repeat a timed-out submission using the same run UUID as the provider idempotency token. A deliberate new validation gets a new run UUID and rule snapshot. Bound retries with backoff for transient failures.
- Use a single atomic Delta transaction for Bronze data for a batch. Persist the surrogate row IDs in that same commit, even for identical records. On retry reuse the committed batch. Include an explicit committed batch marker for empty inputs (see Delta schemas).
- Write Silver, quarantine and Gold for one run, then publish the run after all required tasks succeed. Readers select only successful runs and use the same run ID across tables. A partial write stays hidden. Breaking schema changes must block publication pending review once drift support lands.
- Normalize remote states into pending, queued, running, succeeded, failed, canceled or skipped. A polling outage leaves the last known state intact. Record sanitized task errors and attempts. Never log raw records or secrets.
- Remediation appends an event and new run. Original records and earlier published results remain available. Only successful revalidation can change the current validated view.

### Operating assumptions

One workspace and local metadata database per installation. Batch inputs and immutable result versions simplify retries, history and owner-scoped reads. Bound uploads, warehouse pages, exports and polling frequency. Schedule within the available serverless quota. Avoid collecting whole Spark frames locally. SQLite's single-writer model suits this local target. A multi-instance deployment would need a shared metadata database, stronger identity and a recoverable background dispatcher. Free Edition has quota and concurrency limits. [Databricks Free Edition limits](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
