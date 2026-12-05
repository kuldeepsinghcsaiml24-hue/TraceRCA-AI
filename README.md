# TraceRCA AI

**Distributed OpenTelemetry Multi-Layer Causal Inference & Auto-Healing Engine**

TraceRCA AI is an observability and root-cause-analysis (RCA) platform for distributed, microservice-based systems. It connects traces, logs, metrics, and topology into a single evidence chain, so that the *actual* cause of a failure can be found, explained, and safely remediated.

---

## Table of Contents

- [Overview](#overview)
- [Key Capabilities](#key-capabilities)
- [Project Vision](#project-vision)
- [Architecture](#architecture)
- [Project Status](#project-status)
- [Telemetry Ingestion API](#telemetry-ingestion-api)
- [OpenTelemetry Integration](#opentelemetry-integration)
- [Database Schema Evolution](#database-schema-evolution)
- [Telemetry Normalization](#telemetry-normalization)
  - [Why Normalization Matters](#why-normalization-matters)
  - [Normalized Telemetry Schema](#normalized-telemetry-schema)
  - [Trace Normalization](#trace-normalization)
  - [Log Normalization](#log-normalization)
  - [Metric Normalization](#metric-normalization)
  - [Normalization Service / Pipeline](#normalization-service--pipeline)
  - [Normalization Roadmap](#normalization-roadmap)
- [Telemetry Correlation](#telemetry-correlation)
  - [Why Correlation Matters](#why-correlation-matters)
  - [Correlation Contract & Identifiers](#correlation-contract--identifiers)
  - [Correlation Rules](#correlation-rules)
  - [Trace–Log Correlation](#tracelog-correlation)
  - [Trace–Metric Correlation](#tracemetric-correlation)
  - [Time / Service-Based Correlation](#time--service-based-correlation)
  - [Unified Correlation Service / Pipeline](#unified-correlation-service--pipeline)
  - [Correlation Roadmap](#correlation-roadmap)
- [Service Topology + Neo4j](#service-topology--neo4j)
  - [Why Service Topology Matters](#why-service-topology-matters)
  - [Topology Architecture](#topology-architecture)
  - [Topology Contract](#topology-contract)
  - [Topology Construction Rules](#topology-construction-rules)
  - [Topology Schemas](#topology-schemas)
  - [Neo4j Infrastructure](#neo4j-infrastructure)
  - [Neo4j Connection Layer](#neo4j-connection-layer)
  - [Service-Node Creation / Upsert](#service-node-creation--upsert)
  - [Dependency-Edge Creation / Upsert](#dependency-edge-creation--upsert)
  - [Topology Construction Pipeline](#topology-construction-pipeline)
  - [Topology Query / Retrieval](#topology-query--retrieval)
  - [Dashboard Integration Direction](#dashboard-integration-direction)
  - [Topology Testing & Verification](#topology-testing--verification)
  - [Topology Roadmap](#topology-roadmap)
- [Basic Anomaly Detection](#basic-anomaly-detection)
  - [Anomaly Detection Objective](#anomaly-detection-objective)
  - [Anomaly Contract](#anomaly-contract)
  - [Latency Anomaly Detection](#latency-anomaly-detection)
  - [Error-Rate Anomaly Detection](#error-rate-anomaly-detection)
  - [Metric Anomaly Detection](#metric-anomaly-detection)
  - [Unified Anomaly Detection Service](#unified-anomaly-detection-service)
  - [Anomaly Detection Testing & Verification](#anomaly-detection-testing--verification)
  - [Part 1 Final Output](#part-1-final-output)
  - [Anomaly Detection Roadmap](#anomaly-detection-roadmap)
- [Dashboard](#dashboard)
  - [Dashboard Data Flow & Architecture](#dashboard-data-flow--architecture)
  - [Architecture Layers](#architecture-layers)
  - [Design Principles](#design-principles)
  - [Storage Responsibilities](#storage-responsibilities)
  - [Dashboard Sections → Data Source](#dashboard-sections--data-source)
  - [Dashboard API Contracts](#dashboard-api-contracts)
  - [Frontend Structure](#frontend-structure)
  - [Demo Microservice](#demo-microservice)
  - [Dashboard Roadmap](#dashboard-roadmap)
- [Part 1 Final Verification](#part-1-final-verification)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Testing](#testing)

---

## Overview

Modern systems can contain dozens or hundreds of interconnected services. When something fails, the visible error is rarely the real cause. TraceRCA AI is built to answer the full chain of incident questions:

```mermaid
flowchart TD
    A[What happened?] --> B[Where did it happen?]
    B --> C[When did it happen?]
    C --> D[Which services were affected?]
    D --> E[How did the failure propagate?]
    E --> F[What is the most relevant root-cause evidence?]
    F --> G[What remediation can safely be performed?]
```

### Detailed Explanation

In a microservice system, one user action is handled by many independent services. Each service writes its own logs, exposes its own metrics, and creates its own spans. During an incident, an engineer must manually connect these pieces. TraceRCA AI aims to make that connection explicit and repeatable.

| Question | What it means | Evidence that helps answer it |
|---|---|---|
| What happened? | The observable symptom | Error spans, error logs, anomalies |
| Where did it happen? | The service or operation involved | `service_name`, `operation_name` |
| When did it happen? | The incident time window | `timestamp` on every event |
| Which services were affected? | Neighbours in the dependency graph | `DEPENDS_ON` relationships |
| How did the failure propagate? | Order of events across services | Temporal analysis and topology |
| What is the most relevant evidence? | Data supporting a hypothesis | Ranked candidates with evidence IDs |
| What can safely be remediated? | A controlled, authorized action | Approval, authorization, verification, rollback |

### Guiding Principles

- **Evidence first:** a conclusion should point back to real telemetry.
- **Correlation is not causation:** related events are treated as clues, not proof.
- **Missing data is reported:** the system states what it could not see.
- **Safety before automation:** remediation requires approval and authorization.

---

## Key Capabilities

| Area | Capability |
|---|---|
| **Telemetry** | OpenTelemetry traces, application logs, infrastructure metrics |
| **Context** | Service metadata, service dependency graphs, deployment and configuration changes |
| **Correlation** | Incident and alert correlation, temporal dependency analysis |
| **Intelligence** | Causal inference, Graph RAG, evidence-based root-cause analysis |
| **Impact** | Blast-radius analysis |
| **Action** | Remediation recommendations, controlled auto-healing |

### Understanding the Capability Areas

- **Telemetry** is the raw input. Traces show the path of a request, logs describe individual moments, and metrics show numeric behaviour over time.
- **Context** explains how services relate to each other, so a signal is not read in isolation.
- **Correlation** groups events that probably belong to the same incident.
- **Intelligence** turns grouped evidence into ranked, explained hypotheses.
- **Impact** estimates which other services may be affected.
- **Action** covers recommendations and controlled recovery, always behind safety checks.

---

## Project Vision

A single user request can travel through many components:

```mermaid
flowchart TD
    U[User] --> G[API Gateway]
    G --> A[Auth Service]
    A --> O[Order Service]
    O --> P[Payment Service]
    O --> I[Inventory Service]
    P --> D[(Database)]
    I --> D
```

When a failure occurs, the visible symptom may sit far from the underlying cause. For example:

```mermaid
flowchart TD
    A[Database slowdown] --> B[Payment latency increases]
    B --> C[Order Service timeout]
    C --> D[API Gateway errors]
    D --> E[User-facing failure]
```

Traditional monitoring shows each of these signals separately. TraceRCA AI connects them and preserves the relationships required for deeper analysis.

### Core Problem

Distributed systems produce many kinds of operational data:

- Distributed traces
- Application logs
- Infrastructure metrics
- Service metadata and dependency relationships
- Alerts and incident information
- Deployment and configuration changes

The challenge is not collecting this data. It is **understanding** it: correlating signals across services and time to find the root cause and decide what can be fixed safely.

### Why the Visible Symptom Can Mislead

In the example above, the user sees an API Gateway error. Looking only at the gateway would suggest that the gateway is faulty. Following the chain backwards shows an Order Service timeout, then Payment latency, and finally a database slowdown. This is why TraceRCA keeps relationships between signals instead of showing each one separately.

| Layer | Visible signal | Possible misreading | Better question |
|---|---|---|---|
| API Gateway | Error responses | "The gateway is broken" | Which downstream call failed? |
| Order Service | Timeout | "Order Service is slow" | What was it waiting for? |
| Payment Service | High latency | "Payment code regressed" | Did its dependency slow down first? |
| Database | Slow queries | "Normal load variation" | Does the timing match the incident? |

---

## Architecture

The project is delivered in three parts:

| Part | Name | Focus |
|---|---|---|
| **Part 1** | Observability Foundation | Ingest, normalize, and correlate telemetry; build service topology; detect anomalies |
| **Part 2** | AI Root Cause Intelligence | Causal inference, Graph RAG, evidence-based RCA, blast-radius analysis |
| **Part 3** | Auto-Healing & Production | Remediation recommendations, controlled auto-healing, production hardening |

### Part 1 — Observability Foundation

Part 1 produces reliable, structured information for the AI intelligence layer to consume.

```mermaid
flowchart TD
    S[Applications / Microservices] --> OT[OpenTelemetry]
    OT --> T[Traces / Logs / Metrics]
    T --> ING[Ingestion]
    ING --> NORM[Normalization]
    NORM --> CORR[Correlation]
    CORR --> PG[(PostgreSQL)]
    CORR --> RD[(Redis)]
    PG --> META[Service Metadata]
    META --> TOPO[Service Topology]
    TOPO --> N4J[(Neo4j)]
    N4J --> ANOM[Anomaly Detection]
```

**Expected output of Part 1:** Telemetry → Normalized Events → Correlated Events → Service Topology → Anomalies.

### How the Three Parts Connect

1. **Part 1** produces clean and structured observability data.
2. **Part 2** consumes that data to build incident evidence and ranked root-cause hypotheses.
3. **Part 3** acts on results only through approval, authorization, health verification, and rollback controls.

Each part depends on the quality of the one before it. If ingestion drops fields or topology is incomplete, later analysis must report that limitation.

### Technology Responsibilities

| Technology | Role in TraceRCA |
|---|---|
| OpenTelemetry | Standard source of telemetry |
| FastAPI | HTTP API layer |
| Pydantic | Request and data validation |
| SQLAlchemy | Database models and persistence |
| Alembic | Database schema migrations |
| PostgreSQL | Persistent telemetry storage |
| Redis | Temporary data and RCA job processing through Redis Streams |
| Neo4j | Service dependency graph |
| Next.js | Dashboard frontend |
| pytest | Automated testing |

---

## Project Status

**Part 1 (Observability Foundation) is complete.**

| Part | Status |
|---|---|
| Part 1 — Observability Foundation | ✅ Complete — ingestion, normalization, correlation, service topology, and anomaly detection complete |
| Part 2 — AI Root Cause Intelligence | ⏳ Planned |
| Part 3 — Auto-Healing & Production | ⏳ Planned |

### Part 1 Workstreams

| Workstream | Status |
|---|---|
| Telemetry Ingestion API | ✅ Complete |
| OpenTelemetry Integration | ✅ Complete |
| Database Schema Evolution (trace fields) | ✅ Complete |
| Telemetry Normalization | ✅ Complete |
| Telemetry Correlation | ✅ Complete |
| Service Topology + Neo4j | ✅ Complete |
| Basic Anomaly Detection | ✅ Complete |
| Dashboard | 🔄 In progress — architecture, API contracts, and topology view verified |

---

## Telemetry Ingestion API

The Telemetry Ingestion API is the entry point for telemetry from OpenTelemetry-enabled services. It validates incoming data, converts it into the internal `TelemetryEvent` model, and persists it to PostgreSQL.

**Status:** ✅ Complete

### Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/telemetry/traces` | Ingest trace spans |
| `POST` | `/telemetry/logs` | Ingest application logs |
| `POST` | `/telemetry/metrics` | Ingest infrastructure metrics |

### Request Flow

```mermaid
flowchart TD
    C[Client] --> API[FastAPI API]
    API --> V{Request valid?}
    V -- No --> E422[422 Unprocessable Entity]
    V -- Yes --> SVC[Telemetry Ingestion Service]
    SVC --> DB{Database write}
    DB -- Success --> OK[201 Created]
    DB -- Failure --> RB[Transaction rollback]
    RB --> H[API error handler]
    H --> E500[500 Internal Server Error]
```

### Build Checklist

- [x] Freeze telemetry contracts
- [x] Create Pydantic telemetry ingestion schemas
- [x] Implement telemetry ingestion service
- [x] Implement `POST /telemetry/traces`
- [x] Implement `POST /telemetry/logs`
- [x] Implement `POST /telemetry/metrics`
- [x] Connect ingestion service to PostgreSQL
- [x] Error handling and validation
- [x] Unit and API tests
- [x] OpenTelemetry integration test

### Validation Rules

Validation is enforced with Pydantic. Whitespace-only values are rejected for important string fields, maximum lengths are enforced on identifiers and messages, and flexible OpenTelemetry attributes are preserved.

| Signal | Rules |
|---|---|
| **Traces** | `trace_id`, `span_id`, `service_name`, `operation_name` must be non-empty; optional parent span ID has a maximum length; `duration_ms` must not be negative; `status` must be `UNSET`, `OK`, or `ERROR` |
| **Logs** | `service_name` and `message` must be non-empty; maximum message length; timestamp must be valid |
| **Metrics** | `service_name` and `metric_name` must be non-empty and valid; `metric_value` must be numeric; timestamp must be valid |

Invalid requests return `422 Unprocessable Entity`.

### Error Handling

The ingestion service handles SQLAlchemy errors and operating-system/database connection errors. On failure it:

1. Rolls back the active transaction, so no partial writes are left behind.
2. Re-raises the original exception.
3. Lets the API layer translate it into a consistent client response, without exposing internal database details.

All three endpoints return the same structure on persistence failure:

```http
HTTP/1.1 500 Internal Server Error
```

```json
{
  "detail": "Failed to persist telemetry event"
}
```

| Scenario | Status Code |
|---|---|
| Event stored successfully | `201 Created` |
| Invalid request payload | `422 Unprocessable Entity` |
| Database / persistence failure | `500 Internal Server Error` |

### Testing & Verification

Coverage includes trace, log, and metric persistence; successful and invalid API requests for all three telemetry types; and database failure / transaction rollback handling. API success-path tests isolate the HTTP contract from real persistence, while the ingestion service tests verify actual PostgreSQL writes.

```bash
pytest -q tests/test_ingestion_service.py tests/test_telemetry_api.py
```

**16 tests passed** — schema validation works for traces, logs, and metrics; database errors are handled and rolled back at the service layer; all endpoints return a consistent `500` on persistence failure; existing ingestion functionality is unaffected.

### Example Requests (Illustrative)

The following payloads illustrate the fields described in the validation rules. Check the actual Pydantic schemas for the exact required fields.

```json
{
  "trace_id": "abc123",
  "span_id": "span456",
  "service_name": "payment-service",
  "operation_name": "process-payment",
  "duration_ms": 245.5,
  "status": "ERROR"
}
```

```json
{
  "service_name": "payment-service",
  "message": "Database connection failed",
  "trace_id": "abc123",
  "span_id": "span456"
}
```

```json
{
  "service_name": "payment-service",
  "metric_name": "cpu_usage",
  "metric_value": 95.4
}
```

### Common Validation Failures

| Input problem | Expected result |
|---|---|
| Empty or whitespace-only `service_name` | `422` |
| Negative `duration_ms` | `422` |
| `status` outside `UNSET`, `OK`, `ERROR` | `422` |
| Non-numeric `metric_value` | `422` |
| Valid payload but database unavailable | `500` with a safe error message |

---

## OpenTelemetry Integration

**Status:** ✅ Complete

This verifies the complete telemetry flow from an OpenTelemetry span through to PostgreSQL, using the real ingestion service and a real database rather than mocking persistence.

```mermaid
flowchart TD
    SP[OpenTelemetry Span] --> CTS[create_telemetry_span]
    CTS --> TS[TelemetrySpan]
    TS --> TIR[TraceIngestRequest]
    TIR --> IT[ingest_trace]
    IT --> PG[(PostgreSQL)]
    PG --> EV[TelemetryEvent]
```

This confirms that the OpenTelemetry foundation feeds correctly into the telemetry ingestion pipeline.

### Verification

| Test run | Result |
|---|---|
| Full project test suite | 28 passed |
| OpenTelemetry integration test (standalone) | 1 passed |
| Existing OpenTelemetry tests + integration test | 3 passed |

### Output

```mermaid
flowchart TD
    TS[Telemetry Sources] --> OT[OpenTelemetry / API]
    OT --> ING[Telemetry Ingestion]
    ING --> VAL[Validation]
    VAL --> EV[Normalization-ready TelemetryEvent]
    EV --> PG[(PostgreSQL Storage)]
```

This output is the input boundary for telemetry normalization:

```mermaid
flowchart LR
    ING[Telemetry Ingestion API] --> NORM[Telemetry Normalization]
```

### What Each Step Does

| Step | Responsibility |
|---|---|
| OpenTelemetry Span | Captures one unit of work |
| `create_telemetry_span` | Converts the span into an internal representation |
| `TelemetrySpan` | Holds the span data |
| `TraceIngestRequest` | Validates the data at the ingestion boundary |
| `ingest_trace` | Persists the trace event |
| PostgreSQL | Stores the record |
| `TelemetryEvent` | The stored model used by later stages |

Testing with a real database matters because a mocked test cannot detect a missing column or a persistence mismatch.

---

## Database Schema Evolution

**Status:** ✅ Complete

Inspected the telemetry data produced by ingestion and compared the ingestion schemas, SQLAlchemy models, and the actual PostgreSQL table structure.

### Findings

The `telemetry_events` table already stored:

`event_type`, `timestamp`, `service_name`, `trace_id`, `span_id`, `parent_span_id`, `message`, `metric_name`, `metric_value`, `attributes`, `created_at`

However, the trace ingestion schema already accepted three fields that were **not** being persisted:

- `operation_name`
- `duration_ms`
- `status`

These matter for the RCA pipeline because:

| Field | Why it matters |
|---|---|
| `operation_name` | Identifies the failing or slow operation |
| `duration_ms` | Enables latency and performance analysis |
| `status` | Enables error/failure detection |

### Schema Update

The `TelemetryEvent` SQLAlchemy model was updated with:

```text
operation_name  VARCHAR(255)
duration_ms     FLOAT
status          VARCHAR(50)
```

### Migration

An Alembic migration was generated and applied:

```text
ce12331ef2cd → c0ebede2393f_add_trace_fields_to_telemetry_events.py
```

PostgreSQL verification confirmed the three new columns are present on `telemetry_events`. Existing log and metric records correctly show the new fields as `None` for historical rows created before the schema update.

### Trace Ingestion Update

The trace ingestion service was updated to persist `operation_name`, `duration_ms`, and `status` on new trace events.

```bash
pytest -q tests/test_ingestion_service.py tests/test_telemetry_integration.py
```

**7 tests passed** — the updated trace ingestion service correctly persists `operation_name`, `duration_ms`, and `status`; existing log and metric ingestion is unaffected; an OpenTelemetry trace flows end to end through the ingestion pipeline into PostgreSQL.

### Why This Change Was Important

Accepting a field in the API but not storing it causes silent data loss: the request succeeds, yet later analysis cannot use the value. Without `duration_ms` there is no latency analysis, and without `status` failed spans cannot be identified.

### Migration Checklist for Future Schema Changes

1. Compare the request schema, ORM model, and real table.
2. Update the SQLAlchemy model.
3. Generate an Alembic migration and review it.
4. Apply it with `alembic upgrade head`.
5. Verify the columns in PostgreSQL.
6. Confirm older rows remain readable.
7. Run ingestion and integration tests.

---

## Telemetry Normalization

**Status:** ✅ Complete

### Why Normalization Matters

Telemetry arrives in three different shapes:

```text
Trace:  service_name, operation_name, duration_ms, status, trace_id
Log:    service_name, message, trace_id
Metric: service_name, metric_name, metric_value
```

If these are sent directly to the RCA engine, it has to understand three different formats. Normalization converts all three into one common structure before anything downstream sees them:

```mermaid
flowchart TD
    ING[Telemetry Ingestion] --> T[Trace]
    ING --> L[Log]
    ING --> M[Metric]
    T --> N[Normalization]
    L --> N
    M --> N
    N --> NT[NormalizedTelemetry]
    NT --> RCA[Correlation / Causal Analysis / Root Cause]
```

This is what lets the RCA engine ask cross-signal questions such as *"did the CPU spike happen before the request became slow?"* or *"did the database error occur during the failed trace?"* — questions that require traces, logs, and metrics to already speak the same language.

> **Normalization** = converting different telemetry formats into one common language so the rest of TraceRCA can analyze traces, logs, and metrics together.

Raw ingestion schemas are not replaced — they are kept as the input boundary, and normalization sits as a layer after them:

```mermaid
flowchart TD
    ING[Telemetry Ingestion] --> TS[Trace Schema]
    ING --> LS[Log Schema]
    ING --> MS[Metric Schema]
    TS --> NORM[Normalization]
    LS --> NORM
    MS --> NORM
    NORM --> NT[NormalizedTelemetry]
    NT --> RCA[RCA / Correlation]
```

### Normalized Telemetry Schema

Rather than three separate normalized schemas (one each for traces, logs, metrics), a single common schema was designed:

```text
                 NormalizedTelemetry
                /         |          \
            Trace        Log        Metric
```

| Field | Type | Required | Used by |
|---|---|---|---|
| `event_id` | UUID | ✅ | all |
| `event_type` | `trace` / `log` / `metric` | ✅ | all |
| `timestamp` | datetime | ✅ | all |
| `service_name` | string | ✅ | all |
| `operation_name` | string \| None | — | trace |
| `trace_id` | string \| None | — | trace, log |
| `span_id` | string \| None | — | trace, log |
| `parent_span_id` | string \| None | — | trace |
| `duration_ms` | float \| None | — | trace |
| `status` | `UNSET`/`OK`/`ERROR` \| None | — | trace |
| `message` | string \| None | — | log |
| `metric_name` | string \| None | — | metric |
| `metric_value` | float \| None | — | metric |
| `attributes` | `dict[str, Any]` | ✅ | all |

**Validation rules:**

- `event_type` must be `trace`, `log`, or `metric`
- `service_name` is required and cannot be empty or whitespace-only
- `duration_ms` cannot be negative
- `status` must be `UNSET`, `OK`, or `ERROR`
- `message` cannot be empty if provided
- `metric_name` has string length limits
- Identifier fields are optional strings with length limits
- `attributes` must be a dictionary

```bash
pytest -q
```

**9 tests passed**, confirming:

- Valid `NormalizedTelemetry` objects are accepted
- Invalid `event_type` is rejected
- Negative `duration_ms` is rejected
- Empty `service_name` is rejected
- Invalid `status` is rejected
- Empty `message` is rejected
- Trace, log, and metric telemetry all fit the common schema

### Trace Normalization

**Status:** ✅ Complete

| Source field (`TelemetryEvent`) | Normalized field |
|---|---|
| `id` | `event_id` |
| `event_type` | `event_type` |
| `timestamp` | `timestamp` |
| `service_name` | `service_name` |
| `operation_name` | `operation_name` |
| `trace_id` | `trace_id` |
| `span_id` | `span_id` |
| `parent_span_id` | `parent_span_id` |
| `duration_ms` | `duration_ms` |
| `status` | `status` |
| `attributes` | `attributes` |

`message`, `metric_name`, and `metric_value` remain `None` for trace events.

```python
NormalizedTelemetry(
    event_type="trace",
    service_name="payment-service",
    operation_name="process-payment",
    duration_ms=245.5,
    status="ERROR",
    trace_id="abc123",
    span_id="span456",
)
```

A guard prevents other event types from reaching the trace normalizer:

```python
if event.event_type != "trace":
    raise ValueError("Expected a trace telemetry event")
```

```bash
pytest -q tests/test_trace_normalizer.py tests/test_normalized_telemetry.py
```

**13 tests passed** — trace telemetry is correctly transformed from the persisted `TelemetryEvent` into `NormalizedTelemetry`; all trace fields are preserved; non-trace events are rejected by the trace normalizer; missing optional fields and attributes are handled safely.

### Log Normalization

**Status:** ✅ Complete

| Source field (`TelemetryEvent`) | Normalized field |
|---|---|
| `id` | `event_id` |
| `event_type` | `event_type` |
| `timestamp` | `timestamp` |
| `service_name` | `service_name` |
| `trace_id` | `trace_id` |
| `span_id` | `span_id` |
| `message` | `message` |
| `attributes` | `attributes` |

`operation_name`, `parent_span_id`, `duration_ms`, `status`, `metric_name`, and `metric_value` remain `None` for log events.

```python
NormalizedTelemetry(
    event_type="log",
    service_name="payment-service",
    message="Database connection failed",
    trace_id="abc123",
    span_id="span456",
    attributes={"level": "ERROR"},
)
```

Edge cases tested: a log without `trace_id`, a log without `span_id`, and a log with `attributes=None` (which normalizes to `{}`).

```bash
pytest -q tests/test_log_normalizer.py
```

**2 tests passed** — log telemetry normalizes correctly, with optional fields and missing attributes handled safely.

### Metric Normalization

**Status:** ✅ Complete

Converts persisted `TelemetryEvent` metric records into the common `NormalizedTelemetry` representation.

| Source field (`TelemetryEvent`) | Normalized field |
|---|---|
| `id` | `event_id` |
| `event_type` | `event_type` |
| `timestamp` | `timestamp` |
| `service_name` | `service_name` |
| `metric_name` | `metric_name` |
| `metric_value` | `metric_value` |
| `attributes` | `attributes` |

`operation_name`, `trace_id`, `span_id`, `parent_span_id`, `duration_ms`, `status`, and `message` remain `None` for metric events.

```python
NormalizedTelemetry(
    event_type="metric",
    service_name="payment-service",
    metric_name="cpu_usage",
    metric_value=95.4,
    attributes={...},
)
```

A guard prevents other event types from reaching the metric normalizer, and attributes are handled safely when missing:

```python
if event.event_type != "metric":
    raise ValueError("Expected a metric telemetry event")
```

Zero and negative metric values are preserved correctly rather than being treated as missing data.

```bash
pytest -q tests/test_metric_normalizer.py
```

**5 tests passed.**

Combined verification across all three normalizers:

```bash
pytest -q tests/test_trace_normalizer.py tests/test_log_normalizer.py tests/test_metric_normalizer.py
```

**14 tests passed** — trace, log, and metric telemetry can all be transformed correctly into the common `NormalizedTelemetry` structure, and the metric normalizer handles optional attributes and valid metric values safely.

### Normalization Service / Pipeline

**Status:** ✅ Complete

With all three event-specific normalizers in place, a single routing layer was added so the rest of the system doesn't need to know which normalizer to call for a given event:

```mermaid
flowchart TD
    E[TelemetryEvent] --> R{event_type?}
    R -- trace --> NT1[normalize_trace]
    R -- log --> NT2[normalize_log]
    R -- metric --> NT3[normalize_metric]
    NT1 --> OUT[NormalizedTelemetry]
    NT2 --> OUT
    NT3 --> OUT
```

The service is intentionally a thin router — it contains no normalization logic of its own, only the decision of which normalizer to call — which keeps the architecture modular and makes it straightforward to add another telemetry type later.

```python
def normalize_event(event: TelemetryEvent) -> NormalizedTelemetry:
    """
    Normalize a telemetry event using the appropriate
    event-specific normalizer.
    """
    if event.event_type == "trace":
        return normalize_trace(event)
    if event.event_type == "log":
        return normalize_log(event)
    if event.event_type == "metric":
        return normalize_metric(event)
    raise ValueError(
        f"Unsupported telemetry event type: {event.event_type}"
    )
```

Callers now go through a single entry point, `normalize_event(event)`, rather than knowing about `normalize_trace`, `normalize_log`, and `normalize_metric` individually. Unsupported event types raise a clear error rather than failing silently.

```bash
pytest -q tests/test_trace_normalizer.py tests/test_log_normalizer.py tests/test_metric_normalizer.py tests/test_normalization_service.py tests/test_normalized_telemetry.py
```

**27 tests passed** — this confirmed that the normalized telemetry schema, trace normalization, log normalization, metric normalization, and the unified normalization service all work correctly together. This is the full normalization foundation, verified end to end:

```mermaid
flowchart TD
    E[TelemetryEvent] --> NE[normalize_event]
    NE --> T[normalize_trace]
    NE --> L[normalize_log]
    NE --> M[normalize_metric]
    T --> NT[NormalizedTelemetry]
    L --> NT
    M --> NT
    NT --> RCA[Future RCA Engine]
```

### Normalization Roadmap

```mermaid
flowchart TD
    RAW[Raw Telemetry] --> T[Trace Normalizer]
    RAW --> L[Log Normalizer]
    RAW --> M[Metric Normalizer]
    T --> NT[NormalizedTelemetry]
    L --> NT
    M --> NT
    NT --> SVC[Normalization Service / Pipeline]
    SVC --> TEST[Pipeline-Level Tests]
    TEST --> DONE[Final Verification & Documentation]
```

| Task | Status |
|---|---|
| Freeze normalization contract | ✅ Complete |
| Define normalized telemetry schema | ✅ Complete |
| Trace normalization | ✅ Complete |
| Log normalization | ✅ Complete |
| Metric normalization | ✅ Complete |
| Normalization service / pipeline | ✅ Complete |
| Pipeline-level normalization tests | ✅ Complete |
| Final verification & documentation closeout | ✅ Complete |

### Final Verification

```text
30 passed
```

The complete normalization test suite — common schema validation, trace normalization, log normalization, metric normalization, and the unified `normalize_event()` pipeline — passes together. Telemetry Normalization is fully complete:

```mermaid
flowchart TD
    ING[Telemetry Ingestion] --> EV[TelemetryEvent]
    EV --> NORM[Telemetry Normalization]
    NORM --> T[Trace]
    NORM --> L[Log]
    NORM --> M[Metric]
    T --> NT[NormalizedTelemetry]
    L --> NT
    M --> NT
    NT --> CORR[Telemetry Correlation]
    CORR --> RCA[RCA / Causal Analysis]
```

### Field Availability by Event Type

| Field | Trace | Log | Metric |
|---|---|---|---|
| `event_id` | Yes | Yes | Yes |
| `timestamp` | Yes | Yes | Yes |
| `service_name` | Yes | Yes | Yes |
| `operation_name` | Yes | No | No |
| `trace_id` | Yes | Yes | No |
| `span_id` | Yes | Yes | No |
| `parent_span_id` | Yes | No | No |
| `duration_ms` | Yes | No | No |
| `status` | Yes | No | No |
| `message` | No | Yes | No |
| `metric_name` | No | No | Yes |
| `metric_value` | No | No | Yes |
| `attributes` | Yes | Yes | Yes |

### Adding a New Telemetry Type

1. Extend the allowed `event_type` values.
2. Add any new fields to the common schema.
3. Write a dedicated normalizer with a type guard.
4. Register it in `normalize_event()`.
5. Add unit tests for valid, missing, and invalid values.
6. Run the full regression suite.

---

## Telemetry Correlation

**Status:** ✅ Complete

### Why Correlation Matters

A single incident can surface as several unrelated-looking telemetry events:

```text
10:00:01  Trace  → payment-service → process-payment → ERROR
10:00:01  Log    → payment-service → "Database timeout"
10:00:02  Metric → payment-service → CPU = 95%
```

These are three separate events, but they likely belong to the same incident. Normalization tells us what each event looks like; correlation tells us which events belong together.

```mermaid
flowchart TD
    T[Trace] -- related --> L[Log]
    T -- related --> M[Metric]
    L --> OUT[Correlated Events]
    M --> OUT
    OUT --> RCA[Future RCA Engine]
```

### Correlation Contract & Identifiers

Correlation is built on top of `NormalizedTelemetry`, using four of its fields as correlation identifiers:

| Identifier | Strength | Purpose |
|---|---|---|
| `trace_id` | 🟢 Strong | Same distributed request |
| `span_id` | 🟢 Strong | Same operation / span |
| `service_name` | 🟡 Medium | Same microservice |
| `timestamp` | 🟡 Medium | Events happened near each other |

`event_id` is used only to uniquely identify an event — it never establishes correlation on its own.

### Correlation Rules

Each pair of events is scored against a fixed set of rules rather than treated as a simple match/no-match:

| Match | Strength |
|---|---|
| Same `trace_id` + same `span_id` | `VERY_STRONG` |
| Same `trace_id` | `STRONG` |
| Same `service_name` + within 5 seconds | `MEDIUM` |
| No matching rule | No correlation |

Giving correlations a strength — rather than a boolean — matters because later causal analysis can weight stronger relationships more heavily than weaker ones.

Every match produces a `CorrelationResult` describing the relationship rather than modifying either event:

```text
Event A ──────── correlation ──────── Event B
                     │
                     ├─ type
                     ├─ strength
                     └─ reason
```

### Trace–Log Correlation

The first and strongest practical rule: a trace and a log are correlated when they share the same `trace_id`.

```text
Trace:  trace_id = abc123, service = payment-service, operation = process-payment, status = ERROR
Log:    trace_id = abc123, service = payment-service, message = "Database connection timeout"
```

These two events are correlated because they belong to the same trace. Test coverage includes: matching `trace_id` → `STRONG`; differing `trace_id` → no correlation; missing `trace_id` → no trace-ID correlation.

### Trace–Metric Correlation

A metric doesn't carry a `trace_id`, so trace–metric correlation instead uses the service + time rule:

```text
trace.service_name == metric.service_name
AND
|trace.timestamp - metric.timestamp| <= 5 seconds
```

```text
Trace:   service = payment-service, time = 10:00:01
Metric:  service = payment-service, time = 10:00:04, CPU = 95%
```

A 3-second gap on the same service → `MEDIUM` correlation. Events on different services, or more than 5 seconds apart, are not correlated by this rule. No schema changes were needed — `service_name`, `timestamp`, and `event_id` on `NormalizedTelemetry` are sufficient.

### Time / Service-Based Correlation

The service + time rule was generalized into a single reusable function rather than being specific to trace–metric pairs:

```mermaid
flowchart TD
    A[Event A] --> C{Same service_name?}
    C -- No --> N[No correlation]
    C -- Yes --> D{"Within 5 seconds?"}
    D -- No --> N
    D -- Yes --> R["MEDIUM correlation"]
```

This single function now covers trace↔log, trace↔metric, log↔metric, and metric↔metric pairs — anywhere two events share a service and occur within 5 seconds of each other.

### Unified Correlation Service / Pipeline

With trace–log, trace–metric, and generic service/time correlation implemented separately, a single entry point was added on top of them:

```python
def correlate_events(
    events: list[NormalizedTelemetry],
) -> list[CorrelationResult]:
    ...
```

It takes a list of normalized telemetry events and returns every valid correlation among them, applying the rules in order of strength:

| Situation | Rule | Strength |
|---|---|---|
| Trace + Log, same `trace_id` | Trace-ID match | `STRONG` |
| Trace + Metric | Same service + ≤ 5 sec | `MEDIUM` |
| Any compatible events | Same service + ≤ 5 sec | `MEDIUM` |

The service never modifies the telemetry events it's given — it only produces relationships between them:

```mermaid
flowchart TD
    IN["NormalizedTelemetry[]"] --> SVC[Correlation Service]
    SVC --> TL["Trace ↔ Log"]
    SVC --> TM["Trace ↔ Metric"]
    SVC --> ST["Service + Time"]
    TL --> OUT["CorrelationResult[]"]
    TM --> OUT
    ST --> OUT
```

### Correlation Roadmap

| Task | Status |
|---|---|
| Inspect normalized telemetry and freeze correlation contract | ✅ Complete |
| Define correlation identifiers and matching rules | ✅ Complete |
| Trace–log correlation | ✅ Complete |
| Trace–metric correlation | ✅ Complete |
| Time / service-based correlation | ✅ Complete |
| Unified correlation service / pipeline | ✅ Complete |
| Correlation tests, final verification & documentation closeout | ✅ Complete |

### Final Verification

```text
23 passed
```

This confirmed trace–log correlation via `trace_id` (and the stronger `trace_id` + `span_id` match), trace–metric correlation via service and time proximity, the generic service/time rule, and the unified correlation service all work correctly together.

### Worked Examples

| Event A | Event B | Result | Reason |
|---|---|---|---|
| Trace `abc123`, span `s1` | Log `abc123`, span `s1` | `VERY_STRONG` | Same trace and span |
| Trace `abc123`, span `s1` | Log `abc123`, span `s2` | `STRONG` | Same trace |
| Trace on `payment-service` at 10:00:01 | Metric on `payment-service` at 10:00:04 | `MEDIUM` | Same service, 3 seconds apart |
| Trace on `payment-service` at 10:00:01 | Metric on `payment-service` at 10:00:12 | None | More than 5 seconds apart |
| Log on `order-service` | Metric on `payment-service` | None | Different services and no shared trace |

### Interpreting Strength

- A strong identifier match shows that events belong to the same request or operation.
- A time and service match shows only that events happened close together.
- Neither result alone proves that one event caused another.

---

## Service Topology + Neo4j

**Status:** ✅ Complete

Transforms relationships observed in normalized telemetry into a persistent service dependency graph in Neo4j. The topology layer provides the structural context required by later RCA, Graph RAG, blast-radius analysis, and dashboard visualization.

### Why Service Topology Matters

Distributed systems contain multiple services that communicate with each other:

```mermaid
flowchart TD
    U[User] --> G[API Gateway]
    G --> O[Order Service]
    O --> P[Payment Service]
    P --> D[(Database)]
```

When an incident occurs, knowing that a service is failing is not enough. TraceRCA must also understand which services depend on it, which services it depends on, how failures can propagate, and which services may be affected by an incident. The service topology provides this structural context.

### Topology Architecture

```mermaid
flowchart TD
    NT[Normalized Telemetry] --> TB[Topology Builder]
    TB --> SN[Service Nodes]
    TB --> DE[Dependency Edges]
    SN --> N4J[(Neo4j)]
    DE --> N4J
    N4J --> TQ[Topology Query]
    TQ --> TR[TopologyResponse]
    TR --> API[Future FastAPI Endpoint]
    API --> DASH[Future Next.js Dashboard]
```

The topology layer sits between normalized telemetry and the future RCA / dashboard layers.

### Topology Contract

Two primary graph entities were defined.

**Service Node** — every unique service becomes a node:

```text
Service
├── service_name
├── first_seen
├── last_seen
└── attributes
```

**Dependency Edge** — a relationship between two services:

```text
Source Service
      │
      │ DEPENDS_ON
      ▼
Target Service
```

Dependencies are derived from parent/child service relationships observed within a trace, not from events simply occurring near each other in time:

```text
Trace
│
├── api-gateway   (parent span)
│
└── payment-service (child span)
```

becomes:

```text
api-gateway
      │
      ▼
payment-service
```

This is represented in Neo4j as:

```text
(:Service)-[:DEPENDS_ON]->(:Service)
```

### Topology Construction Rules

| Situation | Result |
|---|---|
| Same service observed repeatedly | Reuse the same `Service` node |
| Different services connected through a valid trace/span relationship | Create a dependency edge |
| Same dependency observed repeatedly | Reuse/update the existing edge |
| Same service as source and target | Reject self-dependency |
| Services only close in time | Do not create a dependency |
| Insufficient relationship information | Do not invent a dependency |

A particularly important design rule: **TraceRCA must not infer a service dependency merely because two services generated telemetry near each other in time.** Topology dependencies require structural evidence from the trace/span relationship.

### Topology Schemas

Two Pydantic models represent the topology.

**`ServiceNode`**

```python
ServiceNode(
    service_name="payment-service",
    first_seen=...,
    last_seen=...,
)
```

Validation ensures `service_name` is not empty, whitespace-only names are rejected, and service names have a maximum length of 255 characters.

**`DependencyEdge`**

```python
DependencyEdge(
    source_service="api-gateway",
    target_service="payment-service",
    first_seen=...,
    last_seen=...,
)
```

Validation ensures the source and target services are each valid, and that source and target cannot be the same service (no `payment-service → payment-service` self-dependency).

**`TopologyResponse`**

```python
TopologyResponse(
    services=[...],
    dependencies=[...],
)
```

`ServiceNode` maps onto a Neo4j node and `DependencyEdge` onto a Neo4j relationship, which is why they are kept as separate models. `TopologyResponse` gives downstream consumers a single representation of the complete service graph.

### Neo4j Infrastructure

Neo4j was added as the graph database for the service topology, running in a Docker container named `tracerca-neo4j`:

| Interface | Address |
|---|---|
| Browser | `localhost:7474` |
| Bolt | `localhost:7687` |

The Neo4j data directory uses a persistent Docker volume, so stopping the container does not remove the stored graph data. Connectivity was verified using the Neo4j Browser and a Bolt connection.

### Neo4j Connection Layer

A dedicated asynchronous Neo4j connection layer was implemented at `backend/app/db/neo4j.py`, using the official Neo4j Python driver to provide asynchronous driver creation, connectivity verification, and connection cleanup.

Configuration lives in `backend/app/core/config.py` and is supplied through environment variables rather than hard-coded credentials. The local `.env` file stays ignored by Git so credentials are never committed to the repository.

### Service-Node Creation / Upsert

Implemented in `backend/app/telemetry/topology_service.py` using Neo4j `MERGE` for idempotent service creation:

```cypher
MERGE (s:Service {
    service_name: $service_name
})
```

If a service doesn't exist, a new node is created:

```text
(:Service {
    service_name: "payment-service",
    first_seen: ...,
    last_seen: ...
})
```

If it already exists, the existing node is reused: `first_seen` is preserved as the earliest observation and `last_seen` is updated to the latest one — so repeated observations never create duplicate service nodes.

### Dependency-Edge Creation / Upsert

Dependency relationships are represented as `(:Service)-[:DEPENDS_ON]->(:Service)` and also use Neo4j `MERGE`:

```text
api-gateway
     │
     │ DEPENDS_ON
     ▼
payment-service
```

The relationship stores `first_seen` and `last_seen`. Repeated observations of the same source and target update the existing relationship rather than creating duplicate edges, and both service nodes must already exist before a dependency relationship is created between them.

```bash
pytest -q tests/test_topology_service.py
```

**1 passed** — confirms Neo4j actually creates a `test-api-service → DEPENDS_ON → test-database-service` relationship, i.e. TraceRCA can create two `Service` nodes, create a `DEPENDS_ON` relationship between them, store `first_seen`/`last_seen`, and use `MERGE` to prevent duplicate dependency edges against a real Neo4j database.

### Topology Construction Pipeline

Implemented in `backend/app/telemetry/topology_builder.py`, which accepts `NormalizedTelemetry` and builds the graph from it:

```mermaid
flowchart TD
    NT[NormalizedTelemetry] --> SN[service_name]
    SN --> N[ServiceNode]
    N --> N4[Neo4j Service]
```

Trace parent/child relationships are also converted into service dependencies:

```text
Parent Span
api-gateway
     ↓
Child Span
payment-service
```

becomes:

```text
api-gateway
     │
     │ DEPENDS_ON
     ▼
payment-service
```

The builder does **not** create a dependency when either service name is missing, the events are not trace events, or both spans belong to the same service — ensuring topology relationships are based on meaningful trace structure rather than simple temporal proximity.

### Topology Query / Retrieval

`get_topology()` retrieves two categories of information from Neo4j:

| Category | Fields |
|---|---|
| Services | `service_name`, `first_seen`, `last_seen` |
| Dependencies | `source_service`, `target_service`, `first_seen`, `last_seen` |

```cypher
MATCH (s:Service)
RETURN s.service_name, s.first_seen, s.last_seen
```

```cypher
MATCH (source:Service)-[d:DEPENDS_ON]->(target:Service)
RETURN source.service_name, target.service_name, d.first_seen, d.last_seen
```

The result is returned as a `TopologyResponse`:

```json
{
  "services": [
    { "service_name": "payment-service", "first_seen": "...", "last_seen": "..." }
  ],
  "dependencies": [
    { "source_service": "payment-service", "target_service": "order-service", "first_seen": "...", "last_seen": "..." }
  ]
}
```

This creates a clean boundary between the Neo4j graph representation and future API/dashboard consumers.

### Dashboard Integration Direction

The topology retrieval structure was intentionally designed for the future TraceRCA dashboard:

```mermaid
flowchart LR
    N4J[(Neo4j)] --> GT[get_topology]
    GT --> TR[TopologyResponse]
    TR --> API[FastAPI]
    API --> DASH[Next.js Dashboard]
    DASH --> VIZ[Graph Visualization]
```

The dashboard will eventually visualize chains such as `Frontend → API → Order Service → Payment Service → Database` without the frontend needing to understand Neo4j or Cypher.

### Topology Testing & Verification

Dedicated topology tests were added:

- `tests/test_topology.py`
- `tests/test_topology_service.py`

Coverage includes: `ServiceNode` creation and validation, `DependencyEdge` creation and self-dependency validation, Neo4j service-node upsert, Neo4j dependency-edge upsert, topology construction, topology retrieval, and complete topology integration.

```bash
pytest -q tests/test_topology.py tests/test_topology_service.py
```

**11 tests passed.**

A full regression run was then executed across the entire project:

```bash
pytest -q
```

**92 passed, 6 warnings** — confirming the new Neo4j/topology functionality did not break existing telemetry ingestion, normalization, correlation, or other project functionality. The warnings were dependency deprecation warnings, not test failures.

```mermaid
flowchart TD
    OT[OpenTelemetry] --> ING[Telemetry Ingestion]
    ING --> NORM[Normalization]
    NORM --> CORR[Correlation]
    CORR --> TB[Topology Builder]
    TB --> SN[Service Nodes]
    TB --> DE[Dependency Edges]
    SN --> N4J[(Neo4j)]
    DE --> N4J
    N4J --> TR[TopologyResponse]
    TR --> RCA[Future RCA Engine]
    TR --> DASH[Future Dashboard]
```

Service topology completes the structural foundation required by the later RCA and Graph RAG layers.

### Topology Roadmap

| Task | Status |
|---|---|
| Inspect correlation output and define topology contract | ✅ Complete |
| Define service-node and dependency-edge schemas | ✅ Complete |
| Set up Neo4j infrastructure | ✅ Complete |
| Configure Neo4j connection layer | ✅ Complete |
| Implement service-node creation/upsert | ✅ Complete |
| Implement dependency-edge creation/upsert | ✅ Complete |
| Build topology construction service/pipeline | ✅ Complete |
| Add topology query/retrieval | ✅ Complete |
| Add topology tests + integration verification | ✅ Complete |
| Final verification + documentation closeout | ✅ Complete |

### Useful Cypher Queries (Illustrative)

Services that a given service depends on:

```cypher
MATCH (s:Service {service_name: "order-service"})-[:DEPENDS_ON]->(t:Service)
RETURN t.service_name
```

Services that depend on a given service:

```cypher
MATCH (s:Service)-[:DEPENDS_ON]->(t:Service {service_name: "payment-service"})
RETURN s.service_name
```

Dependency paths up to two hops:

```cypher
MATCH path = (s:Service {service_name: "api-gateway"})-[:DEPENDS_ON*1..2]->(t:Service)
RETURN path
```

### Reading Edge Direction

`A -[:DEPENDS_ON]-> B` means A depends on B. If B fails, A may be affected. This is *potential* impact and needs telemetry evidence before it is treated as observed impact.

---

## Basic Anomaly Detection

**Status:** ✅ Complete

Completes the final layer of the Part 1 Observability Foundation by detecting abnormal behavior across latency, error rates, and telemetry metrics.

### Anomaly Detection Objective

The anomaly detection layer compares observed telemetry behavior against an expected baseline:

```text
Observed Telemetry
        ↓
Expected Baseline
        ↓
Deviation Calculation
        ↓
Threshold Evaluation
        ↓
Anomaly
```

An anomaly is defined as a telemetry observation whose behavior significantly deviates from the expected behavior of a service. The initial implementation deliberately uses simple, explainable threshold-based detection rather than machine-learning-based anomaly detection — this keeps the system explainable, which matters later when anomaly detection feeds into RCA:

```mermaid
flowchart TD
    OB[Observed behavior] --> CMP[Compare with baseline]
    CMP --> DEV[Calculate deviation]
    DEV --> THR[Apply threshold]
    THR --> Q{Anomaly?}
    Q -- Yes --> A[Anomaly]
    Q -- No --> N[Normal]
```

Three anomaly types are detected:

| Anomaly | Example |
|---|---|
| Latency anomaly | A service normally responds in 100 ms but suddenly takes 900 ms |
| Error-rate anomaly | A service normally has 1% errors but suddenly reaches 30% |
| Metric anomaly | CPU normally stays around 40% but suddenly reaches 95% |

### Anomaly Contract

Every detected anomaly contains:

| Field | Purpose |
|---|---|
| `anomaly_id` | Unique anomaly identifier |
| `service_name` | Service where the anomaly occurred |
| `anomaly_type` | `LATENCY`, `ERROR_RATE`, or `METRIC` |
| `timestamp` | Time of the detected anomaly |
| `observed_value` | Actual observed value |
| `expected_value` | Expected baseline value |
| `severity` | `LOW`, `MEDIUM`, or `HIGH` |
| `description` | Human-readable explanation |

### Latency Anomaly Detection

Latency anomalies compare observed trace duration against an expected latency baseline:

```text
deviation = |observed - expected| / expected
```

| Deviation | Severity |
|---|---|
| < 50% | Normal |
| 50% – <100% | LOW |
| 100% – <200% | MEDIUM |
| ≥ 200% | HIGH |

```text
Expected = 100 ms, Observed = 180 ms, Deviation = 80%   → LOW
Expected = 100 ms, Observed = 250 ms, Deviation = 150%  → MEDIUM
Expected = 100 ms, Observed = 350 ms, Deviation = 250%  → HIGH
```

Invalid values such as a zero expected latency (which would require dividing by zero) or a negative observed latency are rejected.

### Error-Rate Anomaly Detection

Error-rate anomalies compare the observed error rate against the expected error-rate baseline, using percentage-point deviation rather than relative deviation:

```text
deviation = |observed_error_rate - expected_error_rate|
```

| Deviation | Severity |
|---|---|
| < 5 percentage points | Normal |
| 5 – <10 | LOW |
| 10 – <20 | MEDIUM |
| ≥ 20 | HIGH |

```text
Expected error rate = 2%, Observed = 15%  → deviation = 13 points → MEDIUM
Expected error rate = 2%, Observed = 4%   → deviation = 2 points  → Normal
```

Observed and expected error rates must be between 0 and 100.

### Metric Anomaly Detection

Metric anomalies use relative deviation from an expected baseline and apply to numeric metrics such as CPU utilization, memory usage, request counts, and similar telemetry values:

```text
deviation = |observed - expected| / |expected|
```

| Deviation | Severity |
|---|---|
| < 50% | Normal |
| 50% – <100% | LOW |
| 100% – <200% | MEDIUM |
| ≥ 200% | HIGH |

```text
Expected CPU = 40, Observed CPU = 100, Deviation = 150% → MEDIUM
```

A zero expected metric value is rejected, since relative deviation cannot be calculated against it.

### Unified Anomaly Detection Service

The three detectors are exposed through a single service:

```mermaid
flowchart TD
    NT[Normalized Telemetry] --> SVC[AnomalyDetectionService]
    SVC --> LD[Latency Detector]
    SVC --> ED[Error-Rate Detector]
    SVC --> MD[Metric Detector]
    LD --> A[Anomaly]
    ED --> A
    MD --> A
```

This gives the anomaly-detection layer one consistent entry point and prepares its output for the later RCA pipeline. It was implemented alongside the three detectors in:

```text
backend/app/telemetry/
├── anomaly.py
├── anomaly_detector.py
└── anomaly_service.py
```

### Anomaly Detection Testing & Verification

```bash
pytest -q tests/test_anomaly_detection.py
```

**19 tests passed**, covering: normal latency behavior; low, medium, and high latency anomalies; invalid latency values; normal error-rate behavior; low, medium, and high error-rate anomalies; invalid error-rate values; normal metric behavior; low, medium, and high metric anomalies; invalid metric values; and the unified anomaly detection service.

A full regression run was then executed across the entire project:

```bash
pytest -q
```

**111 passed, 6 warnings** — the warnings are dependency/deprecation warnings and did not cause test failures.

### Part 1 Final Output

With anomaly detection complete, the Part 1 observability pipeline is:

```mermaid
flowchart TD
    OT[OpenTelemetry] --> ING[Telemetry Ingestion]
    ING --> NORM[Telemetry Normalization]
    NORM --> CORR[Telemetry Correlation]
    CORR --> TOPO[Service Topology]
    TOPO --> N4J[(Neo4j)]
    N4J --> ANOM[Anomaly Detection]
    ANOM --> EV[Anomaly Evidence]
```

Part 1 now provides the structured observability foundation required by the AI Root Cause Intelligence layer in Part 2.

### Anomaly Detection Roadmap

| Task | Status |
|---|---|
| Inspect topology output and freeze anomaly contract | ✅ Complete |
| Define anomaly schema | ✅ Complete |
| Implement latency anomaly detection | ✅ Complete |
| Implement error-rate anomaly detection | ✅ Complete |
| Implement metric anomaly detection | ✅ Complete |
| Build unified anomaly detection service | ✅ Complete |
| Add anomaly detection tests | ✅ Complete |
| Final verification & documentation closeout | ✅ Complete |

### Additional Worked Examples

| Type | Expected | Observed | Deviation | Result |
|---|---|---|---|---|
| Latency | 200 ms | 260 ms | 30% | Normal |
| Latency | 200 ms | 300 ms | 50% | LOW |
| Latency | 200 ms | 400 ms | 100% | MEDIUM |
| Latency | 200 ms | 600 ms | 200% | HIGH |
| Error rate | 1% | 6% | 5 points | LOW |
| Error rate | 1% | 11% | 10 points | MEDIUM |
| Error rate | 1% | 21% | 20 points | HIGH |
| Metric | 50 | 60 | 20% | Normal |
| Metric | 50 | 150 | 200% | HIGH |

### Strengths and Limits of Threshold Detection

- **Strengths:** simple, predictable, easy to explain, and easy to test.
- **Limits:** depends on a good baseline and does not learn seasonal or daily patterns.
- **Note:** latency and metric formulas use an absolute difference, so a large drop can also be flagged.

---

## Dashboard

**Status:** 🔄 In progress

With Part 1's observability foundation complete, a dashboard is being added so the ingested, normalized, correlated, topology, and anomaly data can actually be seen and explored. The dashboard reuses Part 1's existing services rather than duplicating their logic or introducing fake data.

### Dashboard Data Flow & Architecture

```mermaid
flowchart TD
    T[Test Microservices] --> OT[OpenTelemetry]
    OT --> P1["TraceRCA Part 1 (Ingestion → Normalization → Correlation → Topology → Anomaly Detection)"]
    P1 --> PG[(PostgreSQL / Redis)]
    P1 --> N4J[(Neo4j)]
    PG --> API[FastAPI Dashboard APIs]
    N4J --> API
    API --> UI[Next.js Dashboard]
```

A firm rule governs this flow: the Next.js frontend never talks directly to PostgreSQL, Redis, or Neo4j. Everything goes through FastAPI:

```mermaid
flowchart LR
    UI[Next.js] --> API[FastAPI]
    API --> SVC[TraceRCA Data Layer]
    SVC --> DB[(PostgreSQL / Redis / Neo4j)]
```

### Architecture Layers

| Layer | Responsibility |
|---|---|
| **Presentation** — Next.js | Dashboard, Traces, Logs, Metrics, Topology, Anomalies, Service pages |
| **API** — FastAPI | Dashboard endpoints, request validation, response schemas |
| **TraceRCA Services** | Telemetry, normalization, correlation, topology, anomaly detection (all from Part 1) |
| **Data** | PostgreSQL, Redis, Neo4j |

```mermaid
flowchart TD
    UI[Next.js] --> RTR[Dashboard API Router]
    RTR --> SVC[Dashboard Service]
    SVC --> PG[(PostgreSQL)]
    SVC --> N4J[(Neo4j)]
    SVC --> ANOM[M9 Anomaly Results]
```

### Design Principles

- The frontend never accesses PostgreSQL, Redis, or Neo4j directly — only through FastAPI.
- The dashboard does not duplicate or change Part 1 logic; it adds a thin **Dashboard Router** and **Dashboard Service** on top of it.
- No endpoint returns hard-coded or fake data — each one is mapped to a real, existing Part 1 source before it's built.
- A query/repository layer for dashboard-style reads didn't previously exist (ingestion and normalization only wrote and transformed `TelemetryEvent`, never queried it back), so a small read-only dashboard service layer was introduced rather than placing SQL queries directly in the API routes.

### Storage Responsibilities

| Storage | Dashboard responsibility |
|---|---|
| PostgreSQL | Persistent telemetry/event information |
| Redis | Fast/temporary data and caching where already used |
| Neo4j | Service topology and dependency relationships |

The dashboard does not introduce another database.

### Dashboard Sections → Data Source

| Dashboard section | Source |
|---|---|
| Overview statistics | TraceRCA backend/storage (aggregated) |
| Traces | Normalized trace telemetry |
| Logs | Normalized log telemetry |
| Metrics | Normalized metric telemetry |
| Topology | Topology service → Neo4j |
| Anomalies | Anomaly detection output |
| Service details | Combination of existing telemetry, topology, and anomaly data |
| Trace details | Trace/span data |
| Root Cause | Part 2 — placeholder |
| Auto-Healing | Part 3 — placeholder |

### Dashboard API Contracts

| Endpoint | Purpose | Real source |
|---|---|---|
| `GET /dashboard/overview` | Overall system summary | PostgreSQL + topology + anomaly results |
| `GET /dashboard/services` | List monitored services | PostgreSQL / topology |
| `GET /dashboard/topology` | Service dependency graph | Neo4j / `TopologyService` |
| `GET /dashboard/traces` | Trace events | `TelemetryEvent` |
| `GET /dashboard/logs` | Log events | `TelemetryEvent` |
| `GET /dashboard/metrics` | Metric events | `TelemetryEvent` |
| `GET /dashboard/anomalies` | Detected anomalies | Anomaly detection output |
| `GET /dashboard/services/{service_name}` | Service investigation | Combined existing data |

Representative response shapes:

```json
// GET /dashboard/traces
{
  "items": [
    {
      "trace_id": "...", "span_id": "...", "parent_span_id": "...",
      "service_name": "...", "operation_name": "...", "timestamp": "...",
      "duration_ms": 120.5, "status": "OK"
    }
  ]
}
```

```json
// GET /dashboard/logs
{
  "items": [
    { "timestamp": "...", "service_name": "...", "message": "...", "trace_id": "...", "span_id": "..." }
  ]
}
```

```json
// GET /dashboard/metrics
{
  "items": [
    { "timestamp": "...", "service_name": "...", "metric_name": "...", "metric_value": 42.5 }
  ]
}
```

```json
// GET /dashboard/anomalies
{
  "items": [
    {
      "anomaly_id": "...", "service_name": "payment-service", "anomaly_type": "LATENCY",
      "timestamp": "...", "observed_value": 800, "expected_value": 100,
      "severity": "HIGH", "description": "..."
    }
  ]
}
```

`/dashboard/topology` reuses the existing `TopologyResponse` (`services` + `dependencies`) rather than inventing a second topology structure. A few deliberate omissions and open items from this contract:

- `/dashboard/logs` does not include a `level` field, since the current log schema doesn't guarantee one.
- The retrieval/persistence mechanism behind `/dashboard/anomalies` isn't finalized yet — anomaly detection exists but isn't currently wired into an application flow that persists its results, so this is marked as an open item for end-to-end integration rather than papered over with a fake table.
- Telemetry endpoints are planned to eventually support `service_name`, `start_time`, `end_time`, `limit`, and `offset` query parameters (e.g. `GET /dashboard/traces?service_name=payment-service`), added once the basic real-data endpoints are in place.

### Frontend Structure

```text
Next.js
│
├── App Layout
│   ├── Sidebar
│   ├── Topbar
│   └── Main Content
│
├── Dashboard
├── Traces
├── Logs
├── Metrics
├── Topology
├── Anomalies
├── Root Cause
├── Auto-Healing
├── Alerts
└── Settings
```

### Demo Microservice

A small demo microservice generates synthetic traces, logs, and metrics (including parent-child span relationships) against the Telemetry Ingestion API, so the dashboard — topology in particular — can be verified against real, flowing telemetry rather than fixtures.

```bash
cd demo-microservice
.\.venv\Scripts\Activate.ps1
uvicorn main:app --reload --port 8001
```

### Dashboard Roadmap

| Task | Status |
|---|---|
| Freeze dashboard requirements | ✅ Complete |
| Define dashboard architecture | ✅ Complete |
| Define API contracts | ✅ Complete |
| Define frontend pages/components | ✅ Complete |
| Dashboard backend APIs | 🔄 In progress — topology endpoint verified end to end |
| Next.js dashboard | 🔄 In progress — topology view verified |
| Test microservices | ✅ Complete — demo microservice producing synthetic telemetry |
| End-to-end integration | 🔄 In progress — topology verified; full pipeline not yet verified |
| Dashboard polish | ⏳ Planned |

### Suggested Investigation Walkthrough

1. Open the overview and check backend, PostgreSQL, and Neo4j status.
2. Review services and identify unusual error counts or durations.
3. Open the topology view and note the dependencies of the suspect service.
4. Submit an investigation for the relevant time window on the incidents page.
5. Read evidence status and limitations before reading candidates.
6. Check supporting and contradictory evidence for each candidate.
7. Treat the result as a hypothesis and verify it independently.

---

## Part 1 Final Verification

**Status:** ✅ Complete

All of Part 1's observability layers — telemetry ingestion, normalization, correlation, service topology, and basic anomaly detection — are implemented and verified together.

### Final Test Results

| Verification | Result |
|---|---|
| Complete project test suite | 112 passed |
| Focused ingestion and topology tests | 18 passed |
| Dashboard topology integration | Verified visually |
| Neo4j service and dependency graph | Verified |
| Repeated service-node upsert regression test | Passed |

### Verified Dashboard Topology

The dashboard successfully displays three services — `api-gateway`, `demo-payment-service`, `payment-service` — and two observed dependencies: `api-gateway → demo-payment-service` and `api-gateway → payment-service`. The dependency between `api-gateway` and `demo-payment-service` was verified using synthetic parent-child trace spans submitted by the demo microservice.

### Verified Data Flow

```mermaid
flowchart TD
    DM[Demo Microservice] --> ST[Synthetic Traces, Logs, Metrics]
    ST --> ING[Telemetry Ingestion API]
    ING --> PG[(PostgreSQL Persistence)]
    PG --> NORM[Telemetry Normalization]
    NORM --> TOPO[Service Topology Construction]
    TOPO --> N4J[(Neo4j Service Dependency Graph)]
    N4J --> API[FastAPI Dashboard Endpoint]
    API --> UI[Next.js Dashboard]
```

### Known Limitations

- The demo microservice currently generates synthetic parent-child span relationships. Automatic distributed tracing across real HTTP calls between independently running services has not yet been fully verified.
- The topology verification confirms dependency discovery and visualization; it does not establish that the complete root-cause analysis pipeline works end to end.
- Basic anomaly detection is implemented, but its integration into a complete incident investigation workflow remains future work.
- Graph RAG, advanced causal inference, evidence-based root-cause analysis, and blast-radius analysis belong to Part 2.
- Remediation recommendations, controlled auto-healing, and production hardening belong to Part 3.

### Next Development Phase

**Part 2 — AI Root Cause Intelligence**

The next phase builds on the completed observability foundation to connect correlated telemetry, service dependencies, temporal evidence, and causal inference into an explainable root-cause analysis workflow.

---

## Project Structure

```text
TraceRCA-AI/
├── backend/
│   ├── __init__.py
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── api/
│   │   │   └── routes/
│   │   │       └── health.py
│   │   ├── cache/
│   │   │   ├── dependencies.py
│   │   │   └── redis_client.py
│   │   ├── core/
│   │   │   └── config.py
│   │   ├── dashboard/
│   │   │   ├── router.py
│   │   │   └── service.py
│   │   ├── db/
│   │   │   ├── base.py
│   │   │   ├── database.py
│   │   │   ├── models.py
│   │   │   └── neo4j.py
│   │   └── telemetry/
│   │       ├── models.py
│   │       ├── tracing.py
│   │       ├── schemas.py
│   │       ├── service.py
│   │       ├── normalized.py
│   │       ├── normalizers.py
│   │       ├── correlation.py
│   │       ├── correlation_service.py
│   │       ├── topology.py
│   │       ├── topology_service.py
│   │       ├── topology_builder.py
│   │       ├── anomaly.py
│   │       ├── anomaly_detector.py
│   │       └── anomaly_service.py
│   └── alembic/
│       ├── env.py
│       └── versions/
├── demo-microservice/
│   └── main.py
├── frontend/              # Next.js dashboard (Dashboard, Traces, Logs,
│                           # Metrics, Topology, Anomalies, Root Cause,
│                           # Auto-Healing, Alerts, Settings)
├── tests/
│   ├── test_health.py
│   ├── test_database_connection.py
│   ├── test_redis.py
│   ├── test_tracing.py
│   ├── test_telemetry_models.py
│   ├── test_ingestion_service.py
│   ├── test_telemetry_api.py
│   ├── test_telemetry_integration.py
│   ├── test_normalized_telemetry.py
│   ├── test_trace_normalizer.py
│   ├── test_log_normalizer.py
│   ├── test_metric_normalizer.py
│   ├── test_normalization_service.py
│   ├── test_correlation.py
│   ├── test_topology.py
│   ├── test_topology_service.py
│   └── test_anomaly_detection.py
├── docs/
├── scripts/
├── .env.example
├── .gitignore
├── alembic.ini
├── pyproject.toml
├── requirements.txt
└── README.md
```

---

## Getting Started

> **Prerequisites:** Python, PostgreSQL, Redis, Docker (for Neo4j).

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment variables
cp .env.example .env

# 3. Apply database migrations
alembic upgrade head

# 4. Start Neo4j (service topology)
docker start tracerca-neo4j
# Browser: http://localhost:7474   Bolt: localhost:7687

# 5. Run the API
uvicorn backend.app.main:app --reload
```

### Running the Demo Microservice (optional)

To exercise the dashboard with real, flowing telemetry instead of fixtures, run the demo microservice in a second terminal:

```powershell
cd demo-microservice
.\.venv\Scripts\Activate.ps1
uvicorn main:app --reload --port 8001
```

### Troubleshooting (Windows)

If `docker` commands aren't recognized in PowerShell, add Docker to the `PATH` for the current session:

```powershell
$env:Path += ";C:\Program Files\Docker\Docker\resources\bin"
```

### Setup Verification Checklist

- [ ] Dependencies installed without errors.
- [ ] `.env` created from `.env.example` and kept out of Git.
- [ ] PostgreSQL and Redis are running.
- [ ] Migrations applied with `alembic upgrade head`.
- [ ] Neo4j container is running and reachable on ports `7474` and `7687`.
- [ ] API starts with `uvicorn`.
- [ ] Interactive API docs open at `http://localhost:8000/docs` (FastAPI default, unless disabled).
- [ ] `pytest -q` completes.

### Common Problems

| Problem | What to check |
|---|---|
| Database connection error | Database URL in `.env` and PostgreSQL service |
| Neo4j connection error | Container status and credentials |
| `docker` not recognized | `PATH` setting shown below |
| Port already in use | Stop the other process or choose another port |
| RCA job stays `QUEUED` | Confirm the standalone RCA worker is running |

---

## Testing

```bash
# Run the full test suite
pytest -q

# Run the telemetry ingestion tests
pytest -q tests/test_ingestion_service.py tests/test_telemetry_api.py

# Run the OpenTelemetry integration test
pytest -q tests/test_ingestion_service.py tests/test_telemetry_integration.py

# Run the normalization tests
pytest -q tests/test_normalized_telemetry.py tests/test_trace_normalizer.py tests/test_log_normalizer.py tests/test_metric_normalizer.py tests/test_normalization_service.py

# Run the correlation tests
pytest -q tests/test_correlation.py

# Run the topology tests
pytest -q tests/test_topology.py tests/test_topology_service.py

# Run the anomaly detection tests
pytest -q tests/test_anomaly_detection.py
```


Component	File	Status
Anomaly data model	anomaly.py	Inspected
Anomaly detection rules	anomaly_detector.py	Inspected
Anomaly detection service	anomaly_service.py	Inspected
Telemetry correlation service	correlation_service.py	Inspected
Correlation rules	correlation.py	Inspected
Telemetry API	api/routes/telemetry.py	Inspected
Request schemas	schemas.py	Inspected
Telemetry normalization	normalizers.py	Inspected
Normalized telemetry model	normalized.py	Not yet inspected
Database models and remaining service contracts	Relevant files	Still to verify
No code changes have been made during these inspections.
2. Proposed Part 2 milestone breakdown
I recommend 5 milestones, M10–M14, with approximately 25 implementation steps. This is our proposed plan; we will finalize the individual steps after inspecting the remaining code.
M10

Incident Context and Evidence
Next milestone
Purpose: turn related telemetry into a structured incident investigation.
- [ ] 10.1 Inspect normalized telemetry and database contracts.
- [ ] 10.2 Define an incident context model.
- [ ] 10.3 Gather related traces, logs, metrics and anomalies.
- [ ] 10.4 Associate relevant service dependencies.
- [ ] 10.5 Build an evidence collection service.
- [ ] 10.6 Test missing, incomplete and unrelated evidence.
Deliverable: a structured incident context with traceable supporting evidence.



M11

Temporal Causal Inference
Purpose: identify which events are plausible causes rather than merely correlated.
- [ ] 11.1 Define temporal event relationships.
- [ ] 11.2 Analyze event ordering and time windows.
- [ ] 11.3 Evaluate anomalies across dependent services.
- [ ] 11.4 Rank candidate causes using explicit evidence.
- [ ] 11.5 Handle missing data and ambiguous timelines.
- [ ] 11.6 Test against known injected failures.
Deliverable: ranked candidate causes with explanations and evidence. These are hypotheses, not proof of causation.



M12

Graph RAG and Evidence Retrieval
Purpose: retrieve relevant service topology and telemetry evidence for an investigation.
- [ ] 12.1 Inspect existing Neo4j topology capabilities.
- [ ] 12.2 Define which graph relationships and evidence are needed.
- [ ] 12.3 Implement graph-based retrieval.
- [ ] 12.4 Retrieve relevant telemetry for candidate causes.
- [ ] 12.5 Return source-linked evidence.
- [ ] 12.6 Test retrieval accuracy and empty results.
Deliverable: relevant graph and telemetry evidence available to the RCA engine.



M13

Root-Cause Analysis Engine
Purpose: combine incident context, causal reasoning and retrieved evidence into an RCA result.
- [ ] 13.1 Define the RCA request and response contracts.
- [ ] 13.2 Combine evidence and candidate-cause rankings.
- [ ] 13.3 Generate an evidence-backed explanation.
- [ ] 13.4 Represent confidence and uncertainty.
- [ ] 13.5 Expose an RCA API endpoint.
- [ ] 13.6 Test known faults, ambiguous cases and false positives.
Deliverable: a root-cause report with ranked hypotheses, supporting evidence and confidence.



M14

Blast-Radius Analysis and Part 2 Validation
Purpose: determine the potential impact of an incident and validate the complete RCA pipeline.
- [ ] 14.1 Traverse downstream service dependencies.
- [ ] 14.2 Identify potentially affected services.
- [ ] 14.3 Summarize evidence of observed versus potential impact.
- [ ] 14.4 Connect blast-radius results to the RCA report.
- [ ] 14.5 Run end-to-end tests using the existing demo microservice.
- [ ] 14.6 Run regression tests and update project documentation.
Deliverable: an RCA result that includes potential service impact and passes the defined acceptance tests.



The numbering above is a planning proposal. We may adjust it after inspecting your existing services to avoid duplicating functionality.
3. What we will reuse instead of rebuilding
Existing Part 1 component	How Part 2 will use it
NormalizedTelemetry	Common format for investigation events
AnomalyDetectionService	Supplies anomaly signals
correlate_events()	Supplies initial event relationships
Neo4j topology services	Supply service dependency information
PostgreSQL telemetry storage	Supplies persisted telemetry
FastAPI	Exposes new RCA capabilities
We must inspect the actual implementations before deciding whether to extend them or add new modules. Graph RAG, causal inference and root-cause ranking are not confirmed as implemented merely because the supporting foundation exists.
4. How we will measure completion
A milestone will not be considered complete simply because its code runs.
- M10: Related telemetry can be gathered into a consistent incident context.
- M11: Known injected faults produce useful, evidence-supported candidate causes.
- M12: Retrieval returns relevant topology and telemetry evidence.
- M13: The RCA API returns a structured, tested report with uncertainty represented honestly.
- M14: The engine identifies downstream impact and passes end-to-end and regression tests.

M10

Incident Context and Evidence
First milestone
1. Inspect database models and existing topology contracts.
2. Define incident context and evidence schemas.
3. Gather related traces, logs, metrics and anomalies.
4. Associate relevant service dependencies.
5. Build the incident evidence service.
6. Test missing data, unrelated events and incomplete topology.
Exit criterion: an investigation can assemble a consistent, traceable evidence package.



M11

Temporal Causal Inference
1. Establish temporal relationships between events.
2. Evaluate anomalies across dependent services.
3. Rank candidate causes using timing and dependency evidence.
4. Handle ambiguous and incomplete evidence.
5. Validate against controlled faults.
Exit criterion: plausible causes are ranked with supporting evidence and uncertainty.



M12

Graph RAG and Evidence Retrieval
1. Inspect the existing Neo4j graph structure.
2. Define graph queries for incident investigations.
3. Retrieve relevant topology and telemetry evidence.
4. Connect retrieved evidence to candidate causes.
5. Test relevance and missing-data behavior.
Exit criterion: RCA investigations can retrieve relevant, traceable graph evidence.



M13

Root-Cause Analysis Engine
1. Define the RCA request and response models.
2. Combine incident context, causal candidates and retrieved evidence.
3. Generate ranked hypotheses and explanations.
4. Represent confidence and uncertainty.
5. Expose and test the RCA API.
Exit criterion: a structured root-cause report backed by actual telemetry evidence.



M14

Blast Radius and Part 2 Validation
1. Traverse downstream dependencies.
2. Identify potentially affected services.
3. Connect impact analysis to the RCA report.
4. Run end-to-end tests with the existing demo microservice.
5. Run regression tests and close out the documentation.
Exit criterion: RCA reports include impact analysis and the complete Part 2 pipeline passes its acceptance tests.


What are we going to do in Part 2?
Milestone	What we will build
M10 — Incident Evidence	Collect related traces, logs, metrics, anomalies, and service information for an incident.
M11 — Causal Inference	Analyze event timing and service dependencies to identify plausible causes of a failure.
M12 — Graph RAG	Use the Neo4j service topology and relevant telemetry evidence to support investigations.
M13 — RCA Engine	Rank possible root causes and return explanations, supporting evidence, and confidence scores through an API.
M14 — Blast Radius & Testing	Identify affected services and validate the complete RCA workflow using your existing demo microservice.
How will the finished system work?
1. A service experiences a failure
Example: payment-service becomes slow.

2. Collect incident evidence
Retrieve relevant traces, logs, metrics and anomalies.

3. Analyze possible causes
Evaluate timing, dependencies and supporting evidence.

4. Generate an RCA report
Rank hypotheses, explain the evidence and estimate confidence.

5. Identify the blast radius
Report observed and potentially affected services.


The 4 tests explained simply
1. test_incident_context_creation()
Purpose: Check whether we can create an incident for a service.
Example: payment-service is experiencing a problem. We create an incident with a start time and an end time.
It verifies that:
- The service name is stored correctly.
- The investigation time window is set correctly.
- An anomaly is optional.
2. test_incident_evidence_with_no_evidence()
Purpose: Check what happens when an incident has no collected evidence.
For example, an incident is reported, but no related traces, logs, or metrics are available.
It verifies that:
- The telemetry list is empty.
- The correlation list is empty.
- The topology is absent.
- The evidence status is NONE.
This is important because TraceRCA must handle missing data safely.
3. test_incident_evidence_with_telemetry_and_correlation()
Purpose: Check whether we can group related telemetry into one incident.
Example:
- A trace reports an error.
- A log reports a database connection timeout.
- Both share the same trace ID and span ID.
It verifies that the incident evidence model can hold both events and their correlation.
Important: This test checks that the model stores the relationship correctly; it does not prove that the database caused the failure.
4. test_incident_context_accepts_anomaly()
Purpose: Check whether an incident can include an existing anomaly.
Example: payment-service has a latency of 500 ms when its expected latency is 100 ms.
It verifies that:
- The anomaly is attached to the incident.
- Its severity, HIGH, is preserved.
What do these tests accomplish?
Test	What it protects
1	Incident creation
2	Missing-evidence handling
3	Telemetry and correlation storage
4	Anomaly association

### Testing Approach

| Level | Purpose |
|---|---|
| Unit tests | Check one schema, rule, or function |
| API tests | Check status codes and response contracts |
| Integration tests | Check behaviour with real PostgreSQL or Neo4j |
| Regression run | Ensure new work did not break earlier features |
| Runtime verification | Check real jobs and browser behaviour |

Test counts recorded in this document were captured at different milestones, so they differ from section to section.

---

## RCA Development Status - October 2026

TraceRCA Part 2 is in progress. The RCA foundation includes incident context validation, bounded telemetry evidence retrieval, evidence completeness reporting, event-correlation integration, topology retrieval, and structured RCA candidate/result models.

### Completed milestone: D2.1 - RCA Backend Foundation

| Step | Description | Status |
|---|---|---|
| 2.1.1 | Incident-window validation | Complete |
| 2.1.2 | Evidence completeness contract | Complete |
| 2.1.3 | Bounded evidence retrieval | Complete |
| 2.1.4 | Evidence integration | Complete |
| 2.1.5 | RCA result contracts | Complete |
| 2.1.6 | Focused regression testing | Complete - 55 passed in the recorded focused run |
| 2.1.7 | Documentation verification | Complete |

### Completed defined scope: D2.2 - Incident and Event Correlation

| Area | Status |
|---|---|
| Bounded incident-window evidence retrieval | Implemented; mocked retrieval tests |
| Unified telemetry correlation | Implemented and focused-test covered |
| Deterministic correlation ordering | Focused-test covered |
| Unsupported cross-service time-only correlation safeguard | Focused-test covered |
| Incident-level evidence and correlation integration | Implemented and focused-test covered |
| Final focused regression suite | 57 passed, as reported |

### Design safeguards

- Evidence retrieval is bounded by the investigation window and an event limit.
- Missing topology is reported as a limitation rather than treated as proof that no dependencies exist.
- Correlation and ranking scores do not independently establish causation.
- RCA candidates remain hypotheses until independently verified.
- Insufficient evidence is a valid investigation outcome.
- Auto-healing is outside the current RCA implementation scope.

### Current milestone

**Completed:** D2.1 - RCA Backend Foundation; D2.2 - Incident and Event Correlation; D2.3 - Service Dependency Graph Integration; D2.4 - Temporal Analysis; D2.5 - Causal Inference and Root-Cause Ranking; D2.6 - Evidence and Confidence Scoring.

**D2.6 status:** Completed for implementation, automated regression testing, and documentation.

**D2.6 implementation:** Evidence-confidence scoring is integrated into RCA candidate generation. Each candidate can expose six evidence-quality dimensions, an overall evidence-strength score, a confidence level, and limitations. D2.5 ranking scores and candidate ordering are preserved. Unmatched candidate supporting evidence IDs are explicitly reported as a limitation.

**D2.6 verification:** Focused evidence-confidence and model tests passed **41 tests**. The full project regression suite passed **249 tests with 6 warnings**. The API serialization regression test verifies that confidence assessment is exposed in the `/rca/analyze` response. `git diff --check` passed; Git emitted line-ending warnings for existing working-copy files.

**D2.6 validation boundary:** Automated tests verify implementation behavior, not diagnostic accuracy for every real-world incident. Controlled-fault end-to-end diagnosis and broader live-system validation remain separate tasks.

**D2.5 limitations:** Candidate ranking scores are heuristic scores, not calibrated probabilities. Temporal order and topology do not prove causation. Controlled-fault end-to-end diagnosis and broader live-system validation remain separate verification tasks.
### Completed milestone: D2.3 - Service Dependency Graph Integration

TraceRCA-AI integrates the existing Neo4j service topology into backend incident evidence.

**Implemented capabilities**
- Incident-specific topology retrieval, with a maximum traversal depth of two and a maximum returned service set of 100.
- Upstream dependency analysis using outgoing `DEPENDS_ON` edges.
- Downstream impact analysis using reverse dependency traversal.
- Integration of topology and dependency-analysis results into `IncidentEvidence`.
- Graceful handling of topology-source failures while preserving available telemetry evidence.
- Deterministic traversal results and cycle protection.

**Verification:** The focused D2.3 suite passed **25 tests**. The full project regression suite passed **197 tests with 6 warnings**.

**Live verification:** Neo4j connectivity was confirmed, and the application's incident-specific retrieval successfully returned the topology for `order-service` (3 services and 2 dependency edges in the current graph). The live graph currently has 5 services and 3 dependency edges. The 100-service query limit is covered by automated query-configuration tests, but a live stress test with more than 100 eligible services has not been performed.

**Important:** Dependency relationships and downstream impact provide investigation context; they do not establish causation. Live retrieval was verified against the current graph, not a large-scale graph.

See `RCA.md` for milestone status and `RCADOC.md` for implementation details.
### Completed milestone: D2.4 - Temporal Analysis

**Implemented and verified**
- Chronological ordering of telemetry events with deterministic tie-breaking.
- Classification of events as BEFORE, AT, AFTER, or UNCLASSIFIED relative to the anomaly timestamp.
- Time differences relative to the anomaly and service-role context from available topology.
- Explicit rejection of timezone-naive normalized telemetry and anomaly timestamps.
- Integration of temporal analysis into incident evidence and RCA processing.
- Limitations that distinguish temporal ordering and topology context from proof of causation.

**Verification:** Focused temporal-analysis integration suite: **53 passed**. Full project regression suite: **202 passed, 6 warnings**.

**Limitations:** Automated test success does not establish correct diagnosis for every real-world fault. Controlled-fault end-to-end diagnosis and additional live-system scenarios remain separate verification tasks.

<!-- D2.6-SCORING-DOCUMENTATION -->

### D2.6 scoring specification

The evidence-confidence score combines six weighted evidence-quality dimensions:
direct fault evidence (30%), temporal relevance (20%), topology relevance
(15%), cross-source corroboration (15%), evidence coverage (10%), and evidence
consistency (10%). Each assessable dimension is scored from 0 to 100.
Unavailable dimensions remain unknown and contribute zero to the weighted
score; weights are not renormalized over only available dimensions.

Scores below 40 are LOW; scores from 40 to below 70 are MODERATE. Scores of
70 or higher are eligible for HIGH only when coverage is at least 70, direct
fault evidence at least 60, corroboration at least 50, consistency is assessed
and greater than zero, and no unresolved severe contradiction exists. A high
score is not a calibrated probability or proof of causation. D2.6 adds evidence
confidence without changing D2.5 ranking scores or candidate ordering.

See [D2.6 Evidence and Confidence Scoring](docs/D2.6-EVIDENCE-CONFIDENCE-SCORING.md)
for the full formula, safeguards, missing-evidence rules, API fields, and
validation limitations.

## D2.7 - Graph RAG and Explanations: Closeout

**Status:** Completed for the documented acceptance criteria and automated regression testing.

### Delivered capabilities

- Retrieves bounded, candidate-specific service dependency paths using the existing topology infrastructure.
- Explains direct and indirect graph relationships and handles unavailable topology, missing services, and paths not found.
- Includes retrieved supporting and contradictory evidence references in candidate explanations when those IDs resolve against incident telemetry.
- Reports unresolved evidence references and relevant limitations instead of inventing missing event details.
- Integrates explanations into the existing RCA API response.
- Preserves existing candidate ranking and confidence assessments; Graph RAG provides context and does not establish causation.

### Verification

- Focused D2.7-related regression suite: **64 passed, 2 warnings**.
- Full project regression suite: **272 passed, 6 warnings**.

### Limitations

- No historical or operational context implementation was found in the inspected `backend/app/telemetry` modules. No new history store, vector database, or external model was added for this milestone.
- The explainer reports contradictory evidence already supplied by the RCA candidate, but automatic contradiction discovery and ranking penalties are not implemented.
- Ranking scores remain heuristic scores, not calibrated probabilities. Graph relationships and explanations do not prove causation.
- Controlled-fault end-to-end diagnosis and broader live-system validation remain separate validation tasks.

The implementation preserves the existing D2.5 ranking and D2.6 confidence-scoring behavior. The next planned milestone is D2.8 - RCA API and Worker Orchestration.


The implementation preserves the existing D2.5 ranking and D2.6 confidence-scoring behavior.

**D2.7 status: COMPLETE** for the documented Graph RAG retrieval and explanation acceptance criteria. Automated regression tests passed, while controlled-fault diagnosis and broader live-system validation remain separate verification tasks.

**Next milestone: D2.8 — RCA API and Worker Orchestration.** This milestone covers asynchronous RCA job submission, job-status retrieval, worker processing, and structured result delivery.


### Phase B - Frontend Dashboard

#### B1 - Frontend Foundation Audit
**Status:** Complete

The frontend foundation was audited, including the existing Next.js application, project structure, dependencies, TypeScript configuration, linting, and production build setup.

#### B2 - RCA Dashboard Layout and Navigation
**Status:** Complete

Implemented the main TraceRCA AI dashboard shell and navigation.

**Dashboard features:**
- Reusable application shell with sidebar and topbar.
- Overview, Services, Service Topology, and Telemetry Events navigation.
- Backend, PostgreSQL, and Neo4j connection status indicators.
- Manual dashboard refresh.
- Automatic dashboard refresh every 15 seconds.
- Existing dashboard API integration.
- Service dependency visualization with directional arrows.
- Existing telemetry and service information displays.

**Dashboard API endpoints:**
- `GET /dashboard/overview`
- `GET /dashboard/services`
- `GET /dashboard/topology`

**Frontend layout components:**
- `frontend/src/components/layout/sidebar.tsx`
- `frontend/src/components/layout/topbar.tsx`
- `frontend/src/components/layout/app-shell.tsx`

**Topology direction convention:**

`source_service → target_service`

The source service depends on the target service.

**B2 verification:**
- TypeScript validation passed.
- ESLint passed.
- Next.js production build passed.
- Dashboard topology API verified.
- Four legitimate service nodes and three dependency relationships verified.
- Isolated placeholder topology node removed without deleting historical PostgreSQL telemetry.

**Next planned milestone:** B3 - Incident Management Interface.

**Scope note:** Auto-Healing functionality belongs to Part 3 and is outside Phase B.


#### B3 - Incident Management Interface

**Status:** Complete  
**Completion Date:** 30 October 2026

Implemented the incident investigation interface for submitting incidents to the TraceRCA AI backend and viewing asynchronous Root Cause Analysis results.

**Incident Management Features:**
- Created a dedicated Incident Investigations page at `/incidents`.
- Added an incident submission form with service name, start time, and end time.
- Converts the selected incident time window into timezone-aware UTC timestamps.
- Integrated asynchronous RCA job submission.
- Added automatic job-status polling every two seconds.
- Displays job ID, incident ID, and investigation status.
- Displays evidence availability and ranked root-cause candidates.
- Presents candidate ranking scores and confidence levels.
- Displays supporting evidence, limitations, and investigation disclaimers.
- Added route-aware navigation highlighting for the Overview and RCA Investigations pages.
- Updated the topbar title according to the active page.

**RCA API Integration:**

The frontend uses the existing backend endpoints:

- `POST /rca/jobs` — Submit an RCA investigation.
- `GET /rca/jobs/{job_id}` — Retrieve the asynchronous RCA job status and result.

Existing dashboard endpoints remain available:

- `GET /dashboard/overview`
- `GET /dashboard/services`
- `GET /dashboard/topology`

No new backend API contracts or dependencies were introduced.

**Frontend Implementation:**

- `frontend/src/app/incidents/page.tsx`
- `frontend/src/components/layout/sidebar.tsx`
- `frontend/src/components/layout/topbar.tsx`

**End-to-End Verification:**

A real RCA investigation was submitted for `order-service` using a time window containing the observed telemetry failure.

The investigation completed successfully and returned:

- Job status: `COMPLETED`
- Investigation status: `CANDIDATES_FOUND`
- Evidence status: `AVAILABLE`
- First-ranked candidate: `payment-service`
- Ranking score: `67.0`
- Confidence: `25% (LOW)`
- Second-ranked candidate: `order-service`
- Ranking score: `25.0`
- Confidence: `62.5% (MODERATE)`

The results demonstrated that the interface can submit an investigation, retrieve its asynchronous result, and present ranked candidates with evidence and limitations.

**Important Interpretation:**

- A completed RCA job means the investigation workflow finished; it does not guarantee that a definitive root cause was identified.
- Candidate ranking scores and confidence levels must not be interpreted as proof of causation.
- The investigation correctly displays evidence limitations, including missing direct telemetry for a suspected dependency.
- An incident-history listing was not implemented because the backend does not currently expose a dedicated incident-history endpoint.

**B3 Verification:**

- TypeScript validation passed.
- ESLint passed with zero warnings.
- Next.js production build passed.
- `/incidents` production route generated successfully.
- Existing RCA job submission and status endpoints verified.
- Dashboard overview database connection verified.
- Dashboard topology verified with four services and three dependencies.
- Real asynchronous RCA investigation completed and returned ranked candidates.
- Route-aware sidebar and topbar implementation passed validation.

**B3 CLOSEOUT: COMPLETE**

**Next Planned Milestone:** B4 - RCA API Integration.

**Scope Boundary:** Auto-Healing functionality remains part of Part 3 and is outside Phase B.


#### B4 - RCA API Integration

**Status:** Complete  
**Completion Date:** 30 October 2026

Strengthened and verified the frontend integration with the existing asynchronous Root Cause Analysis API.

**API Integration Improvements:**
- Added runtime validation for RCA job submission responses.
- Added runtime validation for RCA job-status responses.
- Replaced interval-based polling with sequential timeout-based polling.
- Prevented overlapping job-status requests.
- Added `AbortController` support to cancel in-flight polling requests.
- Added cleanup for polling timers and active requests.
- Improved handling of invalid API response structures.
- Preserved existing API error messages and HTTP status information.
- Preserved existing UTC timestamp conversion and incident-window validation.

**Backend API Contracts:**

The frontend communicates with the existing FastAPI endpoints:

- `POST /rca/jobs` - Submit an asynchronous RCA investigation.
- `GET /rca/jobs/{job_id}` - Retrieve job status and results.
- `POST /rca/analyze` - Existing synchronous RCA analysis endpoint.

No new backend API contracts or dependencies were introduced.

**API Response Validation:**

The frontend validates the required fields before accepting API responses.

- Submission response: job ID, incident ID, status, status URL, and result URL.
- Job-status response: job ID, incident ID, valid lifecycle status, result, and error.

**Error Handling and Polling:**

- Sequential polling every two seconds.
- No overlapping polling requests.
- Request cancellation when the polling effect is cleaned up.
- Timer cleanup when the job lifecycle changes or the page component unmounts.
- Invalid API response structures produce explicit errors.
- Backend validation errors are displayed to the user.

**Integration Verification:**

Backend health:
- Status: `healthy`
- Service: `TraceRCA AI`
- Database: `connected`

Dashboard integration:
- Total telemetry events: 637
- Traces: 399
- Logs: 134
- Metrics: 104
- Topology services: 4
- Dependency relationships: 3

RCA API:
- `/rca/analyze` verified through OpenAPI.
- `/rca/jobs` verified through OpenAPI and a real submission.
- `/rca/jobs/{job_id}` verified through OpenAPI and status polling.
- Invalid incident submission correctly returned HTTP `422`.

**Real RCA Job Verification:**

A real investigation was submitted for `payment-service` using the time window:

`2026-10-30T04:40:00Z` to `2026-10-30T04:46:00Z`

Result:
- Job status: `COMPLETED`
- Evidence status: `AVAILABLE`
- Investigation status: `INSUFFICIENT_EVIDENCE`
- Retrieved telemetry events: 1
- Root-cause candidates: 0
- Job error: `null`

The investigation retrieved a payment-service trace but did not find sufficient explicit fault-related evidence to generate a root-cause candidate.

The frontend also successfully displayed a completed RCA job and its investigation limitations.

**Important Interpretation:**

- Successful API integration does not guarantee a definitive root cause.
- Evidence availability does not necessarily mean evidence is sufficient for candidate ranking.
- Ranking scores are heuristic diagnostic scores, not probabilities.
- Temporal ordering and topology do not independently prove causation.

**B4 Verification:**

| Check | Result |
|---|---|
| TypeScript validation | PASS |
| ESLint | PASS |
| Next.js production build | PASS |
| Backend regression suite | 308 passed |
| Backend regression warnings | 6 |
| Backend health endpoint | PASS |
| Database connection | PASS |
| RCA API route verification | PASS |
| Invalid request validation | PASS - HTTP 422 |
| Real RCA job submission | PASS |
| Job-status polling | PASS |
| RCA result retrieval | PASS |
| Frontend result presentation | PASS |

**B4 CLOSEOUT: COMPLETE**

**Next Planned Milestone:** B5 - Root-Cause Candidate Dashboard.

**Scope Boundary:** Auto-Healing remains part of Part 3 and is outside Phase B.


## B5 - Root-Cause Candidate Dashboard

**Status: COMPLETE**

### 1. Objective

Improve the incident investigation interface so that RCA candidates, ranking information, evidence references, confidence assessments, and investigation limitations can be presented clearly using the existing backend response.

### 2. Implementation

Updated `frontend/src/app/incidents/page.tsx`.

The candidate dashboard now supports:

- Ranked candidate cards with service name, candidate ID, hypothesis, and verification status.
- A visual heuristic ranking score bar, explicitly distinguished from probability of causation.
- Ranking score breakdown using the backend-provided component values.
- Evidence confidence score and confidence level.
- Six evidence-quality dimensions:
  - Direct fault evidence
  - Temporal relevance
  - Topology relevance
  - Cross-source corroboration
  - Evidence coverage
  - Evidence consistency
- Supporting evidence IDs and resolved evidence summaries when supplied.
- Contradictory evidence IDs and resolved evidence summaries when supplied.
- Unresolved evidence references.
- Ranking explanations and candidate-level limitations.
- Confidence assessment limitations.
- Investigation-level limitations and the existing RCA disclaimer.
- An explicit no-candidates state when the investigation does not produce candidates.

### 3. Backend and Scope Preservation

- No backend routes or response contracts were changed.
- No RCA ranking or confidence-scoring algorithm was changed.
- No new frontend dependencies were installed.
- The dashboard consumes the existing RCA job result and explanation response.
- Missing confidence dimensions are displayed as not assessed rather than being treated as zero.
- Ranking scores remain heuristic diagnostic scores, not probabilities.
- Evidence confidence represents evidence strength, not probability of causation.
- Topology and temporal relationships are not presented as proof of causation.
- Part 3 Auto-Healing remains outside Phase B.

### 4. Real RCA Result Validation

A real investigation was submitted for `payment-service`.

Result:
- Job status: `COMPLETED`
- Evidence status: `AVAILABLE`
- Investigation status: `INSUFFICIENT_EVIDENCE`
- Retrieved telemetry events: 1
- Root-cause candidates: 0
- Job error: `null`

The retrieved trace did not contain sufficient explicit fault-related evidence to generate a candidate. The dashboard correctly displayed the no-candidates state instead of inventing a root cause.

### 5. Frontend Verification

| Check | Result |
|---|---|
| TypeScript validation | PASS |
| ESLint on incident page | PASS |
| Next.js production build | PASS |
| Dashboard route `/` generated | PASS |
| Incident route `/incidents` generated | PASS |
| Incident page browser loading | PASS |
| No-candidates state browser verification | PASS |
| Existing investigation form browser verification | PASS |
| Candidate-rich card layout compilation | PASS |
| Populated candidate card browser verification with a real candidate result | NOT PERFORMED - tested RCA result contained zero candidates |

The B4 backend regression result remains recorded in the B4 closeout; no backend code was changed as part of B5.

### 6. Known Limitations

- The real investigation used for B5 validation returned zero candidates.
- A populated candidate card still requires a real candidate-producing investigation for end-to-end visual verification.
- Ranking scores are heuristic diagnostic scores and are not calibrated probabilities.
- Evidence confidence is not proof of causation.
- Controlled fault-injection validation remains a separate evaluation activity.

### 7. Final Outcome

The frontend candidate dashboard enhancement is implemented, compiled, linted, production-built, and integrated with the existing RCA response contract.

The no-candidates state and investigation form were verified in the browser. The populated candidate presentation is implemented and passes static and production checks, but has not yet been visually verified with a real candidate-producing investigation.

**B5 CLOSEOUT: COMPLETE**

**Next Planned Milestone:** B6 - Evidence and Confidence Visualization.

**Scope Boundary:** Part 3 Auto-Healing remains outside Phase B.


## B6 — Evidence and Confidence Visualization: COMPLETE

**Status:** COMPLETE  
**Phase:** Phase B — Frontend Dashboard  
**Completion Date:** 30 October 2026

### Objective

Implemented an incident-level Evidence Overview in the RCA investigation dashboard to visualize retrieved telemetry, evidence-source availability, correlations, temporal classifications, and evidence limitations.

### Implementation Completed

1. **Evidence Overview**
   - Displays evidence status: `AVAILABLE`, `PARTIAL`, or `NONE`.
   - Displays total retrieved telemetry events.
   - Displays the number of observed services.
   - Provides a trace, log, and metric breakdown with proportional visualization.

2. **Evidence Source Availability**
   - Displays telemetry and service topology availability.
   - Distinguishes successful retrieval, empty results, and retrieval failures.
   - Telemetry states:
     - `Available`
     - `No events`
     - `Unavailable`
   - Provides appropriate explanatory details for each state.

3. **Correlation Analysis**
   - Displays the total number of returned correlations.
   - Groups correlations by their actual correlation types:
     - `trace_id`
     - `span_id`
     - `service_time`

4. **Temporal Analysis**
   - Displays anomaly timestamp when supplied.
   - Displays event classifications:
     - Before anomaly
     - At anomaly
     - After anomaly
     - Unclassified
   - Displays temporal-analysis limitations.

5. **Candidate and Confidence Integration**
   - Preserves B5 candidate ranking and confidence visualization.
   - Retains confidence dimensions, supporting evidence, contradictory evidence, and limitations.
   - Maintains the distinction between heuristic ranking scores, evidence confidence, and probability of causation.

### Runtime Verification

Verified against a real completed RCA investigation.

**Verified API results:**
- Evidence status: `AVAILABLE`
- Total telemetry events: 68
- Traces: 50
- Logs: 12
- Metrics: 6
- Services observed: 2
- Correlations: 299
- Service-time correlations: 190
- Span-ID correlations: 12
- Trace-ID correlations: 97
- Before anomaly: 0
- At anomaly: 0
- After anomaly: 0
- Unclassified: 68
- Topology returned: Yes
- RCA candidates: 0
- Investigation status: `INSUFFICIENT_EVIDENCE`

### Empty-Evidence Verification

Verified an investigation with no retrieved telemetry.

- Job completed successfully.
- Evidence status: `NONE`.
- Total telemetry events: 0.
- Correlations: 0.
- No candidates returned.
- Investigation status: `INSUFFICIENT_EVIDENCE`.
- Frontend correctly displayed the no-evidence and no-candidate states.

### Telemetry Availability Correction

Updated frontend source availability logic to distinguish:
- Retrieved telemetry.
- Successful retrieval with no events.
- Failed telemetry retrieval.

This prevents an empty telemetry result from being incorrectly labelled as a retrieval failure.

### Quality Verification

- TypeScript: PASSED
- ESLint: PASSED
- Next.js production build: PASSED
- `/` route: Generated successfully
- `/incidents` route: Generated successfully

### Scope and Limitations

- No backend RCA algorithms or scoring logic modified.
- No new API endpoints introduced.
- No additional packages installed.
- No Part 3 Auto-Healing functionality implemented.
- Populated candidate/confidence cards were not independently runtime-verified because the actual investigation returned zero candidates.
- Evidence availability, correlation, temporal ordering, and topology relationships do not independently establish causation.

### Final Outcome

B6 — Evidence and Confidence Visualization is COMPLETE. The dashboard now provides an incident-level evidence overview with accurate source availability states, telemetry breakdowns, correlation information, temporal classifications, and empty-evidence handling.

**Next Planned Milestone:** B7 — Service Topology and Dependency Visualization.

## B7 — Service Topology and Dependency Visualization: COMPLETE

**Status:** Complete  
**Phase:** Phase B — Frontend Dashboard  
**Completion Date:** 30 October 2026

### Objective

Implement a dedicated interactive service topology interface that visualizes actual service nodes and observed dependency relationships retrieved from the existing TraceRCA AI backend APIs.

### Implementation

#### 1. Dedicated Services and Topology Page

Created:

`frontend/src/app/services/page.tsx`

Implemented a dedicated `/services` route using the existing Next.js frontend architecture.

The page retrieves live data from:

- `GET /dashboard/topology`
- `GET /dashboard/services`
- `GET /dashboard/overview`

Runtime response validation is performed before API data is used.

#### 2. Interactive SVG Dependency Graph

Implemented an interactive service dependency graph using native SVG and React.

Features:
- Dynamically generated service nodes from topology API data.
- Directed dependency arrows.
- Circular node positioning based on the returned service collection.
- Selectable service nodes.
- Selected-node highlighting.
- Connected dependency highlighting.
- Accessible node labels and pressed-state indicators.
- No additional graph visualization dependency introduced.

Dependency direction follows the backend contract:

`source_service → target_service`

Meaning:

**The source service depends on the target service.**

#### 3. Selected Service Details

Implemented a selected-service details panel displaying:

- Service name.
- Event count.
- Error trace count.
- Average duration.
- First observed timestamp.
- Last observed topology timestamp.
- Last telemetry event timestamp, when available.
- Observed dependency relationships.

Statistics are matched using `service_name` between the topology and services API responses.

Unavailable statistics are displayed as unavailable rather than fabricated.

#### 4. Telemetry-Only Service Handling

Service statistics that do not have matching topology nodes are displayed separately.

These entries are not inserted into the topology graph.

This preserves the distinction between:
- Services returned by the Neo4j topology API.
- Services returned by the telemetry statistics API.

#### 5. Navigation Integration

Updated:
- `frontend/src/components/layout/sidebar.tsx`
- `frontend/src/components/layout/topbar.tsx`

Added the Services & Topology navigation route:

`/services`

The sidebar active state and topbar title reflect the current route.

Existing Overview, Telemetry Events, RCA Investigations, and Part 3 Auto-Healing placeholder navigation are preserved.

#### 6. Refresh and UI States

Implemented and verified:
- Initial loading state.
- Topology API error state.
- Service statistics API error state.
- Empty topology state.
- Empty dependency state.
- Missing service statistics state.
- Manual refresh functionality.

### Verification Results

| Verification | Result |
|---|---|
| TypeScript (`npx tsc --noEmit`) | PASS |
| ESLint | PASS |
| Next.js production build | PASS |
| `/services` route generation | PASS |
| Browser rendering | PASS |
| Live topology API integration | PASS |
| Service node selection | PASS |
| Dependency direction | PASS |
| Connected-edge highlighting | PASS |
| Selected service statistics | PASS |
| Refresh functionality | PASS |

### Live Integration Verification

The observed live topology during verification contained:

- 4 topology service nodes.
- 3 directed dependency relationships.
- 7 service statistics entries.
- 3 telemetry-only entries.

Observed relationships:

1. `api-gateway` depends on `demo-payment-service`.
2. `api-gateway` depends on `payment-service`.
3. `order-service` depends on `payment-service`.

Node selection was verified for `api-gateway`, `payment-service`, and `order-service`.

The details panel correctly displayed:
- `payment-service` as a dependency of `order-service`.
- `api-gateway` and `order-service` as services depending on `payment-service`.

### Architecture and Technical Decisions

- Next.js and React for the interactive frontend.
- TypeScript for API contracts and runtime-safe UI integration.
- Native SVG for graph rendering.
- Tailwind CSS for styling.
- Existing FastAPI endpoints for topology and service statistics.
- Neo4j as the source of service topology relationships.

No backend topology engine rebuild or new API endpoint was required.

### Limitations and Interpretation

- Dependency relationships represent observed topology relationships, not proof of causation.
- The topology API does not provide service health status.
- Telemetry-only services are not automatically promoted into topology nodes.
- Service statistics are displayed only when a matching service record exists.
- The graph is a visualization of observed relationships and does not independently establish root cause.

### Final Status

**B7 — Service Topology and Dependency Visualization: COMPLETE**

The dedicated service topology interface has been implemented, integrated with the existing backend, and verified using live topology data.


## B8 — Graph RAG Explanation Interface

**Status:** COMPLETE  
**Phase:** B — Frontend Dashboard  
**Milestone:** B8  
**Objective:** Integrate the backend Graph RAG explanation pipeline into the incident investigation dashboard and present evidence-grounded root-cause reasoning.

### Overview

B8 integrates the existing backend RCA explanation capabilities into the Next.js frontend. It extends the incident investigation interface to present candidate explanations, service dependency context, supporting and contradictory evidence, temporal context, confidence assessments, ranking reasons, and investigation limitations.

The implementation reuses the existing FastAPI RCA APIs and does not introduce a duplicate explanation page or unnecessary backend endpoints.

### Implementation Details

**B8.1 — Backend Graph RAG and Explanation Contract Audit**
- Audited telemetry evidence retrieval.
- Inspected candidate graph evidence retrieval and dependency-path analysis.
- Reviewed the RCA explanation pipeline and response schemas.
- Verified that explanations are generated from retrieved telemetry, topology and RCA analysis results.
- Confirmed that graph relationships and temporal ordering are contextual evidence, not independent proof of causation.

**B8.2 — Frontend Explanation Data Models and API Integration Audit**
- Audited the existing RCA response contract.
- Identified and corrected the frontend type mismatch for ranking reasons.
- Reviewed candidate explanations, confidence assessments, graph context and temporal context.
- Confirmed candidate explanations are matched using candidate IDs.

**B8.3 — Explanation Interface Foundation**
- Added typed frontend models for ranking reasons, evidence summaries, temporal context and graph context.
- Integrated structured ranking explanation rendering.
- Preserved the existing incident investigation workflow.

**B8.4 — Graph Context and Dependency Explanation**
- Added topology availability information.
- Displayed incident service and candidate relationship.
- Presented retrieved graph paths and dependency edges.
- Displayed upstream dependencies and downstream impact.
- Preserved the original source-to-target dependency direction.
- Added explicit clarification that structural dependencies do not establish causation.

**B8.5 — Supporting and Contradictory Evidence Visualization**
- Replaced raw JSON evidence presentation with structured evidence cards.
- Displayed evidence ID, event type, service, operation, timestamp and available event details.
- Presented supporting and contradictory evidence separately.
- Added temporal context with BEFORE, AT, AFTER and UNCLASSIFIED positions.
- Preserved unresolved evidence identifiers.

**B8.6 — Reasoning, Limitations and Confidence Interpretation**
- Displayed heuristic ranking scores.
- Displayed evidence confidence score and confidence level.
- Presented evidence-quality dimensions and confidence limitations.
- Displayed ranking reasons and component scores.
- Added candidate interpretation.
- Distinguished evidence confidence from probability of causation.
- Preserved candidate-level and investigation-level limitations.
- Corrected the corrupted confidence-level separator.

**B8.7 — Integration and Regression Verification**
- Verified backend health and asynchronous RCA job submission.
- Started and verified the standalone RCA worker.
- Tested Redis Streams job processing.
- Verified job lifecycle from QUEUED to COMPLETED.
- Retrieved the completed RCA response through the job polling API.
- Verified frontend/backend integration using a matching investigation window.
- Verified empty-candidate and insufficient-evidence handling.
- Executed frontend and backend regression checks.

### Architecture and Integration

The implemented workflow is:

1. User submits an incident investigation through the Next.js dashboard.
2. Frontend submits the incident to `POST /rca/jobs`.
3. FastAPI validates the incident and publishes the job to Redis Streams.
4. The RCA worker consumes the queued job.
5. The worker executes the RCA analysis pipeline.
6. The backend retrieves telemetry and topology evidence.
7. RCA ranking and Graph RAG explanation generation are executed.
8. The worker stores the completed result in Redis.
9. Frontend polls `GET /rca/jobs/{job_id}`.
10. The completed result is displayed in the incident investigation interface.

### Verification Results

| Verification | Result |
|---|---|
| TypeScript | Passed |
| ESLint | Passed |
| Next.js production build | Passed |
| Frontend routes | Passed |
| Real RCA job submission | Passed |
| Redis Streams worker processing | Passed |
| RCA job lifecycle | Passed |
| Evidence response integration | Passed |
| Empty-candidate handling | Passed |
| Frontend/backend evidence comparison | Passed |
| Backend regression suite | 308 passed |
| Backend warnings | 6 |

### Real Integration Test

A real asynchronous RCA job was submitted for `payment-service`.

- Job ID: `ad91efab-71fe-46a0-a29e-2db99a5c379e`
- Incident ID: `a3134e6f-faad-49db-ba05-e1d16f5b4440`
- Final status: `COMPLETED`
- Evidence status: `AVAILABLE`
- Retrieved telemetry events: 1
- Correlations: 0
- Topology: Available
- Temporal analysis: Available
- RCA investigation status: `INSUFFICIENT_EVIDENCE`
- Root-cause candidates: 0
- Candidate explanations: 0

The frontend was also verified using the equivalent IST investigation window, 17:26–17:36 on 30 October 2026, corresponding to 11:56–12:06 UTC.

### Known Limitations

- A real candidate-producing incident has not yet been available to verify populated candidate explanation cards end to end.
- The tested incident returned insufficient evidence and correctly produced no root-cause candidates.
- RCA ranking scores remain heuristic and are not calibrated probabilities.
- Graph relationships and temporal precedence do not independently prove causation.
- The initial ranking weights require validation against controlled fault scenarios.

### B8 Completion Statement

B8 — Graph RAG Explanation Interface is COMPLETE.

The frontend explanation interface has been integrated with the existing RCA backend, real asynchronous processing has been verified, and frontend and backend regression checks have passed.

No fabricated root-cause candidates or explanations were introduced. The implementation preserves evidence-based reporting and explicitly communicates uncertainty and limitations.

Part 3 Auto-Healing remains outside the scope of Phase B.

## Part 1 — Backend API Integration

**Status: COMPLETED**

Part 1 integrates the existing remediation services with the FastAPI backend and exposes the remediation workflow through REST APIs.

### Implemented Components

- Remediation approval API
- Remediation execution API
- Execution authorization API
- Post-remediation health verification API
- Remediation rollback API
- FastAPI router registration
- API integration tests
- OpenAPI endpoint verification

### API Endpoints

| Component | Method | Endpoint |
|---|---|---|
| Approval | POST | `/remediation/approvals` |
| Approval | GET | `/remediation/approvals/{approval_id}` |
| Approval Decision | POST | `/remediation/approvals/{approval_id}/decision` |
| Execution | POST | `/remediation/executions` |
| Execution | GET | `/remediation/executions/{execution_id}` |
| Execution Authorization | POST | `/remediation/executions/{execution_id}/authorize` |
| Execution | POST | `/remediation/executions/{execution_id}/execute` |
| Health Verification | POST | `/remediation/health-verifications` |
| Health Verification | GET | `/remediation/health-verifications/{verification_id}` |
| Rollback | POST | `/remediation/rollbacks` |
| Rollback | GET | `/remediation/rollbacks/{rollback_id}` |
| Rollback Authorization | POST | `/remediation/rollbacks/{rollback_id}/authorize` |
| Rollback Execution | POST | `/remediation/rollbacks/{rollback_id}/execute` |

### Security Boundaries

- All remediation API routes require trusted authentication and authorization.
- Supabase ES256 access-token verification, trusted principal construction, server-side operator authorization, and remediation API authentication dependencies are implemented. Protected routes enforce operation-specific permissions and fail closed when trusted authentication is invalid or unavailable.
- Client-supplied identity and permission information is not trusted.
- Approval does not automatically authorize remediation execution.
- Execution and rollback require their respective authorization checks.
- Real remediation execution must not be enabled without trusted authorization.

### Verification Results

| Verification | Result |
|---|---|
| API integration tests | 20 passed |
| Full project regression | 629 passed |
| Failed tests | 0 |
| OpenAPI remediation routes | 13 verified |
| Syntax verification | Passed |

**Known Warnings:** 17 dependency deprecation warnings were observed during regression testing. These do not affect the passing test results and are recorded for future maintenance.

### Part 1 Completion

All nine milestones have been completed. Backend remediation APIs are registered, integration-tested, and verified through the full project regression suite.

**Next Phase:** Part 2 — Authentication and Authorization Integration.

---

## Trusted Authentication and Remediation Authorization

TraceRCA uses Supabase Auth for user authentication and backend-controlled authorization for protected remediation operations.

### Authentication Flow

1. The user authenticates through Supabase Auth.
2. The client sends the access token in the HTTP `Authorization: Bearer` header.
3. FastAPI independently verifies the token signature and required claims.
4. The verified user subject is checked against the backend operator UUID allowlist.
5. The backend constructs a trusted remediation principal.
6. Each protected endpoint checks its required permission.

### Backend Environment Configuration

Configure these variables in the backend environment using `.env.example` as the reference:

| Variable | Purpose |
|---|---|
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_JWT_ISSUER` | Expected token issuer |
| `SUPABASE_JWT_AUDIENCE` | Expected token audience (`authenticated`) |
| `SUPABASE_JWKS_URL` | Supabase signing-key endpoint |
| `SUPABASE_REMEDIATION_OPERATOR_IDS` | Comma-separated UUID allowlist of trusted remediation operators |

The operator allowlist must be configured on the backend. An authenticated Supabase user is not automatically authorized to operate TraceRCA.

### Token Verification

The backend:
- Accepts ES256-signed access tokens.
- Validates the signature using the configured JWKS endpoint.
- Validates issuer, audience, expiry, and subject.
- Requires a valid signing key identifier.
- Uses JWKS key resolution rather than hardcoded signing-key identifiers.
- Fails closed if trusted verification configuration or signing-key retrieval is unavailable.

### Remediation Permissions

| Permission | Purpose |
|---|---|
| `remediation:approve` | Create and decide remediation approvals |
| `remediation:execute` | Create, authorize, and execute remediation |
| `remediation:rollback` | Create, authorize, and execute rollback |
| `remediation:read` | Read remediation-related resources |

Permissions are assigned by backend policy and are not accepted from client-submitted identity or permission fields.

### Authentication Response Codes

| HTTP status | Meaning |
|---|---|
| `401` | Missing, invalid, or expired Bearer token |
| `403` | Authenticated identity is not allowlisted or lacks the required permission |
| `503` | Trusted authentication, operator configuration, or JWKS verification is unavailable |

### Deployment Limitations

- The initial authorization model uses a single trusted operator.
- Approval, execution, and rollback permissions are distinct but may belong to the same operator.
- Multi-user ownership, tenant isolation, and separation of duties are not implemented in this initial model.
- Remediation handlers remain simulation-oriented. This security milestone does not establish unrestricted infrastructure healing.
- No live infrastructure remediation or rollback was performed during security regression testing.

### Security Regression

The P1.5 full regression suite completed with **671 passed, 0 failed, and 17 warnings**.

Focused authentication dependency tests completed with **16 passed**.

See `docs/architecture/ADR-001-trusted-authentication-and-authorization.md` for the architecture decision and security limitations.

---

## Generic Recovery Adapter Architecture — Phase 2

**Status: Phase 2 COMPLETE - P2.1 through P2.8 implemented, documented, and regression-verified.**

TraceRCA includes a generic recovery architecture designed to support future service-specific recovery integrations.

Implemented components:

- Recovery domain contracts and standardized results.
- Service capability registry.
- Asynchronous recovery adapter interface.
- Deterministic adapter registry and resolution.
- Generic recovery execution orchestration.
- Timeout enforcement and structured failure handling.
- Typed precondition and dependency-unavailable failures.
- Fail-closed behavior and no automatic retries by default.

**Security and execution boundaries**

- Existing policy validation, human approval, trusted authorization, and remediation execution controls remain authoritative.
- Capability registration and adapter resolution do not grant execution authorization.
- The generic orchestration service does not independently approve or authorize operations.
- The existing simulated recovery handler remains simulation-only.
- Real Order Service and Payment Service recovery integrations are not claimed as implemented by this architecture.
- No unrestricted shell or infrastructure operations are exposed through the generic adapter contract.

Real service-specific recovery integrations remain a separate implementation step and require explicit integration design and approval.

See `docs/architecture/ADR-002-generic-recovery-adapter-architecture.md` for the architecture decision and implementation boundaries.

---

## Glossary

| Term | Meaning |
|---|---|
| Trace | The full journey of one request across services |
| Span | One operation inside a trace |
| Parent span | The span that initiated a child span |
| Log | A timestamped message from a service |
| Metric | A numeric measurement over time |
| Telemetry | Traces, logs, and metrics together |
| Normalization | Converting different formats into one common structure |
| Correlation | Finding events that are related |
| Topology | The graph of services and their dependencies |
| Anomaly | Behaviour that deviates significantly from a baseline |
| RCA | Root cause analysis |
| Candidate | A possible root cause that still needs verification |
| Evidence confidence | Strength of available evidence, not a probability |
| Graph RAG | Retrieval of graph-based context to support explanations |
| Blast radius | Services that are affected or may be affected |
| Remediation | An action intended to resolve a problem |
| Rollback | Reversing a remediation action |
| Fail closed | Denying an operation when trust cannot be established |

---

## Frequently Asked Questions

**Does a high ranking score mean the root cause is confirmed?**
No. Ranking scores are heuristic and are not calibrated probabilities.

**What is the difference between ranking score and evidence confidence?**
The ranking score orders candidates. Evidence confidence describes how strong and complete the supporting evidence is.

**What does `INSUFFICIENT_EVIDENCE` mean?**
The investigation did not find enough explicit fault-related evidence to propose a candidate. It is a valid outcome.

**Does a `COMPLETED` job mean the problem is solved?**
No. It means the investigation workflow finished.

**Can two services be linked just because they logged at the same time?**
Not in the topology. A dependency requires structural trace and span evidence.

**Can an authenticated user run remediation?**
Only if the backend allowlist and required permission checks pass.

**Is real infrastructure healing implemented?**
The document records simulation-oriented handlers. Real service-specific recovery integrations are a separate, future step.

---

## Component Reference Guide

This guide is a study and review aid. Checklists and scenarios are suggested review points, not recorded test results.

### Ingestion

**Purpose:** Accept telemetry safely.

| Item | Description |
|---|---|
| Input | Trace, log, and metric requests |
| Output | Stored `TelemetryEvent` records |

**Review checklist**

- [ ] Required fields are validated
- [ ] Whitespace-only values are rejected
- [ ] Failed writes are rolled back
- [ ] Internal database details are not exposed

**Failure scenarios to consider**

| Scenario | Expected handling |
|---|---|
| Invalid payload | Return `422` |
| Database unavailable | Roll back and return `500` |
| Unknown extra attributes | Keep them in flexible attributes where the schema allows |

**Review questions**

1. Which fields are mandatory for each signal?
2. How is a failed write reported to the client?

### Normalization

**Purpose:** Give all signals one common shape.

| Item | Description |
|---|---|
| Input | `TelemetryEvent` |
| Output | `NormalizedTelemetry` |

**Review checklist**

- [ ] Correct normalizer is selected
- [ ] Wrong event type is rejected
- [ ] Missing attributes are handled safely
- [ ] Zero and negative metric values are preserved

**Failure scenarios to consider**

| Scenario | Expected handling |
|---|---|
| Unsupported event type | Raise a clear error |
| `attributes` is missing | Use an empty dictionary |
| Optional ID missing | Leave it as `None` |

**Review questions**

1. Why is one schema preferred over three?
2. Where should a new signal type be registered?

### Correlation

**Purpose:** Find events that probably belong together.

| Item | Description |
|---|---|
| Input | List of `NormalizedTelemetry` |
| Output | List of `CorrelationResult` |

**Review checklist**

- [ ] Trace ID matches are `STRONG`
- [ ] Trace and span matches are `VERY_STRONG`
- [ ] The time window is respected
- [ ] Input events are not modified

**Failure scenarios to consider**

| Scenario | Expected handling |
|---|---|
| No shared identifiers | Apply only the service and time rule |
| Different services and no shared trace | Do not correlate |
| Many events in one window | Expect many pairs and interpret them carefully |

**Review questions**

1. Why does `event_id` never create a correlation?
2. What can a time-based match not prove?

### Topology

**Purpose:** Describe how services depend on each other.

| Item | Description |
|---|---|
| Input | Normalized trace telemetry |
| Output | `TopologyResponse` |

**Review checklist**

- [ ] Nodes are not duplicated
- [ ] Edges are not duplicated
- [ ] Self-dependencies are rejected
- [ ] Edges need parent and child span evidence

**Failure scenarios to consider**

| Scenario | Expected handling |
|---|---|
| Parent span missing | Do not invent an edge |
| Neo4j unavailable | Report topology as unavailable |
| Service seen only in metrics | Do not assume any dependency |

**Review questions**

1. What does the arrow direction mean?
2. Why is time proximity not enough?

### Anomaly Detection

**Purpose:** Flag behaviour that deviates from a baseline.

| Item | Description |
|---|---|
| Input | Observed and expected values |
| Output | `Anomaly` with severity |

**Review checklist**

- [ ] Invalid baselines are rejected
- [ ] Severity thresholds are applied consistently
- [ ] Descriptions are readable
- [ ] Units are consistent

**Failure scenarios to consider**

| Scenario | Expected handling |
|---|---|
| Zero expected value | Reject the relative calculation |
| Error rate outside 0 to 100 | Reject the value |
| Small deviation | Treat as normal |

**Review questions**

1. How is error-rate deviation different from latency deviation?
2. How would a poor baseline affect results?

### RCA and Explanations

**Purpose:** Propose and explain possible causes.

| Item | Description |
|---|---|
| Input | Incident window, telemetry, topology |
| Output | Ranked candidates, confidence, limitations |

**Review checklist**

- [ ] Evidence retrieval is bounded
- [ ] Missing sources are reported
- [ ] Evidence IDs resolve or are listed as unresolved
- [ ] Candidates are labelled as hypotheses

**Failure scenarios to consider**

| Scenario | Expected handling |
|---|---|
| No telemetry | Report evidence status `NONE` |
| Telemetry without fault evidence | Report `INSUFFICIENT_EVIDENCE` |
| Topology unavailable | Continue with telemetry and state the limitation |

**Review questions**

1. Why can a lower-ranked candidate have higher confidence?
2. What would be needed to confirm a hypothesis?

### Dashboard

**Purpose:** Present data and results clearly.

| Item | Description |
|---|---|
| Input | FastAPI responses |
| Output | Interactive pages |

**Review checklist**

- [ ] Frontend never reads databases directly
- [ ] Responses are validated at runtime
- [ ] Loading, empty, and error states exist
- [ ] Unavailable values are not shown as zero

**Failure scenarios to consider**

| Scenario | Expected handling |
|---|---|
| API error | Show an explicit error state |
| No candidates | Show the no-candidates state |
| Polling page closed | Cancel requests and timers |

**Review questions**

1. Why is sequential polling safer than a fixed interval?
2. How does the UI separate empty results from failures?

### Remediation Security

**Purpose:** Make sure actions are authorized.

| Item | Description |
|---|---|
| Input | Bearer token and request |
| Output | Permitted or denied operation |

**Review checklist**

- [ ] Token signature and claims are verified
- [ ] Operator allowlist is applied
- [ ] Permissions come from backend policy
- [ ] Approval and execution stay separate

**Failure scenarios to consider**

| Scenario | Expected handling |
|---|---|
| Missing or expired token | Return `401` |
| Not allowlisted | Return `403` |
| JWKS unavailable | Return `503` and fail closed |

**Review questions**

1. Why is client-supplied permission data ignored?
2. What are the limits of a single-operator model?
