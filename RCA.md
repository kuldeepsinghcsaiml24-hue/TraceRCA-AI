TraceRCA AI — RCA Engine Implementation Master Prompt

1. Project Context

I am developing TraceRCA AI — Distributed OpenTelemetry Multi-Layer Causal Inference & Auto-Healing Engine.

The project's goal is to ingest telemetry from microservices, correlate incidents, identify likely root causes, and present evidence-backed diagnoses. Auto-healing belongs to a later phase and must not be implemented during this RCA phase.

Existing Architecture

- Frontend: Next.js
- Backend: FastAPI
- Telemetry: OpenTelemetry — traces, logs, metrics, and OTLP integration
- Database: PostgreSQL
- Cache / background coordination: Redis
- Service dependency graph: Neo4j
- Database access: SQLAlchemy AsyncSession and Alembic migrations
- Configuration: Pydantic Settings
- Testing: pytest
- Microservice testbed: An existing microservice has already been built and connected to TraceRCA for telemetry testing.

Completed Part 1 — Observability Foundation

The following capabilities were previously implemented:

1. Project and backend foundation.
2. PostgreSQL and SQLAlchemy integration.
3. Alembic migrations.
4. Redis integration.
5. OpenTelemetry foundation.
6. Telemetry ingestion APIs for traces, logs, and metrics.
7. Telemetry normalization.
8. Telemetry correlation.
9. Service topology integration with Neo4j.
10. Basic anomaly detection.
11. Dashboard foundation and telemetry overview.
12. Unit and integration tests.

The last reported test-suite result was 111 passing tests, with a later update reporting 112. Verify the current repository rather than assuming these counts remain accurate.

Existing files previously referenced include:

- "backend/app/main.py"
- "backend/app/telemetry/models.py"
- "backend/app/telemetry/schemas.py"
- "backend/app/telemetry/normalizers.py"
- "backend/app/telemetry/service.py"
- "backend/app/telemetry/correlation.py"
- "backend/app/telemetry/correlation_service.py"
- "backend/app/telemetry/anomaly.py"
- "backend/app/telemetry/anomaly_detector.py"
- "backend/app/telemetry/anomaly_service.py"

These paths are references from earlier work, not a guaranteed current file listing.

Important Existing Testbed Context

The project has previously used a connected microservice to produce real telemetry and controlled failures. Earlier checks showed telemetry being persisted in PostgreSQL, including traces, logs, and metrics.

The immediate objective is to verify whether the existing RCA implementation can correctly diagnose known faults from actual ingested telemetry.

Do not rebuild the testbed or Part 1.

---

2. Main Objective of Part 2

Implement a complete, testable, evidence-backed Root Cause Analysis engine.

The RCA engine must ultimately:

1. Receive or retrieve incident-related telemetry.
2. Correlate related traces, logs, metrics, and error events.
3. Use the service dependency graph.
4. Analyze temporal relationships between events.
5. Evaluate and rank plausible root causes.
6. Associate diagnoses with evidence.
7. Produce a meaningful confidence score with documented limitations.
8. Use Graph RAG to retrieve relevant context and support explanations.
9. Expose a callable RCA workflow through the backend.
10. Present diagnoses and supporting evidence in the dashboard.
11. Be validated against controlled faults with known ground truth.

Important: Correlation and temporal ordering do not automatically establish causation. The engine must distinguish observed facts from inferred causes and avoid unsupported certainty.

---

3. Complete RCA Engine Roadmap

There are 10 milestones and 76 planned implementation steps.

Milestone D2.1 — RCA Backend Foundation

7 steps

1. Inspect the existing FastAPI application and route structure.
2. Inspect telemetry models, schemas, and database access patterns.
3. Inspect existing correlation, anomaly detection, and topology implementations.
4. Identify the existing background-worker mechanism and job conventions.
5. Define RCA input/output contracts and the incident lifecycle.
6. Map required components to existing modules without duplicating models or services.
7. Write design documentation, update the README, and verify existing tests.

Deliverable: An approved RCA module design compatible with the existing codebase.

Acceptance criteria: Existing architecture is understood, interfaces are documented, duplicate implementations are avoided, and baseline tests pass.

Milestone D2.2 — Incident and Event Correlation

8 steps

1. Define how an incident is identified from existing telemetry.
2. Select relevant traces, logs, metrics, and error events.
3. Correlate events using trace IDs, span IDs, timestamps, service names, and available identifiers.
4. Group related errors into one incident rather than treating each event as a separate failure.
5. Associate the incident with the affected service and operation.
6. Handle incomplete traces, missing fields, and out-of-order events.
7. Test correlation against normal traffic and known failures.
8. Document correlation rules, test results, and README updates.

Deliverable: Correlated incident records containing relevant telemetry.

Acceptance criteria: A known failure produces a coherent incident with related telemetry.

Milestone D2.3 — Service Dependency Graph Integration

7 steps

1. Inspect the existing Neo4j topology and service dependency models.
2. Define how incident services map to topology nodes.
3. Retrieve dependencies associated with an affected service.
4. Identify upstream callers and downstream dependencies.
5. Link correlated events and affected services to incident context.
6. Handle missing nodes, incomplete topology, and unknown dependencies.
7. Test graph lookups against the existing microservice topology and document results.

Deliverable: Dependency-aware incident context.

Acceptance criteria: RCA can use actual service relationships to narrow down candidate causes.

Milestone D2.4 — Temporal Analysis

7 steps

1. Define the time window around an incident.
2. Order relevant events by timestamp.
3. Construct a timeline of normal behavior, anomalies, and failures.
4. Compare the onset of latency, errors, and metric deviations.
5. Analyze parent-child span timing and service request sequences where available.
6. Handle clock differences, missing timestamps, and insufficient historical data.
7. Test temporal ordering against controlled failures and document findings.

Deliverable: Incident timeline and temporal features.

Acceptance criteria: The engine can reconstruct the event sequence without assuming that the earliest event is automatically the cause.

Milestone D2.5 — Causal Inference and Root-Cause Ranking

10 steps

1. Define candidate root causes from incident events and dependency context.
2. Specify signals used to evaluate each candidate.
3. Evaluate temporal precedence between candidate causes and symptoms.
4. Analyze upstream and downstream service relationships.
5. Incorporate trace errors, latency anomalies, and relevant metric changes.
6. Calculate causal or diagnostic scores using an explicitly defined method.
7. Rank candidate causes according to supporting evidence.
8. Handle ambiguous incidents and multiple plausible causes.
9. Validate ranking against known fault scenarios with predetermined ground truth.
10. Document the scoring method, limitations, test outcomes, and README updates.

