TraceRCA AI — Engineering Progress Tracker

Project: TraceRCA AI — Distributed OpenTelemetry Multi-Layer Causal Inference & Auto-Healing Engine
Last updated: 1 December 2026 (documentation reconciliation; latest verified progress: PH3.2, 28 November 2026; PH3.3 implementation update)
Purpose: Track implementation status, verification evidence, known limitations, and remaining work.

Status vocabulary: Planned → In Progress → Implemented → Verified → Complete. Complete means implemented and verified against the milestone's stated scope. It does not mean the engine identifies real root causes or performs real infrastructure recovery in production.

1. Current Project Snapshot
Area	Status	Evidence
Part 1 — Observability Foundation	Complete	M1–M9 implementation and tests
Part 2 — RCA backend (D2.1–D2.8)	Complete	Implementation and tests
Phase A — Integration validation	Checks complete; documentation closeout pending	Testbed, controlled fault, sync and async RCA
Phase B — RCA Dashboard UI	In Progress	B2–B8 complete; B11–B12 next; B9, B10, B13, B14 deferred
Part 3 — Auto-Healing milestones (P3.1–P3.8)	In Progress	P3.1–P3.6 complete (simulation-only); P3.7–P3.8 not started
Part 3 — Remediation API Integration	Complete	13 routes; 629 passed
Part 3 — Phase 1: Trusted Authentication and Authorization	Complete	P1.1–P1.6; 671 passed
Part 3 — Phase 2: Generic Recovery Architecture	Complete (2026-11-28)	P2.1–P2.8; 801 passed
Part 3 — Phase 3: Real Service Recovery Integration	In Progress	PH3.2 complete; PH3.3 TraceRCA-side implemented, end-to-end not verified

Roadmap mapping. The original Part 2 plan had 10 milestones (D2.1–D2.10). D2.1–D2.8 are complete. The remaining two map to the current phases: D2.9 (dashboard) → Phase B, D2.10 (end-to-end validation) → Phase A. Part 2 is therefore backend-complete; it is fully closed once Phase A closeout and Phase B finish.

Naming note. Earlier entries reused labels such as "Part 1" and "Part 3 — Production Security". To avoid confusion with Part 1 (Observability), these are now grouped under Part 3 as: Remediation API Integration, Phase 1 (P1.x), Phase 2 (P2.x) and Phase 3 (PH3.x). Milestone IDs are unchanged.

Latest automated regression
Item	Value
Command	python -m pytest .\tests -q
Result	844 passed, 17 warnings
Date	28 November 2026 (PH3.2 closeout)
Failures	0

Warnings are dependency deprecations (Starlette/httpx, AnyIO BlockingPortal, SQLAlchemy datetime.utcnow()). No full regression has been recorded for the PH3.3 implementation update.

Test-count history
Point	Result
End of Part 1	112 passed
After D2.3	173 passed, 6 warnings
After D2.8 / Phase A	308 passed, 6 warnings
After P3.1	335 passed, 6 warnings
After P3.2	355 passed, 6 warnings
After P3.3	411 passed, 6 warnings
After P3.4	466 passed, 6 warnings
After P3.5.3	495 passed, 11 warnings
After P3.5.4	506 passed, 17 warnings
After P3.5.5	519 passed, 17 warnings
After P3.5.6	525 passed, 17 warnings
After Remediation API Integration	629 passed, 17 warnings
After P1.2	644 passed, 17 warnings
After P1.3 / P1.4	655 passed, 17 warnings
After P1.5	671 passed, 17 warnings
After P2.7 / P2.8	801 passed, 17 warnings
After PH3.2	844 passed, 17 warnings

The P3.6 closeout recorded a focused rollback regression (84 passed) but no full-suite count.

2. Part 1 — Observability Foundation

Status: Complete

Milestone	Description	Status
M1	Project Foundation	Complete
M2	PostgreSQL, SQLAlchemy, Alembic	Complete
M3	Redis Integration	Complete
M4	OpenTelemetry Foundation	Complete
M5	Telemetry Ingestion API	Complete
M6	Telemetry Normalization	Complete
M7	Telemetry Correlation	Complete
M8	Service Topology and Neo4j	Complete
M9	Basic Anomaly Detection	Complete

Output: trace, log, and metric ingestion; persistent storage; normalized events; cross-signal correlation; service dependency topology; basic anomaly detection; dashboard telemetry endpoints.

Final verification (2026-10-12): 112 full tests and 18 focused ingestion/topology tests passed; dashboard showed three services and two dependencies (synthetic api-gateway → demo-payment-service); Neo4j upsert regression verified (one node per service, earliest first_seen, latest last_seen preserved).

Part 1 limitations (synthetic spans, unverified real HTTP tracing) were addressed by Phase A1. 3. Part 2 — AI Root Cause Intelligence

Status: D2.1–D2.8 complete

Milestone	Description	Status
D2.1	RCA Backend Foundation	Complete
D2.2	Incident and Event Correlation	Complete
D2.3	Service Dependency Graph Integration	Complete
D2.4	Temporal Analysis	Complete
D2.5	Causal Inference and Root-Cause Ranking	Complete
D2.6	Evidence and Confidence Scoring	Complete
D2.7	Graph RAG and Explanations	Complete
D2.8	RCA API and Asynchronous Job Processing	Complete

A topology API (GET /dashboard/topology) was also delivered during Part 2 and is not a separate roadmap milestone. It returns service nodes and edges from Neo4j, returns HTTP 503 when Neo4j is unavailable, and was verified live (HTTP 200, 4 services, 2 dependencies; 3 focused and 13 regression tests passed). Earlier notes labelled it "D2.4"; that label is retired so that D2.4 = Temporal Analysis matches the original plan.

