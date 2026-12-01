# RCA Implementation Reference

Documents behavior that has been **implemented and tested**. Planned work lives in [RCA.md](RCA.md) and [PROGRESS.md](PROGRESS.md).

---

## D2.1 — RCA Backend Foundation

### Evidence completeness

| Status | Meaning |
|---|---|
| `AVAILABLE` | Evidence retrieved successfully and useful evidence is available |
| `PARTIAL` | Some evidence retrieved; one or more expected sources failed or were unavailable |
| `NONE` | No usable evidence retrieved |

Example: telemetry present but topology unavailable → `PARTIAL`, not `AVAILABLE`.

### Incident time window

`IncidentContext` validates the service name and window.

| Rejected input | Reason |
|---|---|
| `start_time == end_time` | Zero-length window |
| `start_time > end_time` | Reversed window |
| Naive timestamps | Timezone required |
| Whitespace-only `service_name` | Invalid service |

Tests: 8 incident-model tests passing (4 original, 4 new validation tests).

### Evidence retrieval service

Accepts an `IncidentContext` and an existing `AsyncSession`.

1. Query telemetry for the incident's service within its window.
2. Use trace IDs from those results to fetch related events from other services, **within the same window**.
3. Apply a configurable event limit and deterministic ordering (timestamp, then event ID).
4. Normalize with `normalize_event()`.
5. Correlate with `correlate_events()`.
6. Retrieve topology when available; an empty topology is not a retrieval failure.
7. Return `IncidentEvidence` with an honest status.

Decisions: bounded queries, cross-service context via trace IDs, deterministic ordering, safe limits so one incident cannot load unlimited telemetry. Tests: 3 passing.

### Evidence integration (`incident_evidence_service.py`)

Combines bounded PostgreSQL retrieval, normalization, correlation, and Neo4j topology, and reports unavailable sources explicitly.

```powershell
python -m pytest tests/test_incident_evidence_service.py -q
```

| Test scenario | Expected |
|---|---|
| Telemetry and topology available | Evidence assembled |
| Neo4j fails | Telemetry preserved; status `PARTIAL` |
| Both sources fail | Both recorded in `unavailable_sources` |

Correlations are clues, not proof of causation.

---

## D2.2 — Incident and Event Correlation (rules)

D2.2 reuses `IncidentContext`, `retrieve_telemetry_events()`, and `correlate_events()`; no duplicate correlation engine.

### Incident-identification rules (Step 2.2.1)

| # | Rule | Required behavior |
|---|---|---|
| 1 | Service scope | Identify the initially affected service |
| 2 | Time window | Include only events within the specified start and end |
| 3 | Error signals | Use error traces, relevant logs, and detected anomalies |
| 4 | Correlation | Prefer shared trace/span IDs over weaker time-based links |
| 5 | Cross-service evidence | Include related services supported by telemetry or topology, without labelling them faulty |
| 6 | Separation | Do not merge incidents solely because events are close in time |
| 7 | Missing data | Preserve limitations; report insufficient evidence when needed |
| 8 | Determinism | Same evidence gives the same result regardless of input order |

### D2.2 acceptance criteria

- A known failure yields a coherent incident with related telemetry.
- Grouping uses explicit, deterministic rules.
- Temporally close but unrelated incidents are not merged.
- Missing identifiers and incomplete telemetry are handled safely.
- Correlations are relationships, not proof of causation.
- Focused and regression tests pass; all project documents updated.

---

## D2.3 — Service Dependency Graph Integration

**Status:** implemented; full regression passed.

### Components

| Component | Responsibility |
|---|---|
| `topology_service.py` | Retrieves the incident-specific topology subgraph from Neo4j |
| `topology_analysis.py` | Computes upstream dependencies and downstream impact |
| `incident.py` | Incident context and evidence response models |
| `incident_evidence_service.py` | Combines telemetry, correlations, topology, dependency analysis |
| `tests/test_incident_topology_retrieval.py` | Incident-specific retrieval |
| `tests/test_topology_analysis.py` | Traversal and edge cases |
| `tests/test_incident_evidence_service.py` | Topology integration into evidence |

### Existing topology inspection findings