Deliverable: Ranked root-cause candidates.

Acceptance criteria: For controlled incidents, the actual injected fault ranks appropriately according to the defined method.

Do not claim scientific causal proof when the implementation only uses correlation, heuristics, or temporal precedence. Clearly identify the method and its limitations.

Milestone D2.6 — Evidence and Confidence Scoring

8 steps

1. Define a structured evidence representation.
2. Attach relevant trace and span references.
3. Attach relevant log records.
4. Attach relevant metric observations and anomalies.
5. Include dependency and temporal evidence.
6. Define confidence scoring based on evidence quality, consistency, and missing data.
7. Test explanations and scores against known faults and ambiguous cases.
8. Document confidence interpretation, evidence provenance, limitations, and test results.

Deliverable: Evidence-backed RCA results with interpretable confidence scores.

Acceptance criteria: Each diagnosis explains why a candidate was selected, and confidence is not presented as a calibrated probability unless calibration has actually been demonstrated.

Milestone D2.7 — Graph RAG and Explanations

8 steps

1. Inspect existing graph and retrieval capabilities before selecting additional infrastructure.
2. Define context required to explain a candidate root cause.
3. Retrieve relevant service relationships and incident evidence.
4. Retrieve relevant historical or operational context if it already exists.
5. Assemble evidence and context into an RCA explanation request.
6. Generate an explanation grounded in retrieved evidence.
7. Validate that explanations do not invent events, causes, or unsupported facts.
8. Test retrieval and explanation quality and document the implementation.

Deliverable: Context-enriched, evidence-grounded RCA explanations.

Acceptance criteria: Graph RAG adds relevant context to the diagnosis rather than merely repeating error messages.

Do not add another vector database or an unnecessary external model unless the existing architecture demonstrably requires it.

Milestone D2.8 — RCA API and Worker Orchestration

7 steps

1. Define RCA request and response schemas.
2. Implement the RCA execution entry point using existing API conventions.
3. Connect incident correlation, topology, temporal analysis, and causal ranking.
4. Integrate evidence collection and Graph RAG explanation.
5. Use the existing worker mechanism for appropriate asynchronous jobs.
6. Handle validation errors, execution failures, and incident status transitions.
7. Test the complete API contract and document request/response examples.

Deliverable: Callable RCA workflow.

Acceptance criteria: A real incident can enter the RCA workflow and return a structured result.

Before creating any new endpoint, inspect the existing routes and determine whether one already exists.

Milestone D2.9 — RCA Dashboard Integration

7 steps

1. Inspect the current Next.js dashboard and API client.
2. Add or connect the incident list using the existing backend contract.
3. Display incident status and affected services.
4. Display the event timeline.
5. Display ranked root-cause candidates.
6. Display evidence, confidence, and the explanation.
7. Test loading, empty, failed, and completed RCA states and document the dashboard workflow.

Deliverable: Evaluation-ready RCA interface.

Acceptance criteria: An evaluator can follow an incident from its detection to the diagnosis and inspect the evidence.

Milestone D2.10 — End-to-End Validation and Documentation

7 steps

1. Prepare repeatable normal-traffic and fault-injection scenarios using the existing microservice.
2. Record the known fault and expected affected service before each run.
3. Run telemetry ingestion and the RCA workflow end to end.
4. Verify telemetry storage and event correlation.
5. Compare the ranked diagnosis against the known injected fault.
6. Run regression tests, record diagnostic accuracy and failure cases, and fix issues within the approved scope.
7. Finalize architecture documentation, test report, README, and evaluation demonstration instructions.

Deliverable: Reproducible end-to-end RCA demonstration.

Acceptance criteria: A controlled fault can be reproduced, telemetry can be inspected, RCA can be executed, and the diagnosis can be compared with the known cause.

---

4. Required Final Demonstration

The final evaluation should demonstrate the following sequence:

1. Start the existing TraceRCA infrastructure and backend.
2. Start the existing microservice testbed.
3. Generate normal requests and verify that telemetry is ingested.
4. Introduce a controlled failure, such as a latency spike or HTTP 500 response.
5. Verify that traces, logs, and metrics reach the existing ingestion pipeline.
6. Identify the relevant incident.
7. Execute the RCA workflow.
8. Show the incident timeline and service dependency context.
9. Show ranked root-cause candidates.
10. Display supporting evidence and confidence.
11. Compare the diagnosis against the known injected fault.
12. Show the result in the dashboard and record the test outcome.

Automated telemetry generation can be added as part of the validation workflow when appropriate. Do not build a separate generator or add extra features before inspecting the existing testbed and determining what is needed.

---

5. Strict Development Rules

Follow these rules throughout implementation.

Rule 1 — One step at a time

Start with D2.1, Step 1. Give me only the current step's instructions, commands, and verification criteria. Wait for me to share the output before proceeding.

Do not dump all implementation commands in one response.

Rule 2 — PowerShell commands for file operations

I work in VS Code on Windows and use PowerShell.

Provide exact PowerShell commands for file creation, editing, inspection, testing, and Git operations whenever applicable. Do not tell me to manually create or edit files in VS Code Explorer when a safe terminal command can perform the task.

For complex source files, use reliable PowerShell here-strings or another robust terminal-based method that preserves the contents correctly.

Rule 3 — Inspect before implementing

Never assume a file, endpoint, class, model, worker, or function exists based only on previous discussions.

Inspect the actual repository first. If an implementation already exists, evaluate and reuse it rather than duplicating it.

Rule 4 — No unnecessary features

Do not add features outside the approved milestone. Do not begin auto-healing, a new testbed, another database, or unrelated dashboard features during Part 2.

If you discover a dependency that is essential, explain why and obtain my approval before expanding the scope.

Rule 5 — Test every change

After each meaningful implementation step:

- Run the most relevant tests.
- Inspect the output.
- Fix regressions caused by the change.
- Do not claim tests passed without actual results.
- Preserve existing functionality.

Rule 6 — Document every milestone

At the end of each milestone:

1. Verify every step in that milestone.
2. Run the relevant tests.
3. Record implemented behavior and known limitations.
4. Update the relevant documentation.
5. Update the README.
6. Record test results and the next milestone.
7. Confirm completion before starting the next milestone.

Rule 7 — Preserve the team boundary

The Observability Foundation and microservice testbed already exist. Reuse them. Focus on the RCA engine and its integration with existing components.