3.1 Key decisions carried forward
Decision	Detail
Incident time validation	IncidentContext rejects equal or reversed windows, naive timestamps, and whitespace-only service names
Evidence completeness	AVAILABLE: useful evidence retrieved. PARTIAL: some evidence, but an expected source failed. NONE: no usable evidence. Empty correlations or topology alone are not a retrieval failure
Correlation ≠ causation	Correlation strengths describe rule quality, not causal confidence; ranking evaluates hypotheses separately
Provenance	Original event_id and correlation IDs are preserved so diagnoses stay traceable
Candidates	Remain HYPOTHESIS unless a separate verification mechanism justifies otherwise
Scoring	Rule-based, explainable score (no ML before controlled-fault data). Scores are ranking scores, not calibrated probabilities
3.2 D2.3 — Dependency graph integration
get_incident_topology() retrieves the incident service and related services within 2 hops, capped at 100 services.
topology_analysis.py provides upstream dependency and downstream impact traversal (default depth 2, cycle-safe, deterministic order).
IncidentEvidence carries topology, upstream_dependencies, downstream_impact; topology failure is recorded in unavailable_sources without discarding telemetry.
Graph direction: A -[:DEPENDS_ON]-> B means A depends on B.
Verification: 21 focused tests; 173 full regression.
Limitation: Neo4j retrieval tests use mocks; the depth and service caps do not strictly bound Neo4j query work.
3.3 D2.5 — Ranking design (as approved)
Signal	Weight
Trace evidence	25%
Temporal consistency	25%
Topology relevance	20%
Log evidence	15%
Metric / anomaly evidence	15%
$$S_{\text{base}} = 0.25T + 0.25A + 0.20D + 0.15L + 0.15M, \qquad S_{\text{final}} = \max(0,\, S_{\text{base}} - P)$$

P is a bounded penalty for contradictory evidence. Weights are starting values, not validated constants. Missing signals are recorded as limitations, never scored as evidence against a candidate. The engine (rca_engine.py) consumes an existing IncidentEvidence and does not query telemetry or Neo4j itself.

Open item: confirm that the implemented weights and penalty rules match this design, and update this section if they changed.

3.4 D2.8 — Asynchronous RCA validation
Check	Result
POST /rca/jobs	Job accepted
Job ID	7419fbdd-d5ff-4c7e-a95c-47818d2de992
Incident ID	e4ed874d-a96d-4ef0-bd9d-0fdaab923b99
Final job status	COMPLETED
Evidence status	AVAILABLE
Telemetry events retrieved	14
Candidates	2
Topology context	Nodes and dependency relationships included
Redis consumer group pending count	0

The temporal analysis returned UNCLASSIFIED for events because no anomaly timestamp was supplied. This is a known input limitation, not a failed job.

Async worker infrastructure

Redis Streams job queue; consumer group tracerca-rca-workers.
Separate RCA worker process; initializes Redis and Neo4j connections and closes them on shutdown.
Job lifecycle: queued, running, completed, failed.
4. Phase A — End-to-End Integration Validation

Status: Integration checks completed; documentation closeout pending

Check	Status
A1. Distributed trace propagation	Verified
A2. Dashboard telemetry visibility	Verified
A3. Controlled fault injection	Verified
A4. Synchronous RCA	Verified (single controlled fault)
A5. Asynchronous RCA	Verified
A6. Full automated regression	Passed — 308
A1. Distributed trace propagation

Testbed: Order Service and Payment Service.

Item	Value
Order ID	6b0e37ea-2a5a-4773-a2f3-42096a9302be
Payment ID	9bc81b91-e79f-487c-9050-a37444218a64
Trace ID	c4ba6a9d5f96fd45eef930b7925356ba
Trace records	16 (11 order-service spans, 5 payment-service spans)

Shared trace ID across both services; no duplicate span IDs; no missing parent spans; parent-child propagation verified across the service boundary.

A2. Dashboard telemetry visibility

Overview returned 419 events (311 traces, 68 logs, 40 metrics), 2 services, and 21 historical error traces. The frontend showed both services and their dependency relationship.

A3. Controlled fault injection

Payment Service was intentionally stopped while Order Service kept running, then an order was submitted.

Item	Value
Order ID	4d4a328b-580d-4d3f-96a2-13480c7de6ce
Trace ID	f93004bb912baf51964634affc3b2dfd
Product	tracerca-fault-test
HTTP status	502
Exception	httpx.ConnectError: All connection attempts failed

Captured: trace spans for the failed request, log ID 622 (payment connection failure), metric ID 621 (orders.failures=1). Payment Service was restarted and its health endpoint verified.

A4. Synchronous RCA
Item	Value
Incident ID	c91c31a8-ea09-4d82-9c0c-0971a31498e5
Evidence status	AVAILABLE
Telemetry events	14
Correlations	91
Investigation status	CANDIDATES_FOUND
Ranking	Payment Service ranked above Order Service

The ranking matches the known fault: Payment Service was unavailable while Order Service recorded the downstream connection failure. This is one controlled fault, one run; Top-k accuracy, repeatability, and additional fault types (e.g., latency spikes) have not been measured.

A5. Asynchronous RCA

Job submitted over HTTP, processed by the worker, status COMPLETED, evidence AVAILABLE, 14 events, 2 candidates, topology included, Redis pending count 0.

A6. Full automated regression

python -m pytest -q → 308 passed, 6 warnings in 17.58 s (30 October 2026).

Phase A closeout checklist
[x] Distributed trace propagation verified
[x] Dashboard telemetry visibility verified
[x] Controlled service failure captured
[x] Synchronous RCA verified
[x] Asynchronous RCA verified
[x] Redis pending jobs checked
[x] Full regression passed
[ ] README and progress documentation reviewed and repaired
[ ] Final documentation consistency check
[ ] Phase A formally closed in project tracker
5. Phase B — RCA Dashboard UI

Status: In Progress — B2–B8 complete

Milestone	Description	Status	Date
B1	(not recorded in this tracker)	Not recorded	—
B2	RCA Dashboard Layout and Navigation	Complete	2026-10-30
B3	Incident Management Interface	Complete	2026-10-30
B4	RCA API Integration	Complete	2026-10-30
B5	Root-Cause Candidate Dashboard	Complete	Not recorded
B6	Evidence and Confidence Visualization	Complete	2026-10-30
B7	Service Topology and Dependency Visualization	Complete	2026-10-30
B8	Graph RAG Explanation Interface	Complete	Not recorded
B9	—	Deferred (open)	—
B10	—	Deferred (open)	—
B11	Frontend/Backend Integration Testing	Next planned	—
B12	Regression and Quality Verification	Next planned	—
B13	—	Deferred (open)	—
B14	—	Deferred (open)	—

Phase-wide open verification gap: populated candidate cards (B5), candidate/confidence cards (B6) and candidate explanation cards (B8) have not been verified against a real candidate-producing RCA response through the UI. Recent real investigations returned INSUFFICIENT_EVIDENCE with zero candidates.

Scope boundary: Part 3 Auto-Healing is not part of Phase B.

B2 — RCA Dashboard Layout and Navigation: COMPLETE (2026-10-30)

