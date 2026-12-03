# Local metadata schema

Revision 0003 adds observation_receipts. Its primary key references pipeline_runs.id and ingested_at records the original successful ingestion time used by the live freshness clock. The receipt and unique alert event keys make repeated delivery safe.

Revision 0002 adds login_sessions (token digest, user FK and UTC expiry) and submissions (run PK/FK, owner FK, owner-scoped unique request key, fingerprint, immutable manifest snapshot and ready flag). The snapshot contains rules and references to correction files. Correction values stay in the Volume.

The source of truth is the [ORM module](../backend/app/models/metadata.py) and its [frozen initial revision](../backend/migrations/versions/0001_foundation.py). IDs are application-issued UUID strings. Database-generated timestamps use UTC. Dates stored by SQLite have no zone suffix, so serialize them as UTC at the API boundary.

```mermaid
erDiagram
    USERS ||--o{ DATASETS : owns
    USERS ||--o{ LOGIN_SESSIONS : authenticates
    USERS ||--o{ SUBMISSIONS : requests
    PIPELINE_RUNS ||--o| SUBMISSIONS : reserves
    USERS ||--o{ APPLICATION_SETTINGS : configures
    DATASETS ||--o{ DATASET_VERSIONS : versions
    DATASETS ||--o{ VALIDATION_RULES : governs
    DATASETS ||--o{ PIPELINES : defines
    DATASETS ||--o{ PIPELINE_RUNS : scopes
    PIPELINES ||--o{ PIPELINE_RUNS : executes
    DATASET_VERSIONS ||--o{ PIPELINE_RUNS : processes
    PIPELINE_RUNS ||--o{ PIPELINE_TASKS : records
    PIPELINE_RUNS ||--o{ REMEDIATION_EVENTS : identifies_source
    PIPELINE_RUNS o|--o{ REMEDIATION_EVENTS : revalidates
    USERS ||--o{ REMEDIATION_EVENTS : proposes
    DATASETS ||--o{ ALERT_CONFIGURATIONS : monitors
    DATASETS ||--o{ ALERTS : triggers
    USERS o|--o{ ALERTS : acknowledges
```

| Entity | Identity and constraints |
| --- | --- |
| users | Unique normalized email and password hash. Normalize before writing in the auth service. |
| datasets | Unique name per owner. Archive timestamp, source kind and optional positive freshness interval. |
| dataset_versions | Unique positive version number per dataset, unique batch UUID, immutable file path, format, byte size and reader options. |
| validation_rules | Dataset index, target columns, bounded parameter object in the future service, constrained severity, enabled flag and timestamps. |
| pipelines | Unique name per dataset, positive remote job ID, optional schedule configuration. |
| pipeline_runs | Composite foreign keys prevent pipeline/version mismatch across datasets. Unique request key per dataset and unique nullable remote run ID. Store manifest path and task-independent execution status. |
| pipeline_tasks | Unique task key and positive attempt number per run with constrained state and sanitized failure summary. Duration is derived from timestamps. |
| remediation_events | References source run, row locator, actor, action, optional remote payload path and optional revalidation run. Future service must authorize both runs for the same dataset. |
| alert_configurations / alerts | Unique dataset/kind configuration and unique dataset/event key for alert deduplication. An acknowledgement stores actor and time. |
| application_settings | Unique user/key pair with structured, non-secret defaults. |

SQLite foreign keys are enabled per connection. Historical references restrict deletion. Task attempts cascade with their run and personal settings with their user. Archive is the expected dataset lifecycle. Future explicit purging must account for dependent history and remote retention. JSON fields contain bounded configuration. File contents, record corrections and analytical results live remotely.

To inspect the schema without initializing SQLite, use Alembic's offline SQL command in [SETUP.md](../SETUP.md).