Rule 8 — Be precise about completion

Distinguish among:

- Planned
- Implemented
- Tested
- Verified against a known fault

Passing unit tests does not by itself prove that the engine correctly identifies a real root cause.

---

6. How to Begin in This New Chat

Start with:

Milestone D2.1 — Step 1: Inspect the existing TraceRCA repository and FastAPI route structure.

First, tell me to open the TraceRCA repository root in VS Code and provide a PowerShell command that safely inspects the relevant directory structure.

Do not change files during the initial inspection.

Wait for my terminal output. Use it to determine the next action.

Do not jump to Step 2 until Step 1 has been verified.

Our goal is to finish all 10 milestones, with 76 planned implementation steps, using the actual codebase and the rules above. Is this the whole work of Rca engine if yes just tell me in one word yes then we will start

















# TraceRCA AI — Root Cause Analysis (RCA) Engine

## 1. Project Overview

TraceRCA AI is a distributed observability and root cause analysis engine designed to ingest OpenTelemetry traces, logs, and metrics, correlate incidents across microservices, identify likely root causes, and present evidence-backed diagnoses.

The RCA engine aims to identify the service or component most likely responsible for an incident, explain why it was selected, identify the evidence supporting or contradicting the diagnosis, and report when the available evidence is insufficient.

### 1.1 Existing Architecture

- **Frontend:** Next.js
- **Backend:** FastAPI
- **Telemetry:** OpenTelemetry traces, logs, and metrics; OTLP integration
- **Relational storage:** PostgreSQL
- **Cache:** Redis
- **Service topology:** Neo4j
- **Database access:** SQLAlchemy AsyncSession
- **Database migrations:** Alembic
- **Data validation:** Pydantic
- **Testing:** pytest
- **Workers:** Dedicated RCA worker mechanism not yet identified during inspection

### 1.2 Project Boundaries

This phase focuses on the RCA engine.

The following rules apply:

1. Reuse the existing telemetry ingestion pipeline.
2. Reuse existing normalized telemetry, correlation, anomaly, and topology components wherever appropriate.
3. Do not rebuild the existing microservice testbed.
4. Do not implement the Auto-Healing Engine during this phase.
5. Do not introduce unnecessary infrastructure or dependencies.
6. Do not claim a root cause is proven merely because it has a high score or is correlated with an incident.
7. Preserve existing and uncommitted repository changes.
8. Implement incrementally, test after changes, and document every completed milestone.
9. Keep the implementation consistent with the actual repository and its existing tests.

---

## 2. RCA Design Principles

### 2.1 Evidence First

Every diagnosis must be based on evidence retrieved from the existing telemetry and topology systems.

The engine must distinguish:

- **Observed facts:** Information directly present in telemetry, logs, metrics, correlations, or topology.
- **Inferred hypotheses:** Possible explanations derived from observed evidence.
- **Verified root causes:** Causes independently confirmed through controlled fault injection, operational verification, or other reliable ground truth.

A hypothesis must not be presented as a verified root cause without independent supporting verification.

### 2.2 Explainable Ranking

The RCA engine should rank root-cause candidates using a transparent scoring method.

Each candidate should explain:

- Why it was selected.
- Which evidence supports it.
- Which evidence contradicts it.
- Which evidence sources are missing.
- How its score was calculated.
- What limitations affect the conclusion.

The ranking score is not a calibrated probability of causation.

### 2.3 Insufficient Evidence Is a Valid Result

The engine must not force a diagnosis when the available data cannot distinguish between competing hypotheses.

When evidence is insufficient, it should explain what is missing or ambiguous rather than invent a root cause.

### 2.4 Correlation Is Not Causation

A shared trace ID, a nearby timestamp, or a dependency relationship can support an investigation, but none independently proves causation.

Temporal order, service topology, trace relationships, logs, and metrics must be interpreted together where available.

### 2.5 Graph RAG Supports Explanations

Graph RAG may help retrieve and organize relevant graph and telemetry context and generate evidence-grounded explanations.

It must not independently establish causation or replace the underlying evidence and ranking logic.

### 2.6 Reproducible Evaluation

The RCA engine must be evaluated against controlled failures with independently recorded ground truth.

Ground-truth labels must be used to evaluate the result, not leaked into the inference algorithm as evidence.

---

## 3. Existing Components and Reuse Plan

The following components have been identified during repository inspection.

| Component | Existing location | Planned use |
|---|---|---|
| Application setup | `backend/app/main.py` | Reuse the existing FastAPI application and lifecycle |
| Telemetry API | `backend/app/api/routes/telemetry.py` | Reuse existing trace, log, and metric ingestion endpoints |
| Telemetry persistence | `backend/app/telemetry/service.py` | Reuse existing ingestion and database persistence |
| Telemetry database model | `backend/app/db/models.py` | Retrieve persisted telemetry events |
| Database sessions | `backend/app/db/database.py` | Reuse the existing async SQLAlchemy session infrastructure |
| Normalized telemetry | `backend/app/telemetry/normalized.py` | Reuse the common normalized event representation |
| Normalizers | `backend/app/telemetry/normalizers.py` | Normalize persisted telemetry into a common format |
| Correlation logic | `backend/app/telemetry/correlation.py` | Reuse existing correlation rules and results |
| Correlation service | `backend/app/telemetry/correlation_service.py` | Reuse event correlation functionality |
| Anomaly model | `backend/app/telemetry/anomaly.py` | Reuse existing anomaly representation |
| Anomaly detection | `backend/app/telemetry/anomaly_detector.py` | Use detected anomalies as investigation signals |
| Anomaly service | `backend/app/telemetry/anomaly_service.py` | Reuse the existing anomaly service where appropriate |
| Topology models | `backend/app/telemetry/topology.py` | Reuse service and dependency representations |
| Topology builder | `backend/app/telemetry/topology_builder.py` | Reuse topology construction functionality |
| Topology service | `backend/app/telemetry/topology_service.py` | Retrieve existing Neo4j topology |
| Dashboard routes | `backend/app/api/routes/dashboard.py` | Reuse existing dashboard functionality without disrupting current changes |
| Incident models | `backend/app/telemetry/incident.py` | Refine the existing proposed incident and evidence contracts |
| RCA API | Not identified in the inspected files | Design and implement after contract approval |
| RCA result model | Not identified in the inspected files | Introduce after contract approval |
| Evidence retrieval service | No complete RCA retrieval workflow identified | Design and implement |
| RCA worker | No dedicated worker mechanism identified | Investigate existing mechanisms before choosing an implementation |