Objective: Desktop-oriented dashboard layout with navigation, live backend status, service topology visualization, and dependency direction indicators.

Implementation

Reusable AppShell layout with sidebar navigation and topbar.
Sidebar links: Overview, Services, Service Topology, Telemetry Events; backend, PostgreSQL and Neo4j connection indicators. RCA investigations and Auto-Healing kept as future-work areas.
Topbar system connection status and manual refresh.
Existing APIs preserved: GET /dashboard/overview, GET /dashboard/services, GET /dashboard/topology; automatic refresh every 15 seconds.
Directional dependency arrows using the existing contract: source_service = dependent service, target_service = service it depends on (source → target).

Topology data cleanup

Investigated an unwanted string service node; traced to five generic placeholder telemetry records in PostgreSQL (2 traces, 2 logs, 1 metric).
The Neo4j node had zero relationships; only that isolated Neo4j Service node was removed. All five PostgreSQL records were preserved.
Dashboard topology now returns four services and three dependency relationships.

Components created: frontend/src/components/layout/sidebar.tsx, topbar.tsx, app-shell.tsx

Verification	Result
npx tsc --noEmit	PASS
npx eslint .	PASS
npm run build	PASS
Dashboard topology API	PASS
Placeholder node removal	PASS
Four services / three dependencies	PASS
Dependency arrows	Visually verified

No new backend API contracts were introduced. No incident-history API was added.

B3 — Incident Management Interface: COMPLETE (2026-10-30)

Implementation

Dedicated Incident Investigations page with service name, start and end time inputs; timestamps converted to UTC ISO format.
Asynchronous RCA job submission and status polling every two seconds.
Displays job ID, incident ID, investigation and evidence statuses, ranked candidates, ranking scores, confidence, supporting evidence, limitations, and disclaimers that candidates are not proven root causes.
Route-aware sidebar highlighting and topbar titles.

Files: created frontend/src/app/incidents/page.tsx; updated sidebar.tsx, topbar.tsx.

APIs used: POST /rca/jobs, GET /rca/jobs/{job_id}, GET /dashboard/overview, GET /dashboard/services, GET /dashboard/topology. No new endpoints.

End-to-end verification: the first order-service investigation used a window without telemetry and correctly returned INSUFFICIENT_EVIDENCE. A second run with the correct window returned:

Field	Result
Job status	COMPLETED
Investigation status	CANDIDATES_FOUND
Evidence status	AVAILABLE
Rank 1	payment-service — score 67.0, confidence 25% (LOW)
Rank 2	order-service — score 25.0, confidence 62.5% (MODERATE)

The investigation identified a payment-service connection failure in order-service telemetry. Results were presented as ranked candidates, not proof of causation.

Verification	Result
TypeScript / ESLint (zero warnings) / production build	PASS
/incidents route, job submission, polling, result presentation	PASS
Candidate, confidence and evidence presentation	PASS
Real RCA investigation	PASS

Limitations: no incident-history listing (no backend endpoint); ranking and confidence values are not guarantees of causation; missing telemetry can yield insufficient evidence.

B4 — RCA API Integration: COMPLETE (2026-10-30)

Implementation (frontend/src/app/incidents/page.tsx, backed up before changes)

Runtime validation of RCA submission and job-status responses.
Sequential setTimeout polling replacing setInterval; no overlapping requests.
AbortController cancellation of in-flight requests; timer cleanup.
Improved invalid-response handling; backend error details preserved; UTC conversion and incident validation preserved.

APIs verified: POST /rca/jobs, GET /rca/jobs/{job_id}, POST /rca/analyze. No new routes or dependencies.

Integration results

Backend health: PASS; database connected.
Overview: 637 events (399 traces, 134 logs, 104 metrics); 7 services reported.
Topology: 4 services, 3 dependencies.
Whitespace-only service name rejected with HTTP 422.
Real async RCA for payment-service, window 2026-10-30T04:40:00Z–04:46:00Z: job COMPLETED, evidence AVAILABLE, investigation INSUFFICIENT_EVIDENCE, 1 event, 0 candidates, error null.
Verification	Result
Backend regression	308 passed, 6 warnings
TypeScript / ESLint / production build	PASS
Routes / and /incidents	PASS
Submission, polling, response validation	PASS
Invalid request (HTTP 422)	PASS
Real RCA integration	PASS

Limitations: a completed job does not guarantee candidates; AVAILABLE evidence does not guarantee sufficient evidence; ranking scores are heuristic.

B5 — Root-Cause Candidate Dashboard: COMPLETE (date not recorded)

Implementation (frontend only, frontend/src/app/incidents/page.tsx)

Ranked candidate cards with heuristic ranking score bars and score breakdown.
Evidence confidence score and level; six evidence-quality dimensions (missing dimensions shown as not assessed).
Supporting and contradictory evidence references, resolved summaries, unresolved evidence IDs.
Ranking explanations, candidate/confidence/investigation limitations, RCA disclaimer, honest no-candidates state.

No backend, algorithm or dependency changes. Ranking scores are not probabilities; confidence describes evidence strength, not probability of causation.

Real validation: payment-service — COMPLETED, AVAILABLE, INSUFFICIENT_EVIDENCE, 1 event, 0 candidates; no-candidates state shown correctly.

Verification	Result
TypeScript / ESLint / production build	PASS
Routes / and /incidents	PASS
Browser loading, no-candidates state, investigation form	PASS
Candidate-rich UI compilation	PASS
Populated candidate cards in browser	NOT PERFORMED — no real candidate returned
B6 — Evidence and Confidence Visualization: COMPLETE (2026-10-30)

Implementation

Incident-level Evidence Overview: total telemetry, trace, log, metric and observed-service counts.
Telemetry and topology source availability; three-state telemetry availability (Available, No events, Unavailable) distinguishing empty results from retrieval failures.
Correlation counts and type breakdown; temporal classifications and anomaly timestamp; temporal limitations and unavailable sources.
B5 candidate and confidence presentation preserved.

Runtime verification

Populated investigation: AVAILABLE, 68 events (50 traces, 12 logs, 6 metrics), 2 services, 299 correlations, 68 unclassified events.
Empty-evidence investigation: NONE, 0 events, 0 correlations.
Empty candidate result: INSUFFICIENT_EVIDENCE.
TypeScript, ESLint, production build, route generation: PASS.

Limitation: populated candidate/confidence cards were not runtime-tested (zero candidates returned).

