# DataGuard

DataGuard is a staged data quality and pipeline observability project for a Windows workstation and Databricks. It addresses a practical question after each upload: which records passed, which failed, and which rules explain the result?

**Core workflow** The React workspace connects to FastAPI for local accounts, uploads, rules, Lakeflow runs, published reports, quarantine revalidation and exports. The [browser verification guide](docs/STAGE_4.md) follows one customer file through its original, rule-validated and corrected publications. The [backend walkthrough](docs/STAGE_3.md) provides the equivalent PowerShell workflow.

## Intended data flow

Stage 2 adds manual Databricks processing from source upload through Bronze, profiling, rule evaluation, Silver, quarantine and Gold. Start with the [sample batch walkthrough](docs/STAGE_2.md).

```mermaid
flowchart LR
    UI[React + Vite] --> API[FastAPI]
    API --> M[(SQLite metadata)]
    API --> V[Unity Catalog Volume]
    API --> J[Lakeflow Job]
    V --> B[(Bronze Delta)]
    J --> S[Spark validation]
    B --> S
    S --> C[(Silver)]
    S --> Q[(Quarantine)]
    C --> G[(Gold metrics)]
    Q --> G
    G --> W[SQL Warehouse]
    W --> API
```

SQLite records ownership, configuration and execution references. Spark will preserve each input batch, profile columns and evaluate configurable rules. Valid rows will flow to Silver, rejected rows to quarantine, and aggregate results to Gold. Planned observability includes drift, freshness, lineage, alerts and reports.

| Location | Purpose |
| --- | --- |
| `frontend/` | React/TypeScript application, Vite, Tailwind, TanStack Query, routed screens, Recharts quality history, React Flow task dependencies and browser tests. |
| `backend/` | FastAPI routes, metadata persistence, migrations, Databricks adapters and backend tests. |
| `databricks/` | Notebooks, Spark modules, Lakeflow job template, Delta schemas and data engineering tests. |
| `datasets/` | Synthetic source samples, an example manifest and the configurable generator. |
| `docs/` | Architecture and cross-stage contracts. |

Start with [Windows setup and expected results](SETUP.md). Read the [architecture](docs/ARCHITECTURE.md), [API contracts](docs/API_REFERENCE.md), [metadata design](docs/DATABASE_DESIGN.md) and [Delta schemas](docs/DELTA_SCHEMAS.md) to follow a batch across components. The [implementation plan](IMPLEMENTATION_PLAN.md) and [status record](PROJECT_STATUS.md) track scope and verification.

## Current limits

The health response describes the local API process. After signing in, use **Check connection** to verify the workspace and warehouse. The operating target is a single local backend and a manually configured Free Edition workspace. Browser, API and Databricks runtime verification is pending. Stage 5 adds schema and statistical drift, freshness, application lineage, acknowledged alerts and advanced exports. See the [observability walkthrough](docs/STAGE_5.md) for expected sample results.