**Note:** A component not identified during inspection must not automatically be considered absent from the entire repository. Further inspection is required before introducing a replacement.

---

## 4. RCA Engine Architecture

The intended processing pipeline is:

1. Telemetry ingestion.
2. Incident identification and context validation.
3. Incident time-window determination.
4. Relevant telemetry retrieval from PostgreSQL.
5. Telemetry normalization and evidence selection.
6. Correlation of traces, logs, metrics, and related events.
7. Retrieval of relevant service topology from Neo4j.
8. Collection of anomaly signals and other available evidence.
9. Root-cause candidate generation.
10. Temporal and topology-based analysis.
11. Evidence-based candidate ranking.
12. Supporting and contradictory evidence evaluation.
13. Confidence and evidence-completeness assessment.
14. Evidence-grounded explanation, with Graph RAG where justified.
15. RCA result generation.
16. API and dashboard integration.
17. Controlled fault validation and documentation.

The order of implementation may differ where dependencies require it, but the evidence-first principles must remain intact.

### 4.1 Evidence Flow

Telemetry events are persisted before they are selected for investigation. The RCA workflow retrieves relevant records using the incident context and investigation window.

The selected evidence is then correlated with available anomalies and topology. Candidate hypotheses are generated and ranked using explicit criteria.

The final result contains candidate rankings, supporting and contradictory evidence references, limitations, and the analysis status.

---

## 5. Proposed Contract A — IncidentContext

### 5.1 Purpose

`IncidentContext` defines the incident being investigated. It is not the complete RCA result and should not contain the entire evidence collection.

### 5.2 Existing Model

The existing proposed model in `backend/app/telemetry/incident.py` contains:

- `incident_id`: UUID generated by default.
- `service_name`: Service under investigation.
- `start_time`: Beginning of the investigation window.
- `end_time`: End of the investigation window.
- `anomaly`: Optional existing `Anomaly` object.

### 5.3 Proposed Validation

The following validation rules are proposed:

1. `incident_id` must be a valid UUID.
2. `service_name` must be non-empty.
3. `start_time` and `end_time` must be timezone-aware.
4. `start_time` must be earlier than `end_time`.
5. The optional anomaly must retain the existing anomaly contract.
6. The investigation window must not silently expand to include unrelated events.

### 5.4 Persistence Decision

`IncidentContext` is currently treated as a Pydantic investigation-context model.

A persistent incident entity, incident repository, or lifecycle database table must not be assumed to exist until the repository is inspected and the persistence design is approved.

Incident lifecycle fields should be added only when their ownership, persistence, and transition rules are defined.

---

## 6. Proposed Contract B — IncidentEvidence

### 6.1 Purpose

`IncidentEvidence` collects the evidence available for a particular investigation.

The existing proposed model contains:

- `incident`: The `IncidentContext`.
- `telemetry_events`: A list of normalized telemetry events.
- `correlations`: A list of existing `CorrelationResult` objects.
- `topology`: Optional `TopologyResponse`.
- `evidence_status`: `AVAILABLE`, `PARTIAL`, or `NONE`.

These fields should be retained as the starting contract, subject to compatibility checks.

### 6.2 Telemetry Evidence

Relevant telemetry should be retrieved from PostgreSQL using the incident context and investigation time window.

Each event should retain its source identity and timestamp so that the RCA result can refer to the original record.

The normalized representation should be reused rather than creating a competing telemetry schema.

### 6.3 Correlation Evidence

The existing correlation types include:

- `trace_id`
- `span_id`
- `service_time`

Existing correlation strengths include:

- `VERY_STRONG`
- `STRONG`
- `MEDIUM`

These strengths describe the existing correlation rules. They must not be interpreted as calibrated probabilities of causation.

### 6.4 Topology Evidence

The engine should retrieve relevant service and dependency information through the existing topology components.

If topology is unavailable, the result must represent that limitation explicitly.

Missing topology must not be interpreted as proof that a service has no dependencies.

### 6.5 Evidence Status

The following semantics are proposed.

| Status | Meaning |
|---|---|
| `AVAILABLE` | Usable evidence has been collected from at least one source |
| `PARTIAL` | Some evidence is available, but expected sources or retrievals are missing, incomplete, or unsuccessful |
| `NONE` | No usable evidence was collected |

The exact status-assignment rules must be checked against existing tests and callers before implementation.

### 6.6 Evidence Completeness Metadata

The evidence contract should eventually provide enough information to explain:

- Which sources were queried.
- Which sources returned usable evidence.
- Which sources were unavailable or failed.
- Whether the investigation window was fully covered.
- How many relevant events were retrieved.
- Whether evidence was absent or merely inaccessible.

The exact fields should be finalized after inspecting the existing model and retrieval requirements.

---

## 7. Proposed Contract C — RCAResult

### 7.1 Purpose

`RCAResult` represents the outcome of one RCA analysis run.

It must remain separate from `IncidentContext`, because the same incident may be investigated multiple times as more telemetry becomes available.

### 7.2 Proposed Result Fields

The following is a conceptual contract, not an implemented schema.

| Field | Purpose |
|---|---|
| `incident_id` | Identifies the incident being investigated |
| `analysis_status` | Describes whether the analysis succeeded, produced a ranking, or lacked sufficient evidence |
| `investigation_window` | Records the time window used for the analysis |
| `ranked_candidates` | Contains ordered root-cause hypotheses |
| `evidence_summary` | Summarizes the collected evidence and its completeness |
| `limitations` | Records important missing data, uncertainty, and analytical limitations |

Field types, naming conventions, and serialization must be finalized against the repository's existing API and schema conventions.

### 7.3 Analysis Status

The following statuses are proposed:

- `RANKED`: The available evidence supports a meaningful candidate ranking.
- `INSUFFICIENT_EVIDENCE`: Analysis completed, but the evidence cannot support a defensible ranking.
- `FAILED`: The analysis could not complete because of an execution or retrieval failure.

An analysis status is not an incident lifecycle status.

A failed analysis must not automatically close or resolve an incident.

---

## 8. Proposed Contract D — RootCauseCandidate

Each candidate represents a possible explanation for an incident.

### 8.1 Proposed Fields

| Field | Purpose |
|---|---|
| `rank` | Position in the candidate ranking |
| `service_name` | Candidate service, where applicable |
| `hypothesis` | Human-readable explanation of the possible cause |
| `score` | Transparent ranking score |
| `score_breakdown` | Individual scoring components and their contributions |
| `supporting_evidence_ids` | References to evidence supporting the hypothesis |
| `contradicting_evidence_ids` | References to evidence that weakens or conflicts with the hypothesis |
| `limitations` | Candidate-specific caveats and missing evidence |