| Component | Behavior | Implication |
|---|---|---|
| `topology.py` | `ServiceNode`, `DependencyEdge`, `TopologyResponse` | Reuse models |
| `topology_service.py` | Upserts nodes/edges; `get_topology()` returns the whole graph | Add incident-specific selection; keep `get_topology()` unchanged |
| `topology_builder.py` | Builds nodes/edges from trace parent/child spans | Reuse graph direction |
| `incident_evidence_service.py` | Previously called `get_topology()` with no filter | Integrate relevant topology |
| `test_topology.py` | Model validation | Keep |
| `test_topology_service.py` | Some tests use real Neo4j | Preserve integration coverage |

### Topology retrieval

`get_incident_topology(service_name)`:

- Starts at `IncidentContext.service_name`.
- Returns the service and related services up to **2 hops**, capped at **100 services**.
- Returns edges only between selected services.
- Returns an empty topology if the service is absent.
- Rejects empty/whitespace names; reports an uninitialized Neo4j driver.

### Traversal semantics

Graph direction: `Service A -[:DEPENDS_ON]-> Service B` (A depends on B).

| Analysis | Function | Direction |
|---|---|---|
| Upstream dependencies | `get_upstream_dependencies()` | Outgoing edges |
| Downstream impact | `get_downstream_impact()` | Incoming edges, reversed |

Both: default depth 2, configurable positive `max_depth`, cycle-safe, deterministic order (depth, then service name), empty list when the service is absent.

### Evidence response

`IncidentEvidence` adds `topology` (or `None`), `upstream_dependencies`, and `downstream_impact`. If topology retrieval fails, `"topology"` is added to `unavailable_sources` and telemetry and correlation evidence are kept.

### Interpretation

A dependency edge is a declared structural relationship. A downstream service is *potentially impacted*, not a confirmed victim. Graph proximity and edge direction never prove causation.

### Test matrix

| Scenario | Expected |
|---|---|
| Incident service exists | Relevant topology retrieved |
| Incident service absent | Empty/unavailable reported honestly |
| Upstream dependency exists | Identified with correct direction |
| Downstream dependency exists | Potentially impacted service identified |
| Nearby timestamps, no edge | No dependency invented |
| Neo4j unavailable | Telemetry preserved; topology unavailable |
| Telemetry present, topology missing | Evidence usable with limitations |
| Multi-hop graph | Bounded traversal, direction preserved |

### Verification

| Check | Result |
|---|---|
| Focused topology retrieval, analysis, evidence tests | 21 passed |
| Full regression suite | 173 passed, 6 warnings |
| Neo4j connectivity | Available during the full run |

### Limitations

- New retrieval tests mock Neo4j; the full-suite result is **not** live validation of every new Cypher query.
- The 100-service cap and depth limit bound the subgraph but do not strictly bound Neo4j query work.
- Dependencies and downstream impact are investigation leads, not proof.

### Scope boundary

Not included: causal proof, dashboard topology visualization, Graph RAG, automatic remediation. These belong to later milestones.




Step 1 inspection results
Requirement	Status	Evidence
Timezone-aware incident window	Implemented	IncidentContext validates timestamps
Retrieve telemetry within time window	Implemented	evidence_retrieval.py
Include related services	Implemented	Shared trace IDs
Sort events chronologically	Implemented	Timestamp and event-ID ordering
Enforce retrieval limit	Implemented	Retrieval tests
Normalize metric timestamps	Verified	Metric normalizer test checks timestamp equality
Build a dedicated incident timeline	Not found in inspected code	Needs further investigation
Produce structured temporal evidence	Not found in inspected code	Needs further investigation
Correction: Metric normalization is working. Its existing test verifies that the timestamp is preserved, so we should not change that code.



Connect temporal evidence to service topology
The intended result is to show which services produced events before and after the anomaly and whether those services appear in the incident's dependency topology.
For example:
Time relative to anomaly	Service	Interpretation
30 seconds before	database-service	An earlier event worth investigating
At anomaly	payment-service	The affected service
30 seconds after	checkout-service	A later event that may reflect downstream impact




Update temporal_analysis.py
The new service roles will be:
- INCIDENT_SERVICE — the service under investigation.
- UPSTREAM_DEPENDENCY — a service the incident service depends on.
- DOWNSTREAM_SERVICE — a service that depends on the incident service.
- OTHER — a service not identified in those topology relationships.
- UNKNOWN — topology was unavailable, so the role cannot be established.