B7 — Service Topology and Dependency Visualization: COMPLETE (2026-10-30)
Sub-milestone	Description	Status
B7.1	Frontend and backend topology audit	Complete
B7.2	Topology data contracts and page foundation	Complete
B7.3	Interactive SVG dependency graph	Complete
B7.4	Service selection and dependency details	Complete
B7.5	Dashboard and sidebar integration	Complete
B7.6	Loading, error and empty-state handling	Complete
B7.7	Integration and regression verification	Complete
B7.8	Documentation and formal closeout	Complete

Files: created frontend/src/app/services/page.tsx; modified sidebar.tsx, topbar.tsx.

Features: dedicated /services page; live integration with /dashboard/topology, /dashboard/services, /dashboard/overview; interactive SVG graph with dynamic nodes and directed arrows; selected-service and connected-dependency highlighting; details panel with telemetry statistics, first/last seen and dependency details; telemetry-only service listing; manual refresh; loading, error and empty states.

Verification: TypeScript, ESLint, production build, /services route, live rendering, selection, dependency direction, details panel, refresh — all PASS. Live topology: 4 nodes, 3 edges, 7 service-statistics entries, 3 telemetry-only entries.

No new graph library or backend endpoint. Dependency relationships are not treated as proof of causation.

B8 — Graph RAG Explanation Interface: COMPLETE (date not recorded)
Sub-milestone	Description	Status
B8.1	Backend Graph RAG and explanation contract audit	Complete
B8.2	Frontend explanation data models and API integration audit	Complete
B8.3	Explanation interface foundation	Complete
B8.4	Graph context and dependency explanation	Complete
B8.5	Supporting and contradictory evidence visualization	Complete
B8.6	Reasoning, limitations and confidence interpretation	Complete
B8.7	Integration and regression verification	Complete
B8.8	Documentation and milestone closeout	Complete

Implementation: existing Graph RAG explanation response integrated into the incident dashboard; typed explanation and graph-context models; supporting/contradictory evidence cards; temporal context; dependency paths and graph interpretations; candidate interpretation, ranking reasons, confidence explanations; candidate- and investigation-level limitations. Distinction between ranking score, evidence confidence and causal proof preserved.

Check	Result
TypeScript / ESLint / production build / route generation	PASSED
Real async RCA job and worker processing	PASSED
Frontend/backend integration, empty-candidate behaviour	PASSED
python -m pytest -q	308 passed, 6 warnings in 11.82 s

Real job: ID ad91efab-71fe-46a0-a29e-2db99a5c379e, incident a3134e6f-faad-49db-ba05-e1d16f5b4440 — COMPLETED, AVAILABLE, 1 event, 0 correlations, topology and temporal analysis available, INSUFFICIENT_EVIDENCE, 0 candidates, 0 explanations. The frontend displayed the evidence summary correctly using the equivalent IST window.

Limitation: populated explanation cards remain unverified against a real candidate-producing response. The empty state did not fabricate explanations.

6. Part 3 — Auto-Healing and Production

Status: In Progress

Part 3 contains the original auto-healing milestones (P3.1–P3.8) and a production track that was added afterwards (Remediation API Integration, Phase 1, Phase 2, Phase 3).

6.1 Auto-healing milestone status
Milestone	Scope	Status
P3.1	Remediation Recommendation Engine	Complete
P3.2	Policy and Safety Validation	Complete (2026-11-23)
P3.3	Human Approval Workflow	Complete (auth dependency since resolved by Phase 1)
P3.4	Controlled Remediation Execution	Complete
P3.5	Post-Remediation Health Checks	Complete
P3.6	Rollback Support	Complete
P3.7	Audit Logging	Not started
P3.8	Production Deployment Hardening	Not started (trusted authentication item delivered by Phase 1)
6.2 Production track status
Track	Scope	Status
Remediation API Integration	13 remediation API routes (recorded earlier as "Part 1 — Backend API Integration")	Complete
Phase 1 (P1.1–P1.6)	Trusted Authentication and Authorization	Complete
Phase 2 (P2.1–P2.8)	Generic Recovery Architecture	Complete (2026-11-28)
Phase 3 (PH3.x)	Real Service Recovery Integration	In Progress
6.3 P3.1 — Remediation Recommendation Engine: COMPLETE
Step	Scope	Status
P3.1.1	Requirements and Contracts	Complete
P3.1.2	Remediation Strategy Catalog	Complete
P3.1.3	Root-Cause Candidate Classification	Complete
P3.1.4	Recommendation Generation	Complete
P3.1.5	Priority, Confidence, Risk and Impact Assessment	Complete
P3.1.6	Structured Remediation Plan	Complete
P3.1.7	RCA Execution Service Integration	Complete
P3.1.8	Unit Test Coverage	Complete
P3.1.9	API and Worker Integration Tests	Complete
P3.1.10	Full Regression Verification	Complete
P3.1.11	Documentation	Complete
P3.1.12	Formal Milestone Closeout	Complete

Implementation

Structured remediation domain models and response schemas; immutable strategy catalog.
Deterministic candidate classification, including ambiguous and unsupported cases.
Recommendation generation from RCA candidates and strategy mappings.
Risk, impact, confidence and priority assessment without treating ranking scores as severity.
Structured remediation plans integrated into the RCA execution service and preserved through sync responses and async worker results.
Verification	Result
Remediation-focused tests	27 passed
RCA execution service, API and worker integration	16 passed, 2 warnings
Full regression (python -m pytest -q)	335 passed, 6 warnings in 22.79 s
Python compilation	Passed
Documentation	docs/Healing_Engine

Boundaries: advisory only; no commands executed; no infrastructure authorization; execution status remains NOT_EXECUTED.

6.4 P3.2 — Policy and Safety Validation: COMPLETE (2026-11-23)

Objective: policy-validation layer between recommendations (P3.1) and human approval (P3.3).

Step	Implementation	Status
P3.2.1	Policy Validation Models and Contracts	Complete
P3.2.2	Default Policy Configuration	Complete
P3.2.3	Recommendation Policy Evaluator	Complete
P3.2.4	Strategy Allowlist and Catalog Validation	Complete
P3.2.5	Evidence, Verification, Confidence and Risk Checks	Complete
P3.2.6	Action and Rationale Integrity Validation	Complete
P3.2.7	Incident-Level Policy Validation Service	Complete
P3.2.8	RCA Execution Service and API Integration	Complete
P3.2.9	Policy Unit and Integration Testing	Complete
P3.2.10	Full Regression Testing and Documentation	Complete