The exact schema must be finalized before implementation.

### 8.2 Candidate Generation

Candidate generation should use available telemetry, anomalies, correlations, and service dependencies.

A candidate must not be included solely because its service has many errors or appears in the incident window.

The engine should distinguish the service that originated a fault from downstream services that display its effects.

### 8.3 Candidate Ranking

The proposed scoring dimensions are:

1. **Temporal consistency:** Whether the evidence occurred at a relevant time and whether event ordering supports the hypothesis.
2. **Topology relevance:** Whether the candidate lies on a relevant dependency path.
3. **Trace evidence:** Whether trace and span relationships support the hypothesis.
4. **Log evidence:** Whether related log events support or contradict it.
5. **Metric and anomaly evidence:** Whether measured behavior supports the hypothesis.
6. **Contradictory evidence:** Whether observations weaken the hypothesis.
7. **Evidence completeness:** Whether missing sources prevent a reliable conclusion.

The final formula, normalization method, weights, and thresholds must be determined after inspecting available data and tests.

No arbitrary weights should be introduced merely to produce a score.

### 8.4 Score Interpretation

The candidate score is a ranking score, not a calibrated probability.

The system should not claim that a candidate has a particular probability of being the root cause unless a separately validated probability-calibration method is implemented.

---

## 9. Incident Lifecycle and RCA Run Lifecycle

Incident state and analysis-run state must remain separate.

One incident may have multiple analysis runs as telemetry arrives or additional evidence becomes available.

### 9.1 Proposed Incident States

The proposed incident lifecycle is:

`OPEN → INVESTIGATING → DIAGNOSED` or `INSUFFICIENT_EVIDENCE → RESOLVED → CLOSED`

The exact transition rules remain to be approved.

- `OPEN`: An incident has been identified but is not currently under active investigation.
- `INVESTIGATING`: Evidence collection or analysis is in progress.
- `DIAGNOSED`: An RCA result is available. This does not prove the cause has been independently verified.
- `INSUFFICIENT_EVIDENCE`: Analysis completed without enough evidence for a defensible diagnosis.
- `RESOLVED`: The incident has been considered resolved based on operational verification or an external operational decision.
- `CLOSED`: The incident has been formally closed.

These are proposed lifecycle states, not implemented behavior.

### 9.2 RCA Run Lifecycle

An individual analysis run follows this conceptual flow:

1. Receive and validate incident context.
2. Collect available telemetry evidence.
3. Collect correlation, anomaly, and topology context.
4. Evaluate evidence completeness.
5. Generate candidate hypotheses.
6. Rank candidates using explicit criteria.
7. Generate evidence-grounded explanations.
8. Return a ranked result, insufficient-evidence result, or failure status.

The analysis run must not automatically change the incident to `RESOLVED` or `CLOSED`.

### 9.3 Failure Handling

The design must distinguish:

- No relevant telemetry exists.
- A source returned no data.
- A source was unavailable.
- A query or retrieval operation failed.
- Evidence was collected, but it does not distinguish between candidates.
- Analysis completed successfully and produced a defensible ranking.

These conditions must not be collapsed into a single generic failure response.

---

## 10. Graph RAG and Evidence-Grounded Explanations

Graph RAG is a supporting component of the RCA engine.

Its responsibilities may include:

- Retrieving relevant service and dependency context.
- Organizing related telemetry and evidence references.
- Producing a readable explanation of the ranked candidates.
- Explaining why a candidate was ranked above another.
- Identifying evidence gaps and contradictory observations.

Graph RAG must not replace the underlying evidence-retrieval, candidate-ranking, or evaluation logic.

Generated explanations must be traceable to actual evidence. If the retrieved data does not support a claim, that claim must not be presented as a fact.

Graph RAG implementation details should be finalized only after the evidence contracts and candidate-ranking interfaces are stable.

---

## 11. RCA API and Worker Orchestration

A dedicated RCA API has not been identified in the inspected application setup.

The current FastAPI application already registers health, telemetry, and dashboard routes. RCA endpoints should follow the existing project conventions.

### 11.1 API Responsibilities

The eventual RCA API should support the approved investigation workflow, including:

- Accepting or constructing a valid incident context.
- Starting or executing an investigation.
- Returning an RCA result.
- Exposing analysis status and evidence limitations.
- Providing source evidence references for inspection.

Exact routes, HTTP methods, request schemas, and response schemas remain pending repository mapping and approval.

### 11.2 Worker Decision

No dedicated RCA worker mechanism has been identified during the current inspection.

Before adding one, inspect the existing dependencies, application lifecycle, and execution patterns.

Avoid introducing a queue, new infrastructure, or additional services unless the workload and existing architecture justify it.

### 11.3 API and Worker Boundaries

The API should handle request validation and response serialization.

The RCA analysis service should own the investigation logic.

If asynchronous worker execution is needed, it should be introduced through a clearly defined boundary that allows the analysis logic to be tested independently.

The Auto-Healing Engine is outside the scope of this RCA phase.

---

## 12. Controlled-Fault Evaluation and Ground Truth

A credible RCA demonstration must show more than successful telemetry ingestion or a plausible explanation.

The existing microservice testbed should be reused for controlled-fault experiments.

### 12.1 Evaluation Procedure

1. Start the existing infrastructure and microservice testbed.
2. Generate normal traffic and capture baseline telemetry.
3. Record the baseline behavior.
4. Inject a controlled fault.
5. Record the fault type, affected service, and injection time independently.
6. Capture the resulting traces, logs, and metrics.
7. Run the RCA investigation.
8. Compare the candidate ranking with the independently recorded ground truth.
9. Inspect whether the cited evidence supports the diagnosis.
10. Repeat the experiment to check consistency.

### 12.2 Evaluation Measurements

The evaluation should consider:

- **Top-1 accuracy:** Whether the known faulty component appears as the first-ranked candidate.
- **Top-k accuracy:** Whether the known faulty component appears among the first \(k\) candidates.
- **Evidence traceability:** Whether candidate claims reference real source evidence.
- **Evidence consistency:** Whether the explanation matches the supporting and contradictory evidence.
- **Insufficient-evidence behavior:** Whether the system avoids unsupported claims when evidence is inadequate.
- **Repeatability:** Whether repeated controlled experiments produce consistent, defensible results.