Current verified status
Item	Status
D2.3 — Service Dependency Graph Integration	Previously completed
D2.4 — Temporal Analysis    Implemented and automated regression-tested; 53 focused integration tests passed
Focused D2.4 integration suite    53 passed
Full test suite    202 passed, 6 warnings
D2.5 — Causal Inference and Root-Cause Ranking	Not started in this workflow


Causal Inference and Root-Cause Ranking
Milestone objective

Build a component that generates plausible root-cause hypotheses from existing incident evidence, evaluates supporting and contradictory evidence, and ranks candidates using a documented method.

Current status
Design pending approval

Planned steps
10

Existing foundation
D2.1–D2.4


1. Implementation checklist
This preserves the ten steps already specified in your RCA.md, with practical implementation details added.
1

Define candidate root causes
Generate candidates from incident-related telemetry, anomalies, temporal evidence, and service dependency context. Avoid treating every affected downstream service as a root cause.
Deliverable: deterministic candidate-generation rules.



2

Define the evaluation signals
Inspect the actual schemas and evidence types. Decide how temporal position, topology, trace errors, logs, metrics, anomalies, and contradictory evidence will affect candidate evaluation.
Deliverable: documented signal definitions and rules.



3

Implement evidence-backed candidate generation
Build candidates from the existing IncidentEvidence object. Reuse existing correlation, temporal analysis, and topology logic rather than repeating database retrieval.
Deliverable: candidate generation with real evidence references.



4

Analyze upstream and downstream relationships
Use the existing dependency direction and incident-specific topology. Upstream services may be investigated as possible contributors; downstream services may be showing the effects of a fault.
Deliverable: topology-aware candidate evaluation.



5

Evaluate traces, logs, latency, and metrics
Identify the available observations that support or contradict each candidate. Missing data must remain missing; the engine must not manufacture evidence.
Deliverable: evidence evaluation linked to actual event IDs.



6

Define the ranking algorithm
Specify the score components, their normalization, how conflicting signals are handled, and how scores remain within 0–100. Select the method only after examining existing tests and representative evidence.
Deliverable: documented, deterministic scoring method.



7

Rank candidates and explain their scores
Sort candidates deterministically, retain supporting and contradictory evidence IDs, and populate the existing RCACandidate and RCAResult contracts.
Deliverable: reproducible ranked candidates with score breakdowns.



8

Handle ambiguous and insufficient evidence
Support multiple plausible candidates, no candidates, and insufficient evidence. A high ranking score must not automatically change verification_status to VERIFIED.
Deliverable: safe result behavior for incomplete or conflicting evidence.



9

Test against controlled fault scenarios
Use tests with known ground truth that is separate from the inference inputs. Check top-1 and top-k ranking, evidence traceability, deterministic ordering, contradictory evidence, and insufficient-evidence behavior.
Deliverable: focused tests and recorded evaluation results.



10

Document, regress, and close D2.5
Update the relevant RCA documentation and README, run focused tests and the full regression suite, record limitations and results, and confirm completion before starting D2.6.
Deliverable: verified implementation and updated project records.



Existing component	Available signals	How D2.5 can use them
NormalizedTelemetry	Service, timestamp, event type, trace/span IDs, status, duration, message, metric name/value, attributes	Identify candidate services and collect supporting evidence
CorrelationResult	Related event IDs, correlation type, strength, reason	Link evidence across traces, logs, and metrics
Anomaly	Service, anomaly type, timestamp, observed/expected values, severity	Identify the incident symptom and its affected service
TemporalAnalysisResult	Events before, at, and after the anomaly; service roles	Evaluate temporal consistency and dependency context
TopologyResponse and topology analysis	Service dependencies, upstream services, downstream impact	Distinguish possible upstream causes from downstream effects
RCACandidate and RCAResult	Candidate score, score breakdown, evidence IDs, limitations, investigation status	Return explainable, ranked hypotheses using the existing output contract



, design the scorer around these rules:
1. Generate candidates from actual evidence, not from the service name alone.
2. Give more diagnostic importance to direct, traceable error evidence than to weak time-based correlation.
3. Use temporal order and topology as supporting signals, not causal proof.
4. Penalize only explicit contradictory evidence; do not penalize missing telemetry.
5. Normalize scores across the evidence signals that are genuinely applicable, while reporting evidence completeness separately.
6. Use deterministic tie-breaking so identical inputs always produce identical rankings.
7. Keep every candidate at HYPOTHESIS until independent verification supports a different status.