Files: backend/app/telemetry/remediation_policy_models.py, remediation_policy_config.py, remediation_policy_evaluator.py, remediation_policy_service.py; tests/test_remediation_policy.py

Decisions: ELIGIBLE_FOR_APPROVAL (may enter P3.3), INVESTIGATION_ONLY, BLOCKED.
Plan statuses: VALIDATED, PARTIALLY_BLOCKED, BLOCKED, NO_RECOMMENDATIONS.

Safety controls: strategy allowlist; catalog consistency; category/type consistency; restrictions on unsupported/ambiguous recommendations; verified-RCA requirement; high-confidence requirement; available-evidence requirement; high-risk blocked by default; exact action/rationale integrity; configurable blocked services; fail-closed on invalid policy data; explicit non-execution guarantees (execution_authorized = False, NOT_EXECUTED).

Policy validation runs after plan construction and its result is included in the RCA API response.

Verification	Result
Policy-focused tests	20 passed
Combined remediation and RCA integration	50 passed, 2 warnings
Full regression	355 passed, 6 warnings, 0 failures

Limitations: environment-level restrictions deferred until target-environment metadata exists; policy validation does not replace approval or execution-time checks.

6.5 P3.3 — Human Approval Workflow: COMPLETE
Step	Implementation	Status
P3.3.1	Requirements and Approval Contracts	Complete
P3.3.2	Approval Data Models and Schemas	Complete
P3.3.3	Approval State Machine and Transitions	Complete
P3.3.4	Approver Identity and Authorization Contract	Complete (provider delivered by Phase 1)
P3.3.5	Approval and Rejection Handling	Complete
P3.3.6	Expiration and Timeout Handling	Complete
P3.3.7	Duplicate and Conflicting Decision Prevention	Complete
P3.3.8	RCA Approval Integration Service	Complete
P3.3.9	Unit, Integration and Regression Testing	Complete
P3.3.10	Documentation and Formal Closeout	Recorded as pending; superseded by Part 3 update (2026-11-26)

Files

DB and migration: backend/app/db/remediation_approval.py, backend/alembic/versions/5b7b891392d0_add_remediation_approval_requests.py
Workflow: backend/app/telemetry/remediation_approval_schemas.py, _state_machine.py, _auth.py, _service.py, _expiration.py, _persistence.py, _integration.py
Tests: tests/test_remediation_approval_state_machine.py, _auth.py, _service.py, _expiration.py, _persistence.py, _integration.py

States: PENDING, APPROVED, REJECTED, EXPIRED, CANCELLED. Only PENDING can transition; terminal states are immutable.

Rules: only ELIGIBLE_FOR_APPROVAL recommendations generate requests; server-generated identifiers only; trusted ApprovalPrincipal with remediation:approve; decisions record subject, timestamp and optional reason; expired requests cannot be approved; DB uniqueness prevents duplicates; transaction locking prevents conflicting decisions.

Table: remediation_approval_requests (migration 5b7b891392d0).

Verification	Result
State machine	13 passed
Authorization contract	7 passed
Approval service	10 passed
Expiration	11 passed
Persistence	4 passed
Integration	11 passed
Combined P3.3	56 passed
Full regression	411 passed, 6 warnings in 23.40 s
Boundaries: approval does not execute or independently authorize remediation; execution_authorized = False; NOT_EXECUTED.

6.6 P3.4 — Controlled Remediation Execution: COMPLETE
Step	Scope	Status
P3.4.1	Architecture Inspection	Complete
P3.4.2	Execution Models and Lifecycle Contracts	Complete
P3.4.3	Execution Persistence Model and Migration	Complete
P3.4.4	Execution Persistence Service (linkage, uniqueness, idempotency)	Complete
P3.4.5	Execution Authorization Gate	Complete
P3.4.6	Handler Registry and Controlled Execution	Complete

Lifecycle: PENDING → AUTHORIZED → RUNNING → SUCCEEDED / FAILED; cancellation from PENDING and AUTHORIZED.

Safety controls

Approval is necessary but not sufficient; remediation:execute required.
Approval status, expiry, authorization metadata and policy version validated; snapshot checked; active policy re-evaluated.
Immutable allowlisted handler registry; no client registration.
RUNNING committed before handler invocation; no row locks held during execution.
Failures persisted with bounded generic errors; no automatic retries; concurrent attempts cannot double-invoke.
No shell commands, Python execution, real restarts or infrastructure changes.

Registry: SERVICE_AVAILABILITY_RECOVERY → simulated_service_recovery (deterministic simulation).

Verification	Result
P3.4 focused	55 passed
Full regression	466 passed, 6 warnings in 15.69 s
Alembic check	No new upgrade operations detected

Open: crash recovery for executions left in RUNNING needs an explicit reconciliation design and must not silently retry.

6.7 P3.5 — Post-Remediation Health Checks: COMPLETE

Detailed records exist for P3.5.3–P3.5.6. P3.5.1–P3.5.2 are recorded as complete in the P3.5.6 closeout; their detailed entries are not preserved in this tracker.