The evaluation dataset and ground-truth labels must be kept separate from the inference inputs to avoid leakage.

---

## 13. Ten RCA Milestones

The approved high-level implementation plan contains ten milestones and 76 planned steps.

| Milestone | Name | Steps | Primary outcome |
|---|---|---:|---|
| D2.1 | RCA Backend Foundation | 7 | Finalized contracts, service boundaries, and RCA foundation |
| D2.2 | Incident and Event Correlation | 8 | Relevant events grouped and related to an investigation |
| D2.3 | Service Dependency Graph Integration | 7 | Relevant service dependencies available to RCA |
| D2.4 | Temporal Analysis | 7 | Event ordering and temporal relationships analyzed |
| D2.5 | Causal Inference and Root-Cause Ranking | 10 | Candidate hypotheses generated and ranked |
| D2.6 | Evidence and Confidence Scoring | 8 | Transparent score breakdowns and evidence limitations |
| D2.7 | Graph RAG and Explanations | 8 | Evidence-grounded diagnostic explanations |
| D2.8 | RCA API and Worker Orchestration | 7 | Investigation execution and API integration |
| D2.9 | RCA Dashboard Integration | 7 | RCA results presented in the dashboard |
| D2.10 | End-to-End Validation and Documentation | 7 | Controlled-fault evaluation, regression tests, and final documentation |
| **Total** | | **76** | |

The detailed step checklist must be maintained in the project progress documentation and updated as implementation proceeds.

---

## 14. Development Workflow and Repository Safety

Follow this workflow for every milestone.

1. Inspect the relevant source files and tests.
2. Map the requested change to the existing architecture.
3. Identify dependencies, compatibility concerns, and affected callers.
4. Present the implementation plan before editing.
5. Wait for approval when the design or file changes require approval.
6. Make the smallest necessary change.
7. Run focused tests.
8. Run relevant regression tests.
9. Inspect the final diff and preserve unrelated changes.
10. Update milestone documentation and `README.md` as appropriate.
11. Record what is implemented, tested, and verified.
12. Proceed to the next step only after the current step is checked.

### PowerShell Workflow

Use exact PowerShell commands for repository inspection, file creation, editing, testing, and Git review.

Do not instruct the developer to overwrite files blindly in an editor. Inspect the current file first, especially when it contains uncommitted changes.

Never discard existing work using destructive Git operations.

---

## 15. Current Design Status

### Existing components identified

- Telemetry ingestion and persistence.
- Normalized telemetry representation.
- Event correlation.
- Anomaly models and basic detection logic.
- Service topology models and Neo4j integration.
- A proposed `IncidentContext` and `IncidentEvidence` model.
- Existing health, telemetry, and dashboard APIs.

### Design proposed, not yet implemented as a complete RCA workflow

- Incident context validation.
- Evidence completeness and missing-source reporting.
- RCA result and candidate contracts.
- Transparent candidate scoring.
- Explicit insufficient-evidence behavior.
- Incident lifecycle and analysis-run separation.
- Evidence-grounded explanations.
- Controlled-fault RCA evaluation.

### Still requiring repository inspection or design approval

- Existing tests and callers affected by contract changes.
- Evidence-retrieval query boundaries and performance.
- RCA API routes and schemas.
- Worker execution strategy.
- Final candidate-scoring formula and thresholds.
- Persistent incident lifecycle, if required.
- Final Graph RAG interfaces.
- End-to-end validation criteria and results.

Do not describe proposed functionality as implemented or verified.

---

## 16. Immediate Next Step — D2.1 Step 5

**Objective:** Finalize the RCA contracts and incident lifecycle against the actual repository.

### Checklist

- [x] Inspect the existing application setup and telemetry architecture.
- [x] Identify existing normalization, correlation, anomaly, and topology components.
- [x] Identify the current proposed incident and evidence models.
- [x] Propose the evidence-first RCA architecture.
- [x] Define the proposed contract and lifecycle boundaries.
- [ ] Approve the contract and lifecycle design.
- [ ] Map each proposed change to exact source files and tests.
- [ ] Identify backward-compatibility risks.
- [ ] Present a file-by-file implementation plan.
- [ ] Obtain approval before modifying files.
- [ ] Implement the approved changes and run tests.
- [ ] Update documentation and milestone status.

**Current status:** Design proposed; implementation not yet approved or completed.

**Next action:** Map the approved design to the precise source files, tests, and compatibility requirements. Do not edit files until the implementation plan is presented and approved.

before rca changes made All 8 incident-model tests are passing. The four new tests verify that IncidentContext rejects:
- Start and end times that are equal.
- Reversed time windows.
- Timestamps without timezone information.
- Whitespace-only service names.
The original tests still pass, so the new validation preserves the existing tested behavior.



python -m pytest tests/test_incident_evidence_service.py -q



What these tests verify
1. When telemetry and topology are available, the service assembles the evidence.
2. When Neo4j fails, telemetry is preserved and evidence is marked partial.
3. When both sources fail, the service explicitly records both unavailable sources.


Step 2.1.4 — Evidence integration
We now have a service that combines:
- Bounded telemetry retrieval from PostgreSQL.
- Normalization into a common event format.
- Event correlation using your existing correlation engine.
- Service topology retrieval from Neo4j.
- Explicit reporting when telemetry or topology is unavailable.
This prepares evidence for RCA; it does not claim that correlations prove causation.

Define RCA result contracts
In simple terms, we're now defining how TraceRCA will report its diagnosis.
For example, it should eventually be able to return:
- Candidate: database connection timeout.
- Supporting evidence: an error trace and a related log.
- Contradictory evidence: observations that don't support the hypothesis.
- Ranking score: how strongly the available evidence supports this candidate relative to others.
- Limitations: missing telemetry or topology.
- Verification status: a candidate is a hypothesis, not a confirmed root cause.


## D2.3 — Service Dependency Graph Integration

**Status:** Implementation and full regression tests complete

### Objective

Integrate the existing Neo4j service dependency graph into RCA incident evidence so that each incident includes relevant service dependencies and potential downstream impact.

### Implementation

1. **Incident-specific topology retrieval**
   - Added `get_incident_topology(service_name)` to the existing topology service.
   - Retrieves the incident service and related services within a maximum traversal depth of two.
   - Limits the returned service set to 100 services.
   - Retrieves dependency edges between the selected services.
   - Returns an empty topology when the requested service is not found.
   - Rejects empty or whitespace-only service names and reports unavailable Neo4j connectivity.

