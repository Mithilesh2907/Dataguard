# DataGuard

DataGuard is a staged data quality and pipeline observability project for a Windows workstation and Databricks. It addresses a practical question after each upload: which records passed, which failed, and which rules explain the result?

**Through Stage 3** FastAPI supports local accounts, uploads, rules, Lakeflow execution, published reports, quarantine revalidation and exports. The local React page displays API health. The full workflow is available through the backend source and its [manual verification guide](docs/STAGE_3.md). The operational React screens belong to Stage 4.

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
| `frontend/` | TypeScript, React, Vite, Tailwind and TanStack Query. Router, Recharts and React Flow dependencies are declared for later screens. |
| `backend/` | Python, FastAPI, SQLAlchemy, Alembic, tests and typed Databricks integration interfaces. |
| `databricks/` | Reserved notebook, Spark module, job, Delta SQL and test directories. |
| `datasets/` | Reserved for synthetic source samples and their generator. |
| `docs/` | Architecture and cross-stage contracts. |

Start with [Windows setup and expected results](SETUP.md). Read the [architecture](docs/ARCHITECTURE.md), [API contracts](docs/API_REFERENCE.md), [metadata design](docs/DATABASE_DESIGN.md) and [Delta schemas](docs/DELTA_SCHEMAS.md) to follow a batch across components. The [implementation plan](IMPLEMENTATION_PLAN.md) and [status record](PROJECT_STATUS.md) track scope and verification.

## Current limits

The health response describes the local API process. Entering a workspace host changes its label to unverified. Authentication, remote connectivity and data quality results first require the corresponding later stages and manual setup. The initial operating target is a single local backend and a small Free Edition learning workspace. Additional source adapters, such as PostgreSQL or a REST source, can later reuse the version, batch and manifest contracts.
