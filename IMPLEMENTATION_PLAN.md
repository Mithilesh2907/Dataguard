# Implementation plan

## Stage 1 · Foundation and architecture

**Scope** Establish a local, inspectable project with one working API contract, a React consumer, metadata definitions, and stable boundaries for later development.

| Deliverable | Source acceptance criterion |
| --- | --- |
| Stage governance | Root agent instructions, plan, setup guide and truthful status record the one-stage gate. |
| Local application | FastAPI exposes a typed health route under /api/v1. React renders its actual response, loading and failure states. Neither entry point requires workspace access. |
| Configuration and dependencies | Both apps declare dependencies and provide explained configuration examples. Only the backend reads Databricks settings. |
| Metadata | SQLAlchemy models and a frozen initial Alembic revision agree on identifiers, ownership, constraints, tables and indexes. Migration is manual. |
| Remote contracts | Architecture and sequence diagrams, ER diagram, logical Delta schemas, endpoint shapes, job handoff and typed integration interfaces specify how future stages fit together. |
| Handoff | Manual PowerShell steps include expected results and troubleshooting. Foundation tests are provided as source. Perform static checks only. |

## Stage 2 · Authorized

Deliver the manual setup notebook, Delta schema definitions, immutable Bronze ingestion, column profiles, 18 rule operators, severity-aware routing and run-scoped Gold reports. Acceptance includes five synthetic dataset families, retry and scoring checks, a configurable generator and a manual workspace walkthrough. Review statically.

## Stage 3 · Authorized

Deliver local authentication, owner-scoped metadata and reports, immutable uploads and job manifests, asynchronous submission, polling, cancellation and retry, remediation with revalidation, bounded exports, a manual Lakeflow template, API documentation and isolated backend tests. Acceptance follows a version from upload to published reports, including partial-failure recovery and rejection of cross-owner access. Perform static inspection only.

## Stage 4 · Authorized

Connect the React application to the existing versioned API. Deliver account entry, responsive navigation and themes, overview, dataset/version management, profiling, rule editing, job controls and polling, remediation, exports and settings. Acceptance traces a real CSV upload through a published run, a rule change and a corrected record. Cover loading, empty, disconnected, expired-session and error states, add test sources, and document the manual browser walkthrough. Static inspection only.

## Stage 5 · Authorized

Snapshot the previous published version and dataset thresholds at submission. Persist schema differences, statistical comparisons and freshness observations in Gold. Gate breaking changes before Silver publication. Expose owner-scoped history, drift, freshness, application lineage, configurable alerts, acknowledgement and bounded report downloads in FastAPI and React. Acceptance includes first-version, small-sample, stale, breaking-schema, cross-owner and duplicate-notification cases, source tests and a manual Free Edition walkthrough.

## Remaining gates

| Stage | Deliverables after authorization | Acceptance boundary |
| --- | --- | --- |
| 2 | Workspace/Delta setup source, parameterized notebooks, ingestion, profiling, 18 rules, scoring, Silver/quarantine/Gold, samples and generator | Document expected results, null and retry behavior, tests and manual verification. |
| 3 | Auth and ownership, metadata APIs, SDK/SQL adapters, upload, job templates, run/retry/cancel, revalidation, core exports | Async run IDs, scoped reads, error handling, mocked adapter tests. |
| 4 | Responsive application, themes, routing, real data management, profiling, rules, pipeline and quarantine screens | Manual MVP walkthrough traces CSV upload to displayed Gold results. |
| 5 | Historical schema and statistical drift, freshness, lineage, alerts, advanced exports | Integrate Spark, APIs and UI. Document thresholds and edition limitations. |
| 6 | Cross-stage review, security and performance fixes, coverage and complete documentation | Final inventory, verification checklist, known limitations and truthful runtime status. |

Each stage needs its own authorization. Update the relevant row with specific deliverables and checks before starting that stage.
