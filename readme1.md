# TraceRCA AI
## Distributed OpenTelemetry Multi-Layer Causal Inference & Auto-Healing Engine

**TraceRCA AI** is a distributed observability and intelligent root cause analysis platform designed to identify, investigate, and explain failures across interconnected microservices.

It collects distributed traces, application logs, and infrastructure metrics through OpenTelemetry, correlates telemetry across services, builds service dependency relationships, and applies temporal analysis, causal inference, evidence scoring, and Graph RAG to identify likely root causes.

The long-term objective is to extend the platform with controlled remediation and auto-healing capabilities.

---

## 1. Project Overview

Modern distributed applications consist of multiple microservices that communicate through network requests and depend on databases, queues, caches, and external services.

When one component fails, the impact can propagate across the system. Traditional monitoring tools can report errors and performance degradation, but engineers often need to manually inspect multiple dashboards and telemetry sources to determine the underlying cause.

TraceRCA AI addresses this problem by connecting observability data with dependency analysis and evidence-based root cause investigation.

### Core objectives

- Collect traces, logs, and metrics from distributed applications.
- Normalize heterogeneous telemetry into a common representation.
- Correlate events across services and telemetry sources.
- Discover and maintain service dependency topology.
- Detect anomalies and investigate incidents.
- Analyze temporal relationships between events.
- Rank likely root-cause services using causal evidence.
- Retrieve supporting evidence through Graph RAG.
- Generate structured explanations and confidence assessments.
- Provide a foundation for controlled auto-healing.

## 2. Real-World Example

Consider an e-commerce application with two microservices:

- **Order Service:** accepts customer orders.
- **Payment Service:** processes payments.

A customer submits an order. The Order Service calls the Payment Service to complete the transaction.

Suppose the Payment Service becomes unavailable.

The following sequence occurs:

1. The customer submits an order.
2. The Order Service receives the request.
3. The Order Service attempts to call the Payment Service.
4. The Payment Service does not respond.
5. The Order Service records a connection error.
6. The order request fails and returns an HTTP error.
7. OpenTelemetry captures the distributed trace.
8. TraceRCA AI receives the trace, logs, and metrics.
9. The system correlates the failed request with the service dependency graph.
10. RCA investigates the incident and ranks Payment Service as a likely root-cause candidate.
11. The system presents the supporting evidence and confidence assessment.

**Important:** The Order Service is where the failure becomes visible, but the Payment Service may be the underlying source. TraceRCA AI uses dependency and telemetry evidence to distinguish the affected service from the likely root cause.

## 3. System Architecture

TraceRCA AI is organized into three major parts.

### Part 1 — Observability Foundation

Purpose: Collect, validate, store, normalize, and correlate telemetry.

Main pipeline:

OpenTelemetry → Telemetry Ingestion → PostgreSQL → Normalization → Correlation → Service Topology → Anomaly Detection

Key capabilities:
- Trace, log, and metric ingestion.
- OpenTelemetry integration.
- Common telemetry representation.
- Trace and event correlation.
- Service dependency graph.
- Basic anomaly detection.
- Dashboard telemetry visibility.

### Part 2 — AI Root Cause Intelligence

Purpose: Investigate incidents and identify likely root causes using telemetry, temporal, causal, and graph-based evidence.

Main pipeline:

Incident Context → Event Correlation → Dependency Graph → Temporal Analysis → Causal Inference → Root-Cause Ranking → Evidence & Confidence → Graph RAG → RCA Explanation → RCA API

Key capabilities:
- RCA backend foundation.
- Incident and event correlation.
- Service dependency graph integration.
- Temporal analysis.
- Causal inference and root-cause ranking.
- Evidence retrieval and confidence scoring.
- Graph RAG and explanations.
- RCA API and asynchronous job execution.

### Part 3 — Auto-Healing & Production

Purpose: Extend RCA results into controlled remediation workflows.

Planned capabilities:
- Remediation recommendation generation.
- Remediation policy validation.
- Human approval and authorization.
- Controlled execution.
- Post-remediation health verification.
- Rollback and audit trail.
- Production hardening.

**Status:** Planned / not yet implemented.

## 4. Technology Stack

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | Next.js | Dashboard interface |
| Backend API | FastAPI | API endpoints and orchestration |
| Language | Python | Backend and RCA implementation |
| Telemetry | OpenTelemetry | Distributed traces, logs, metrics |
| Primary database | PostgreSQL | Persistent telemetry and incident data |
| Cache and queue | Redis | Caching and asynchronous RCA jobs |
| Graph database | Neo4j | Service topology and dependency relationships |
| ORM | SQLAlchemy | Database access |
| Migrations | Alembic | Database schema evolution |
| Validation | Pydantic | Request and response validation |
| Containers | Docker | Local infrastructure services |
| Testing | pytest | Unit, integration, and regression tests |