P3.5.3 — Baseline Health Evidence Collection: COMPLETE
backend/app/telemetry/health_baseline_collector.py — collect_baseline_health_evidence().
Window: default 15 min, range 1–1440 min; interval [window_start, execution.started_at).
Validates execution, approval linkage, references and authorization snapshot; derives affected service from the approved recommendation.
Measurements: classified span count, error spans, error rate, average and P95 duration; metrics grouped by name (count, average, latest). Logs not used as primary quantitative signal.
Classification: AVAILABLE, PARTIAL, INSUFFICIENT.
Tests: tests/test_health_baseline_collector.py (11 passed), tests/test_health_baseline_integration.py (1 passed).
Full regression: 495 passed, 11 warnings in 14.50 s. Alembic: no new operations.
P3.5.4 — Post-Remediation Health Evidence Collection: COMPLETE
backend/app/telemetry/health_post_remediation_collector.py — collect_post_remediation_health_evidence().
Only for SUCCEEDED executions with timezone-aware completed_at.
Window (completed_at, completed_at + window_minutes], default 15 min, 1–1440; rejected until the window has fully elapsed.
Read-only; same measurements and classification as baseline.
Tests: unit 10 passed, PostgreSQL integration 1 passed.
Full regression (python -m pytest -v): 506 passed, 17 warnings in 14.65 s. Alembic: no new operations.
P3.5.5 — Health Comparison and Recovery Assessment: COMPLETE
backend/app/telemetry/health_comparison_schemas.py, health_comparison.py; tests/test_health_comparison.py.
Relative comparison of error rate, average latency, P95 latency; metric directions LOWER_IS_BETTER, HIGHER_IS_BETTER, UNKNOWN (UNKNOWN → NOT_CLASSIFIED, excluded from overall status).
Outcomes: IMPROVED, WORSENED, UNCHANGED, UNAVAILABLE, NOT_CLASSIFIED.
Overall: HEALTHY (all three comparable, no regression, complete evidence), DEGRADED, UNHEALTHY (all three worsen with complete evidence), INSUFFICIENT_DATA.
Handles missing measurements, partial evidence, zero baselines, mismatched services, overlapping windows.
Focused: 53 passed, 11 warnings. Full regression: 519 passed, 17 warnings in 14.03 s. Migration head 09ab1c209b15.
P3.5.6 — Verification Result Persistence: COMPLETE
backend/app/db/health_verification.py, backend/app/telemetry/health_verification_persistence.py; tests test_health_verification_persistence.py, test_health_verification_persistence_edges.py.
Table health_verification_records: FK to execution (ON DELETE RESTRICT), unique uq_health_verification_execution, status checks, indexes on incident, status, evaluation time.
Only successful executions; linkage and snapshot validated; identical retries idempotent; conflicting results rejected; rollback on failure.
Migration a593b512207c (parent 09ab1c209b15).
Focused P3.5: 59 passed, 11 warnings. Full regression: 525 passed, 17 warnings in 18.42 s.

Interpretation: HEALTHY means no observed regression against the collected baseline under these rules. It does not prove absolute production health or SLO compliance.

6.8 P3.6 — Rollback Support: COMPLETE

Objective: separate, controlled, human-authorized rollback lifecycle for successful executions whose health verification is DEGRADED or UNHEALTHY. The original execution and its health verification remain immutable.

Step	Scope	Status
P3.6.1	Architecture Inspection	Complete
P3.6.2.1	Rollback Architecture and Design	Complete
P3.6.2.2	Rollback Schemas (remediation_rollback_schemas.py) — 15 tests	Complete
P3.6.2.3	Rollback State Machine (remediation_rollback_state_machine.py) — 20 tests	Complete
P3.6.2.4	Rollback Database Model (backend/app/db/remediation_rollback.py) — 9 tests	Complete
P3.6.2.5	Migration aaee4c698063 (parent a593b512207c)	Complete
P3.6.3.1	Eligibility Assessment (remediation_rollback_eligibility.py) — 12 tests	Complete
P3.6.3.2	Rollback Authorization (remediation_rollback_authorization.py) — 8 unit + 8 integration	Complete
P3.6 remaining	Persistence orchestration, controlled compensation execution, result persistence, failure handling, idempotency and concurrency verification	Complete

Lifecycle: PENDING → AUTHORIZED / CANCELLED; AUTHORIZED → RUNNING / CANCELLED; RUNNING → SUCCEEDED / FAILED.

Eligibility: original execution SUCCEEDED with timezone-aware completion; valid approval/execution linkage and snapshot; persisted verification DEGRADED or UNHEALTHY; allowlisted, consistent compensation handler; no existing rollback. Eligibility is read-only and does not authorize.

Authorization: dedicated remediation:rollback permission (independent of approve/execute); trusted principal; rollback PENDING; linkage, verification and snapshot revalidated; locks taken in order execution → rollback → verification; persists authorizing principal and timestamp.

Execution: dedicated compensation handler registry; RUNNING persisted before invocation; success/failure persisted; no automatic retries; health revalidated immediately before execution (rollback rejected if health recovered); simulation-only handler.

Tests: test_remediation_rollback_schemas.py, _state_machine.py, _model.py, _eligibility.py, _authorization.py, _authorization_integration.py, _persistence.py, _execution_service.py.

Final P3.6 regression: 84 passed in 9.75 s.

Verified scenarios: successful authorization and execution; persisted success and failure; unauthorized/pending execution rejection; duplicate execution prevention; repeated authorization rejection; concurrent authorization protection; health recovery blocking execution; simulation-only execution.

Out of scope: real infrastructure restoration, automatic retries, interrupted-execution recovery.

6.9 P3.7 — Audit Logging: NOT STARTED

Planned: audit events for recommendations, policy decisions, approval requests/decisions, execution authorization and lifecycle, health verification, rollback request/authorization/execution, failures and cancellations; actor and timestamp attribution; correlation IDs; structured persistence; integrity and access controls; retrieval and verification; tests and closeout. Audit records must not expose secrets or credentials.

6.10 P3.8 — Production Deployment Hardening: NOT STARTED

Planned: production configuration; secrets management; API security; network and service access restrictions; database security and migration readiness; Redis and Neo4j operational configuration; container and deployment hardening; health and readiness checks; logging and monitoring; resilience; resource limits and timeouts; operational recovery procedures; deployment documentation; security and integration testing; final production-readiness assessment.

Trusted authentication and authorization integration, originally listed here, was delivered by Phase 1 (§6.12).

Real infrastructure-changing remediation must remain disabled until its execution, authorization, verification and rollback controls are explicitly designed, secured and tested.

6.11 Remediation API Integration: COMPLETE

(Recorded earlier as "Part 1 — Backend API Integration".)

Step	Description	Status
1.1	Inspect remediation services and persistence	Complete
1.2	Inspect schemas and API contracts	Complete
1.3	Recommendation API integration	Complete
1.4	Approval API implementation	Complete
1.5	Execution API implementation	Complete
1.6	Health verification API implementation	Complete
1.7	Rollback API implementation	Complete
1.8	FastAPI router registration	Complete
1.9	API integration tests	Complete

Verification: focused API tests 20 passed; full regression 629 passed, 17 warnings, 0 failures; all 13 remediation routes verified in OpenAPI; routes failed closed (HTTP 503) until trusted authentication was integrated in Phase 1.