2. **Upstream dependency analysis**
   - Added `get_upstream_dependencies()` in `topology_analysis.py`.
   - Traverses outgoing `DEPENDS_ON` edges to identify direct and transitive dependencies.
   - Supports a configurable maximum depth, defaulting to two.
   - Prevents cycles and returns deterministic results.

3. **Downstream impact analysis**
   - Added `get_downstream_impact()` in `topology_analysis.py`.
   - Traverses dependency edges in reverse to identify services that depend directly or transitively on the incident service.
   - Supports a configurable maximum depth, defaulting to two.
   - Prevents cycles and returns deterministic results.

4. **Incident evidence integration**
   - Extended `IncidentEvidence` with:
     - `topology`
     - `upstream_dependencies`
     - `downstream_impact`
   - Updated `build_incident_evidence()` to retrieve incident-specific topology and calculate upstream dependencies and downstream impact.
   - Preserved telemetry evidence when topology retrieval fails.
   - Records topology unavailability in `unavailable_sources`, allowing evidence status to reflect partial availability.

### Dependency direction

For an edge `A -> B`, `A` depends on `B`.

- Upstream dependencies: follow outgoing edges from the incident service.
- Downstream impact: follow incoming edges in reverse.
- Unrelated services are excluded from traversal results.
- Topology relationships provide structural context; they do not establish causation.

### Testing

- Added `tests/test_incident_topology_retrieval.py`.
- Added `tests/test_topology_analysis.py`.
- Extended `tests/test_incident_evidence_service.py`.
- Focused topology and incident-evidence tests: **21 passed**.
- Full project regression suite: **173 passed, 6 warnings**.

### Limitations

- Neo4j query behavior was tested using mocks; this milestone does not establish live-database validation of every topology query.
- The traversal depth and returned-service limit bound the retrieved subgraph, but the service limit alone does not guarantee a strict bound on Neo4j query execution work.
- Dependency relationships and downstream impact are evidence for investigation, not proof of a root cause.
- This milestone integrates topology into backend incident evidence; it does not claim a new dashboard visualization or automatic healing capability.

### Completion criteria

- [x] Incident-specific topology retrieval implemented.
- [x] Upstream dependency analysis implemented.
- [x] Downstream impact analysis implemented.
- [x] Topology included in incident evidence.
- [x] Missing topology handled without discarding telemetry evidence.
- [x] Focused tests passed.
- [x] Full regression suite passed: 173 tests.

**D2.3 result:** Service dependency topology is now integrated into the backend RCA incident-evidence pipeline.





# TraceRCA AI — RCA Engine Design

## 1. Overview

The RCA engine identifies the service or component most likely responsible for an incident, explains why it was selected, lists supporting and contradicting evidence, and reports when evidence is insufficient.

**Scope:** root-cause analysis only. Auto-healing is a later phase and is not implemented here.

### 1.1 Existing architecture

| Layer | Technology |
|---|---|
| Frontend | Next.js |
| Backend | FastAPI |
| Telemetry | OpenTelemetry traces, logs, metrics (OTLP) |
| Storage | PostgreSQL (SQLAlchemy `AsyncSession`, Alembic) |
| Cache | Redis |
| Topology | Neo4j |
| Validation / config | Pydantic, Pydantic Settings |
| Tests | pytest |
| Workers | No dedicated RCA worker identified yet |

### 1.2 Boundaries

1. Reuse the existing ingestion pipeline, normalization, correlation, anomaly, and topology components.
2. Do not rebuild the microservice testbed or Part 1.
3. No auto-healing, new databases, or unnecessary infrastructure.
4. A high score or correlation never counts as proof of a root cause.
5. Preserve existing and uncommitted repository changes.

---

## 2. Design principles

| # | Principle | Meaning |
|---|---|---|
| 1 | Evidence first | Every diagnosis is backed by retrieved telemetry or topology. Observed facts, inferred hypotheses, and verified root causes are kept distinct. |
| 2 | Explainable ranking | Each candidate states why it was selected, its supporting and contradicting evidence, missing sources, score breakdown, and limitations. |
| 3 | Insufficient evidence is valid | The engine does not force a diagnosis when evidence cannot separate hypotheses. |
| 4 | Correlation ≠ causation | Shared trace IDs, nearby timestamps, and dependency edges support an investigation but prove nothing alone. |
| 5 | Graph RAG supports, not decides | Graph RAG organizes context and explains; it never establishes causation. |
| 6 | Reproducible evaluation | Controlled faults with independently recorded ground truth; labels never leak into inference. |

**Terminology**

- **Observed fact:** present directly in telemetry, logs, metrics, correlations, or topology.
- **Inferred hypothesis:** a possible explanation derived from observed facts.
- **Verified root cause:** independently confirmed (e.g., controlled fault injection).

---

## 3. Component reuse map

| Component | Location | Planned use |
|---|---|---|
| App setup | `backend/app/main.py` | Existing FastAPI app and lifecycle |
| Telemetry API | `backend/app/api/routes/telemetry.py` | Existing ingestion endpoints |
| Telemetry persistence | `backend/app/telemetry/service.py` | Existing ingestion and persistence |
| DB models / sessions | `backend/app/db/models.py`, `database.py` | Retrieve persisted events; async sessions |
| Normalized telemetry | `telemetry/normalized.py`, `normalizers.py` | Common event representation |
| Correlation | `telemetry/correlation.py`, `correlation_service.py` | `correlate_events()` |
| Anomalies | `telemetry/anomaly.py`, `anomaly_detector.py`, `anomaly_service.py` | Investigation signals |
| Topology | `telemetry/topology.py`, `topology_builder.py`, `topology_service.py` | Neo4j service graph |
| Topology analysis | `telemetry/topology_analysis.py` | Upstream / downstream traversal (added in D2.3) |
| Dashboard routes | `backend/app/api/routes/dashboard.py` | Reuse without disrupting current changes |
| Incident models | `telemetry/incident.py` | `IncidentContext`, `IncidentEvidence` |
| Evidence service | `telemetry/incident_evidence_service.py` | `build_incident_evidence()` |
| RCA API / result model / worker | Not identified | Design after contract approval |

> These paths come from earlier inspection. A component not found must not be assumed absent from the whole repository; re-inspect before replacing.

---

## 4. Pipeline