Only list additional libraries and services after verifying their actual use in the repository.

## 5. Storage Responsibilities

### PostgreSQL
Stores structured and persistent application data, including telemetry events and incident-related records.

### Redis
Supports caching and asynchronous RCA job processing. The RCA job queue uses Redis Streams and consumer groups.

### Neo4j
Stores service nodes and dependency relationships, allowing the RCA engine to explore upstream and downstream service relationships.

These systems serve different purposes and are not interchangeable.

## 6. Telemetry Processing Workflow

1. Instrumented microservices generate telemetry.
2. OpenTelemetry exports telemetry to the ingestion layer.
3. The ingestion API validates incoming data.
4. Telemetry is converted into the internal event representation.
5. Normalized records are persisted.
6. Correlation logic connects related events.
7. Service topology represents dependencies.
8. Anomaly detection identifies suspicious behavior.
9. Incident context is supplied to the RCA engine.
10. RCA retrieves relevant telemetry and topology evidence.
11. Temporal and causal analysis evaluate candidate causes.
12. Evidence scoring and Graph RAG support the investigation.
13. RCA results are exposed through the API.

## 7. API Overview

Document the implemented endpoints using their actual route definitions.

Known telemetry endpoints:

- `POST /telemetry/traces`
- `POST /telemetry/logs`
- `POST /telemetry/metrics`

Known RCA endpoints:

- `POST /rca/analyze`
- `POST /rca/jobs`
- `GET /rca/jobs/{job_id}`

Verify route prefixes and response schemas in the code before publishing this list.

## 8. Project Structure

Document the current repository structure, including:

- `backend/` — FastAPI application and RCA implementation.
- `frontend/` — dashboard application, if present in the repository.
- `infra/` — local infrastructure configuration.
- `tests/` — unit and integration tests.
- `docs/` — architecture and technical documentation.
- `shared/` — shared contracts or schemas, if present.

Include a detailed directory tree only after inspecting the actual repository.

## 9. Local Development

Document verified setup instructions for:

- Python environment creation and dependency installation.
- Environment variables.
- PostgreSQL, Redis, and Neo4j startup.
- Database migrations.
- Backend startup.
- RCA worker startup.
- Frontend startup.
- Test execution.

Use the commands and environment variables that actually exist in the project.

## 10. Validation and Testing

Record test results with the date, command, and scope.

Latest full regression validation:

- Command: `python -m pytest -q`
- Result: **308 passed, 6 warnings**
- Duration: 17.58 seconds
- Date: 30 October 2026

The warnings were deprecations involving Starlette/httpx and SQLAlchemy datetime handling. They were not test failures.

Additional integration validation includes:
- Distributed order-to-payment trace propagation.
- Dashboard telemetry visibility.
- Controlled Payment Service failure.
- Trace, log, and metric capture for the failure.
- Synchronous RCA investigation.
- Asynchronous RCA job completion.
- Redis pending-message verification.

Keep these integration results distinct from automated test results.

## 11. Current Project Status

| Project Part | Status |
|---|---|
| Part 1 — Observability Foundation | Completed |
| Part 2 — AI Root Cause Intelligence | D2.1–D2.8 completed |
| Phase A — End-to-end integration validation | Validation completed; documentation closeout pending |
| Phase B — RCA Dashboard UI | Pending |
| Part 3 — Auto-Healing & Production | Planned |

## 12. Known Limitations

Maintain a factual list of limitations established by implementation and testing.

Examples to verify and document:
- RCA rankings are heuristic evidence-based scores, not calibrated probabilities.
- A service may have insufficient direct telemetry even when dependency evidence suggests it is responsible.
- Temporal classification requires a relevant anomaly timestamp.
- An incident must be explicitly created or submitted through the implemented workflow; do not claim automatic incident creation unless implemented.
- Auto-healing is not yet implemented.

## 13. Roadmap

1. Complete Phase A integration and documentation closeout.
2. Implement Phase B RCA dashboard UI.
3. Connect frontend incident investigation views to RCA APIs.
4. Present candidates, evidence, confidence, topology, and explanations.
5. Design and implement Part 3 controlled auto-healing.
6. Add production security, reliability, and operational safeguards.

## 14. Documentation

Keep links to the detailed architecture, RCA engine design, API contracts, implementation decisions, and validation reports here.

## 15. Disclaimer

TraceRCA AI is an engineering project for distributed observability and evidence-based root-cause investigation. RCA outputs are investigative recommendations and should not be treated as guaranteed proof of causality or as authorization for automatic production changes.