6.12 Phase 1 — Trusted Authentication and Authorization: COMPLETE
Milestone	Description	Status
P1.1	(detailed record not preserved in this tracker)	Complete
P1.2	Trusted Token Verification	Complete
P1.3	Principal Construction and Permission Authorization	Complete
P1.4	Remediation API Integration and Resource-Level Authorization	Complete
P1.5	Security Regression and Abuse Testing	Complete
P1.6	Documentation and Security Closeout	Complete
P1.2 — Trusted Token Verification
backend/app/core/supabase_auth.py; PyJWT with cryptographic support.
ES256 only; keys resolved via configured Supabase JWKS with caching/refresh (PyJWKClient).
Validates signature, issuer, audience, expiration and UUID subject; rejects malformed tokens, unsupported algorithms, missing kid, invalid signatures and unknown keys.
Distinguishes invalid credentials from unavailable key verification; fails closed on incomplete configuration.
Returns immutable VerifiedSupabaseIdentity only after verification.
Tests: tests/test_supabase_auth.py 15 passed. Full regression: 644 passed, 17 warnings. py_compile and compileall passed.
No live key-rotation exercise performed.
P1.3 — Principal Construction and Permission Authorization
backend/app/core/remediation_principal.py; tests/test_remediation_principal.py.
Builds ApprovalPrincipal only from VerifiedSupabaseIdentity and a server-side UUID operator allowlist; fails closed on missing/empty/malformed allowlist; immutable frozenset permissions.
Operator permissions: remediation:read, remediation:approve, remediation:execute, remediation:rollback (single trusted operator, ADR-001; no separation of duties).
Focused: 33 passed in 2.54 s. Full regression: 655 passed, 17 warnings in 52.76 s.
P1.4 — Remediation API Integration and Resource-Level Authorization
backend/app/api/dependencies/remediation_auth.py; integrated into remediation_approvals.py, remediation_executions.py, remediation_rollbacks.py, remediation_health.py. Placeholder require_trusted_* dependencies removed.
API Operation	Required Permission
Create / decide approval	remediation:approve
Create / authorize / execute remediation	remediation:execute
Create health verification	remediation:execute
Create / authorize / execute rollback	remediation:rollback
Read approval, execution, health verification, rollback	remediation:read
Focused: 53 passed. Full regression: 655 passed, 17 warnings in 26.71 s.
Resource scope: single trusted operator; no multi-tenant ownership.
P1.5 — Security Regression and Abuse Testing
tests/test_remediation_auth_dependencies.py: missing Bearer → 401 with challenge; invalid token → 401; non-allowlisted → 403; auth/JWKS/operator configuration failures → 503; permissions independently enforced; client identity dictionaries rejected.
Focused: 16 passed. Full regression: 671 passed, 17 warnings in 25.20 s. Mocked auth boundaries; no live remediation.
P1.6 — Documentation and Security Closeout
Updated docs/architecture/ADR-001-trusted-authentication-and-authorization.md (ES256, issuer/audience, JWKS, rotation, allowlist, permissions, single-operator limitation).
README security boundaries and authentication section updated; .env.example contains required Supabase variables; no secrets in documentation.
git diff --check: no whitespace errors (line-ending warnings only).

Remaining limitations: single trusted operator; no separation of duties; no multi-user ownership or tenant isolation; operator UUID allowlist must be configured before use.

6.13 Phase 2 — Generic Recovery Architecture: COMPLETE (2026-11-28)
Milestone	Description	Status
P2.1	(detailed record not preserved in this tracker)	Complete
P2.2	Recovery Domain Contracts	Complete
P2.3	Service Capability Registry	Complete
P2.4	Recovery Adapter Interface	Complete
P2.5	Adapter Registry and Resolution	Complete
P2.6	Recovery Execution Orchestration Boundary	Complete
P2.7	Reliability and Safety Controls	Complete
P2.8	Regression, Documentation and Closeout	Complete
P2.2 — Recovery Domain Contracts

RecoveryRequest, RecoveryExecutionContext, RecoveryCapability, RecoveryResult, RecoveryStatus, RecoveryOutcome, RecoveryError, RecoveryErrorCategory, RecoveryTimeoutConfig, RecoveryExecutionMetadata. Tests: tests/test_recovery_domain_schemas.py — 73 passed in 1.22 s (step 7 validation: 16/16). Contracts do not authorize or execute; retryability metadata does not authorize retries.

P2.3 — Service Capability Registry

backend/app/telemetry/recovery_capability_registry.py — immutable ServiceCapabilityRegistration, instance-scoped thread-safe RecoveryCapabilityRegistry, atomic registration, deterministic lookup, explicit exceptions, no silent replacement. Docs: docs/architecture/recovery-capability-registry.md. Focused 16 passed; recovery + remediation regression 116 passed.

P2.4 — Recovery Adapter Interface

Async RecoveryAdapter interface with stable IDs, declared capabilities, request and precondition validation, standardized RecoveryResult (optional adapter_id, backward compatible), declaration and result-identity validation. Docs: docs/architecture/recovery-adapter-interface.md. Focused 15 passed; combined 104; compatibility regression 131 passed.

P2.5 — Adapter Registry and Resolution

backend/app/telemetry/recovery_adapter_registry.py, tests/test_recovery_adapter_registry.py, docs/architecture/recovery-adapter-registry.md. Thread-safe deterministic resolution by service and capability; duplicate, missing and ambiguous handling; compatibility and snapshot validation. Focused 15 passed; combined 119 passed. Open: git diff --check reported trailing whitespace in PROGRESS.md; this reconciled version should clear it — re-run the check to confirm.

P2.6 — Recovery Execution Orchestration Boundary

backend/app/telemetry/recovery_orchestration_service.py, tests/test_recovery_orchestration_service.py, docs/architecture/recovery-orchestration-service.md. Validates trusted context against request; injected registries; precondition validation; bounded timeout; result identity validation; sanitized structured failures; cancellation propagated without claiming absence of side effects. Not yet wired into the existing handler (no trusted strategy-to-capability mapping). Focused 9 passed; combined 173 passed.

P2.7 — Reliability and Safety Controls

Reused timeout config; no automatic retries; existing idempotency preserved; typed RECOVERY_PRECONDITION_FAILED and RECOVERY_DEPENDENCY_UNAVAILABLE; fail-closed for unsupported capabilities and unavailable adapters; success does not claim service health or real infrastructure change. Focused 26 passed; full regression 801 passed, 17 warnings.

P2.8 — Regression, Documentation and Closeout (2026-11-28)
Documentation checks: 3 passed.
Compilation: 5 recovery modules and 5 recovery test modules passed.
Focused recovery + remediation: 419 passed (5 recovery + 26 remediation test files), 2 warnings.
Full regression: 801 passed, 17 warnings, 0 failures.
README, ADR-002 and recovery architecture documents reconciled.