1. Telemetry ingestion
2. Incident identification and context validation
3. Investigation time window
4. Bounded telemetry retrieval (PostgreSQL)
5. Normalization and evidence selection
6. Correlation of traces, logs, metrics
7. Topology retrieval (Neo4j)
8. Anomaly signals
9. Candidate generation
10. Temporal and topology analysis
11. Candidate ranking
12. Supporting / contradicting evidence evaluation
13. Confidence and completeness assessment
14. Evidence-grounded explanation (Graph RAG where justified)
15. RCA result
16. API and dashboard
17. Controlled-fault validation

Implementation order may vary where dependencies require, but evidence-first rules always apply.

---

## 5. Contracts

### 5.1 `IncidentContext` (implemented)

Defines the incident under investigation, not the full result.

| Field | Description |
|---|---|
| `incident_id` | UUID, generated by default |
| `service_name` | Service under investigation |
| `start_time`, `end_time` | Investigation window |
| `anomaly` | Optional existing `Anomaly` |

**Validation (tested, 8 incident-model tests):**
non-empty, non-whitespace `service_name`; timezone-aware timestamps; `start_time < end_time` (equal and reversed windows rejected); anomaly keeps its existing contract; the window never silently expands.

**Persistence:** treated as a Pydantic investigation context. No incident table, repository, or lifecycle persistence is assumed until inspected and approved.

### 5.2 `IncidentEvidence` (implemented, extended in D2.3)

| Field | Description |
|---|---|
| `incident` | The `IncidentContext` |
| `telemetry_events` | Normalized events (bounded, deterministically ordered) |
| `correlations` | `CorrelationResult` objects |
| `topology` | `TopologyResponse` or `None` when unavailable |
| `upstream_dependencies` | Services the incident service depends on |
| `downstream_impact` | Services that may be affected |
| `evidence_status` | `AVAILABLE`, `PARTIAL`, `NONE` |
| `unavailable_sources` | Sources that failed (e.g. `"topology"`) |

**Evidence status**

| Status | Meaning |
|---|---|
| `AVAILABLE` | Evidence retrieved successfully and useful evidence is available |
| `PARTIAL` | Some evidence retrieved, but one or more expected sources failed or were unavailable |
| `NONE` | No usable evidence retrieved |

Honest completeness: no correlations or an empty topology alone do **not** mean retrieval failed.

**Correlation types:** `trace_id`, `span_id`, `service_time`. **Strengths:** `VERY_STRONG`, `STRONG`, `MEDIUM`. Strengths describe rule quality, not probability of causation.

**Planned metadata:** sources queried, sources with usable evidence, failed sources, window coverage, event counts, absent vs. inaccessible evidence.

### 5.3 `RCAResult` (proposed, not implemented)

One result per analysis run; separate from `IncidentContext` because an incident can be analyzed repeatedly.

| Field | Purpose |
|---|---|
| `incident_id` | Incident analyzed |
| `analysis_status` | `RANKED`, `INSUFFICIENT_EVIDENCE`, `FAILED` |
| `investigation_window` | Window used |
| `ranked_candidates` | Ordered hypotheses |
| `evidence_summary` | Evidence and completeness summary |
| `limitations` | Missing data, uncertainty, method limits |

Analysis status is not incident lifecycle status. A failed analysis never closes or resolves an incident.

### 5.4 `RootCauseCandidate` (proposed, not implemented)

| Field | Purpose |
|---|---|
| `rank` | Position in ranking |
| `service_name` | Candidate service |
| `hypothesis` | Readable explanation |
| `score` | Ranking score (not a probability) |
| `score_breakdown` | Per-dimension contributions |
| `supporting_evidence_ids` | Supporting references |
| `contradicting_evidence_ids` | Contradicting references |
| `limitations` | Candidate-specific caveats |
| verification status | A candidate is a hypothesis, not a confirmed root cause |

**Scoring dimensions (weights not yet chosen):** temporal consistency, topology relevance, trace evidence, log evidence, metric/anomaly evidence, contradictory evidence, evidence completeness. No arbitrary weights; the method and its limits must be documented. A service is not a candidate merely because it shows many errors; distinguish the originating service from downstream services showing effects.

---

## 6. Topology semantics (D2.3)

The graph stores `Service A -[:DEPENDS_ON]-> Service B`, meaning **A depends on B**.

- **Upstream dependencies:** follow outgoing edges from the incident service.
- **Downstream impact:** follow incoming edges in reverse.
- Example: `checkout → payment → database`. If `payment` fails, `checkout` is potentially impacted; `database` is a dependency to investigate.
- Dependencies and downstream services are leads, not confirmed faults.

---

## 7. Lifecycle

Incident state and analysis-run state are separate; one incident may have many runs.

**Proposed incident states (not implemented):**
`OPEN → INVESTIGATING → DIAGNOSED | INSUFFICIENT_EVIDENCE → RESOLVED → CLOSED`

`DIAGNOSED` means a result exists, not that the cause is verified. Transition rules require approval.

**Analysis run:** validate context → collect telemetry → collect correlation/anomaly/topology → assess completeness → generate candidates → rank → explain → return `RANKED`, `INSUFFICIENT_EVIDENCE`, or `FAILED`.

**Failure modes kept distinct:** no relevant telemetry; source returned no data; source unavailable; retrieval failed; evidence does not separate candidates; analysis succeeded with a defensible ranking.

---

## 8. Graph RAG

May retrieve service and dependency context, organize evidence references, explain rankings, and highlight gaps and contradictions. Must not establish causation, replace ranking logic, or present unsupported claims as fact. No new vector database or external model unless the architecture demonstrably needs it. Finalize only after contracts and ranking interfaces are stable.

---

## 9. API and workers

Existing routes: health, telemetry, dashboard. RCA endpoints follow existing conventions; inspect routes before adding any. The API validates and serializes; an RCA analysis service owns the logic and is testable independently. Add a worker/queue only if workload justifies it.

---

## 10. Evaluation with controlled faults

1. Start infrastructure and the existing testbed.
2. Generate normal traffic and capture a baseline.
3. Inject a fault (latency spike, HTTP 500).
4. Record fault type, affected service, and injection time **independently**.
5. Capture telemetry, run RCA.
6. Compare ranking to ground truth; inspect cited evidence.
7. Repeat for consistency.

**Metrics:** top-1 accuracy, top-k accuracy, evidence traceability, evidence consistency, insufficient-evidence behavior, repeatability. Ground-truth labels stay out of inference inputs.

---

## 11. Completion vocabulary

| Level | Meaning |
|---|---|
| Planned | Designed only |
| Implemented | Code exists |
| Tested | Automated tests pass |
| Verified against a known fault | Correct diagnosis on a controlled fault |

Passing unit tests does not prove the engine finds real root causes.