Boundary: Phase 2 delivers generic architecture only. No real Order/Payment Service recovery, production recovery execution, or undocumented migration.

6.14 Phase 3 — Real Service Recovery Integration: IN PROGRESS
Milestone	Description	Status
PH3.1	(not recorded in this tracker)	Not recorded
PH3.2	Secure Service Client Architecture	Complete — verified (2026-11-28)
PH3.3	Order Service Recovery Adapter	In Progress — TraceRCA side implemented; end-to-end not verified
PH3.2 — Secure Service Client Architecture: COMPLETE (2026-11-28)
Secure async HTTPX client; explicit operation registry with restricted methods and paths.
Order and Payment service URL configuration; URL, path, traversal and protocol validation.
Bounded timeouts; safe transport errors; redirects and environment proxy inheritance disabled.
Dedicated client factory; integration with existing recovery architecture.
Verification	Result
Python compilation	PASS
Recovery service client tests	43 passed
Existing recovery architecture tests	185 passed
Full regression (python -m pytest .\tests -q)	844 passed, 17 warnings
PH3.2 whitespace checks	PASS

The client is transport only and does not bypass approval, policy, authorization or trusted execution context.

PH3.3 — Order Service Recovery Adapter: IN PROGRESS

Implemented (TraceRCA side): dedicated Bearer authentication, idempotency-key propagation, strict contract validation, explicit capability registration, mock-based tests.

Not yet done:

The Order Service control endpoint is an external testbed-owner dependency and does not yet exist.
Real end-to-end recovery has not been verified.
Focused test counts and a full regression run for PH3.3 have not been recorded.
6.15 Part 3 — Current Engineering Safety Boundaries
Recommendations are advisory until policy validation and human approval.
Policy eligibility does not grant execution permission.
Approval does not automatically execute remediation.
Execution requires a trusted, backend-constructed principal.
Rollback requires the separate remediation:rollback permission.
Only explicitly allowlisted handlers and registered adapters may be invoked.
Implemented remediation and compensation behaviour is simulation-only.
No arbitrary shell or infrastructure-changing command execution.
Original execution records are unchanged by rollback.
Health verification records are preserved as historical evidence.
Rollback eligibility does not trigger rollback.
Failed or interrupted operations are never automatically retried.
Security-sensitive endpoints fail closed without trusted authentication.
Simulated success is never presented as proof of real infrastructure recovery.
A single trusted operator holds all remediation permissions (no separation of duties).
7. Known Limitations and Engineering Notes
RCA rankings are heuristic evidence-based scores, not calibrated probabilities.
A candidate may have limited direct telemetry while dependency evidence points toward it.
Temporal event classification depends on an anomaly timestamp.
Incidents must be supplied through the implemented incident/RCA workflow; automatic incident creation is not implemented.
Auto-healing is implemented end to end in simulation only; no real infrastructure remediation or rollback has been performed.
Real Order Service recovery depends on an external control endpoint not yet provided (PH3.3).
Validation against a known fault covers one service-down scenario; Top-1/Top-k accuracy, repeatability and latency faults are not recorded.
Populated candidate, confidence and explanation cards in the dashboard have not been verified against a real candidate-producing response.
Neo4j incident-topology queries were unit-tested with mocks; large graphs have not been exercised.
Scoring weights and the contradiction penalty are unvalidated starting values.
Authorization uses a single trusted operator; no separation of duties or tenant isolation.
No audit trail yet (P3.7).
Crash recovery for executions or rollbacks left in RUNNING is not designed.
17 dependency deprecation warnings remain in the test suite.
Regression commands vary between entries (python -m pytest -q, -v, .\tests -q); standardize on one.
8. Next Actions
Complete PH3.3: agree the Order Service control-endpoint contract with the testbed owner, record focused and full regression results, then verify end to end in the testbed.
Continue Phase 3 with the Payment Service adapter (milestone ID to be confirmed).
Start P3.7 — Audit Logging.
Phase B: B11 (Frontend/Backend Integration Testing) and B12 (Regression and Quality Verification); produce a candidate-producing incident (e.g., repeat the A3 controlled fault) to verify populated candidate, confidence and explanation cards.
Complete Phase A closeout (README review, documentation consistency check, formal closure).
Confirm D2.5 implemented weights and penalty rules against §3.3.
Re-run git diff --check to confirm the P2.5 whitespace issue is cleared.
Schedule a maintenance task for the 17 deprecation warnings.
9. Progress Log
Date	Entry
2026-10-12	Part 1 verification: 3 services, 2 dependencies; 18 focused and 112 full tests passed
(date not recorded)	D2.3 closed: 21 focused, 173 full regression passed
(date not recorded)	Topology API verified live; 3 focused and 13 regression tests passed
(date not recorded)	D2.4–D2.8 completed
2026-10-30	Phase A integration checks completed; 308 passed; closeout documentation pending
2026-10-30	B2, B3, B4, B6, B7 completed
(date not recorded)	B5 and B8 completed; B8 regression 308 passed
(date not recorded)	P3.1 completed; 335 passed
2026-11-23	P3.2 completed; 355 passed
(date not recorded)	P3.3 implementation verified; 411 passed
(date not recorded)	P3.4 completed; 466 passed
(date not recorded)	P3.5.3–P3.5.6 completed; 525 passed
2026-11-26	Part 3 status update: P3.1–P3.5 complete; P3.6 in progress
(date not recorded)	P3.6 completed; rollback regression 84 passed
(date not recorded)	Remediation API Integration completed; 629 passed
(date not recorded)	Phase 1 (P1.1–P1.6) completed; 671 passed
2026-11-28	Phase 2 (P2.1–P2.8) closed; 801 passed
2026-11-28	PH3.2 closed; 844 passed
(date not recorded)	PH3.3 TraceRCA-side adapter implemented; end-to-end pending
2026-12-01	Tracker reconciled: encoding repaired, duplicates merged, stray script removed, snapshot updated
10. Update Rules
Mark a milestone Complete only after implementation and verification.
Record the exact test command and result.
Separate automated tests from manual integration checks.
Record IDs and outputs only when useful as reproducible evidence.
Keep known limitations visible.
Never claim planned functionality is implemented.
Do not remove milestone history without a deliberate documentation review.
Update the date whenever verified progress changes.
Append new entries in the relevant section rather than at the end of the file, and do not paste shell scripts into this tracker.
