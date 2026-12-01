from datetime import datetime, timezone
from uuid import uuid4

import pytest

from backend.app.telemetry.incident import IncidentContext, IncidentEvidence
from backend.app.telemetry.normalized import NormalizedTelemetry
from backend.app.telemetry.rca_explainer import explain_root_causes
from backend.app.telemetry.rca_models import (
    CONFIDENCE_DIMENSIONS,
    EvidenceConfidenceAssessment,
    RCACandidate,
    RCAResult,
)


INCIDENT_TIME = datetime(2026, 10, 25, 12, 0, tzinfo=timezone.utc)


def make_evidence():
    incident = IncidentContext(
        incident_id=uuid4(),
        service_name="checkout",
        start_time=INCIDENT_TIME.replace(minute=0),
        end_time=INCIDENT_TIME.replace(minute=30),
    )

    events = [
        NormalizedTelemetry(
            event_id=101,
            event_type="trace",
            timestamp=INCIDENT_TIME,
            service_name="payment",
            status="ERROR",
            message="Payment request failed",
            trace_id="trace-abc",
        ),
        NormalizedTelemetry(
            event_id=102,
            event_type="log",
            timestamp=INCIDENT_TIME,
            service_name="checkout",
            message="Payment timeout",
            trace_id="trace-abc",
        ),
    ]

    evidence = IncidentEvidence(
        incident=incident,
        telemetry_events=events,
        upstream_dependencies=["payment"],
        downstream_impact=[],
    )
    return evidence


def make_candidate(**overrides):
    values = {
        "service_name": "payment",
        "hypothesis": "Payment may be contributing to the checkout incident.",
        "ranking_score": 75.0,
        "score_breakdown": {
            "trace_evidence": 100.0,
            "log_evidence": 70.0,
            "topology_relevance": 100.0,
        },
        "supporting_evidence_ids": [101, 102],
        "contradictory_evidence_ids": [],
        "limitations": ["Causation has not been established."],
    }
    values.update(overrides)
    return RCACandidate(**values)


def make_result(evidence, candidates):
    return RCAResult(
        incident_id=evidence.incident.incident_id,
        evidence_status=evidence.evidence_status,
        candidates=candidates,
        investigation_status=(
            "CANDIDATES_FOUND" if candidates else "INSUFFICIENT_EVIDENCE"
        ),
        limitations=["Ranking scores are heuristic diagnostic scores."],
    )


def test_explanation_resolves_supporting_evidence():
    evidence = make_evidence()
    candidate = make_candidate()
    result = make_result(evidence, [candidate])

    explanation = explain_root_causes(evidence, result)
    item = explanation["candidate_explanations"][0]

    assert [event["evidence_id"] for event in item["supporting_evidence"]] == [
        101,
        102,
    ]
    assert item["supporting_evidence"][0]["status"] == "ERROR"
    assert item["service_name"] == "payment"


def test_explanation_describes_positive_score_components():
    evidence = make_evidence()
    candidate = make_candidate()
    result = make_result(evidence, [candidate])

    item = explain_root_causes(evidence, result)["candidate_explanations"][0]

    factors = {reason["factor"] for reason in item["ranking_reasons"]}
    assert factors == {
        "trace_evidence",
        "log_evidence",
        "topology_relevance",
    }


def test_unresolved_evidence_ids_are_reported_not_invented():
    evidence = make_evidence()
    candidate = make_candidate(supporting_evidence_ids=[101, 999])
    result = make_result(evidence, [candidate])

    item = explain_root_causes(evidence, result)["candidate_explanations"][0]

    assert [event["evidence_id"] for event in item["supporting_evidence"]] == [
        101
    ]
    assert item["unresolved_supporting_evidence_ids"] == ["999"]
    assert any(
        "could not be resolved" in limitation
        for limitation in item["limitations"]
    )



def test_explanation_resolves_and_reports_contradictory_evidence():
    evidence = make_evidence()
    candidate = make_candidate(
        contradictory_evidence_ids=[102],
    )
    original_score = candidate.ranking_score
    original_breakdown = dict(candidate.score_breakdown)

    result = make_result(evidence, [candidate])
    item = explain_root_causes(evidence, result)["candidate_explanations"][0]

    assert len(item["contradictory_evidence"]) == 1
    contradiction = item["contradictory_evidence"][0]
    assert contradiction["evidence_id"] == 102
    assert contradiction["service_name"] == "checkout"
    assert "Payment timeout" in contradiction["message"]
    assert item["unresolved_contradictory_evidence_ids"] == []

    assert candidate.ranking_score == original_score
    assert candidate.score_breakdown == original_breakdown


def test_explanation_reports_unresolved_contradictory_evidence():
    evidence = make_evidence()
    candidate = make_candidate(
        contradictory_evidence_ids=[999999],
    )

    result = make_result(evidence, [candidate])
    item = explain_root_causes(evidence, result)["candidate_explanations"][0]

    assert item["contradictory_evidence"] == []
    assert item["unresolved_contradictory_evidence_ids"] == ["999999"]
    assert any(
        "contradictory evidence IDs could not be resolved"
        in str(limitation)
        for limitation in item["limitations"]
    )

def test_explanation_preserves_ranking_and_confidence():
    evidence = make_evidence()
    assessment = EvidenceConfidenceAssessment(
        evidence_quality={name: None for name in CONFIDENCE_DIMENSIONS},
        confidence_score=0.0,
        confidence_level="LOW",
        confidence_limitations=["Insufficient assessable evidence."],
    )
    candidate = make_candidate(confidence_assessment=assessment)
    original_score = candidate.ranking_score
    original_breakdown = dict(candidate.score_breakdown)
    original_confidence = candidate.confidence_assessment.model_dump()
    result = make_result(evidence, [candidate])

    explanation = explain_root_causes(evidence, result)
    item = explanation["candidate_explanations"][0]

    assert candidate.ranking_score == original_score
    assert candidate.score_breakdown == original_breakdown
    assert candidate.confidence_assessment.model_dump() == original_confidence
    assert item["ranking_score"] == original_score
    assert item["confidence_assessment"]["confidence_score"] == 0.0


def test_explanation_rejects_mismatched_incident_ids():
    evidence = make_evidence()
    result = make_result(evidence, [])
    result.incident_id = uuid4()

    with pytest.raises(ValueError, match="same incident ID"):
        explain_root_causes(evidence, result)


def test_explanation_handles_no_candidates():
    evidence = make_evidence()
    result = make_result(evidence, [])

    explanation = explain_root_causes(evidence, result)

    assert explanation["candidate_explanations"] == []
    assert explanation["investigation_status"] == "INSUFFICIENT_EVIDENCE"
    assert any(
        "do not establish causation" in limitation
        for limitation in explanation["limitations"]
    )


def test_explanation_includes_graph_relationship_context():
    evidence = make_evidence()
    evidence.downstream_impact = ["reporting"]
    candidate = make_candidate()
    result = make_result(evidence, [candidate])

    explanation = explain_root_causes(evidence, result)
    item = explanation["candidate_explanations"][0]

    assert item["upstream_dependencies"] == ["payment"]
    assert item["downstream_impact"] == ["reporting"]
    assert "not proof of causation" in item["interpretation"]

def test_candidate_explanation_includes_actual_graph_path():
    from datetime import datetime, timezone

    from backend.app.telemetry.topology import (
        DependencyEdge,
        ServiceNode,
        TopologyResponse,
    )

    evidence = make_evidence()
    first_seen = datetime(2026, 10, 29, 10, 0, tzinfo=timezone.utc)
    last_seen = datetime(2026, 10, 29, 10, 5, tzinfo=timezone.utc)

    evidence.topology = TopologyResponse(
        services=[
            ServiceNode(
                service_name=name,
                first_seen=first_seen,
                last_seen=last_seen,
            )
            for name in ("checkout", "payment")
        ],
        dependencies=[
            DependencyEdge(
                source_service="checkout",
                target_service="payment",
                first_seen=first_seen,
                last_seen=last_seen,
            )
        ],
    )

    result = make_result(evidence, [make_candidate()])
    item = explain_root_causes(evidence, result)["candidate_explanations"][0]
    graph = item["graph_context"]["candidate_graph_evidence"]

    assert graph["status"] == "FOUND"
    assert graph["path_services"] == ["payment", "checkout"]
    assert graph["relationship"] == "DIRECT_DEPENDENCY"
    assert graph["path_edges"][0]["source_service"] == "checkout"
    assert graph["path_edges"][0]["target_service"] == "payment"
    assert graph["path_edges"][0]["traversal"] == (
        "AGAINST_DEPENDENCY_DIRECTION"
    )

    interpretation = item["graph_context"]["interpretation"]
    assert "direct structural connection" in interpretation
    assert "payment" in interpretation
    assert "checkout" in interpretation
    assert "not proof" in interpretation



def test_candidate_explanation_describes_multi_hop_graph_path():
    from datetime import datetime, timezone

    from backend.app.telemetry.topology import (
        DependencyEdge,
        ServiceNode,
        TopologyResponse,
    )

    evidence = make_evidence()
    first_seen = datetime(2026, 10, 29, 10, 0, tzinfo=timezone.utc)
    last_seen = datetime(2026, 10, 29, 10, 5, tzinfo=timezone.utc)

    names = ("checkout", "payment", "database")
    evidence.topology = TopologyResponse(
        services=[
            ServiceNode(
                service_name=name,
                first_seen=first_seen,
                last_seen=last_seen,
            )
            for name in names
        ],
        dependencies=[
            DependencyEdge(
                source_service="checkout",
                target_service="payment",
                first_seen=first_seen,
                last_seen=last_seen,
            ),
            DependencyEdge(
                source_service="payment",
                target_service="database",
                first_seen=first_seen,
                last_seen=last_seen,
            ),
        ],
    )

    candidate = make_candidate(service_name="database")
    result = make_result(evidence, [candidate])
    item = explain_root_causes(evidence, result)["candidate_explanations"][0]

    graph = item["graph_context"]["candidate_graph_evidence"]
    interpretation = item["graph_context"]["interpretation"]

    assert graph["status"] == "FOUND"
    assert graph["relationship"] == "INDIRECT_DEPENDENCY"
    assert graph["path_services"] == ["database", "payment", "checkout"]
    assert len(graph["path_edges"]) == 2

    # The path is traversed from the candidate to the incident,
    # while the original dependency directions remain intact.
    assert graph["path_edges"][0]["source_service"] == "payment"
    assert graph["path_edges"][0]["target_service"] == "database"
    assert graph["path_edges"][0]["traversal"] == (
        "AGAINST_DEPENDENCY_DIRECTION"
    )
    assert graph["path_edges"][1]["source_service"] == "checkout"
    assert graph["path_edges"][1]["target_service"] == "payment"
    assert graph["path_edges"][1]["traversal"] == (
        "AGAINST_DEPENDENCY_DIRECTION"
    )

    assert "indirect structural connection" in interpretation
    assert "database -> payment -> checkout" in interpretation
    assert "not proof" in interpretation

def test_candidate_explanation_reports_disconnected_graph_services():
    from datetime import datetime, timezone

    from backend.app.telemetry.topology import (
        ServiceNode,
        TopologyResponse,
    )

    evidence = make_evidence()
    first_seen = datetime(2026, 10, 29, 10, 0, tzinfo=timezone.utc)

    evidence.topology = TopologyResponse(
        services=[
            ServiceNode(
                service_name=name,
                first_seen=first_seen,
                last_seen=first_seen,
            )
            for name in ("checkout", "payment")
        ],
        dependencies=[],
    )

    result = make_result(evidence, [make_candidate()])
    item = explain_root_causes(evidence, result)["candidate_explanations"][0]
    graph = item["graph_context"]["candidate_graph_evidence"]

    assert graph["status"] == "NO_PATH_FOUND"
    assert graph["path_services"] == []
    assert graph["path_edges"] == []
    assert graph["relationship"] == "UNKNOWN"

    interpretation = item["graph_context"]["interpretation"]
    assert "No path was found" in interpretation
    assert "does not prove" in interpretation


def test_candidate_explanation_reports_unavailable_topology():
    evidence = make_evidence()
    evidence.topology = None

    result = make_result(evidence, [make_candidate()])
    item = explain_root_causes(evidence, result)["candidate_explanations"][0]
    graph = item["graph_context"]["candidate_graph_evidence"]

    assert graph["status"] == "TOPOLOGY_UNAVAILABLE"
    assert graph["relationship"] == "UNKNOWN"
    assert graph["path_services"] == []
    assert any("Topology data was unavailable" in limitation
               for limitation in item["limitations"])

    interpretation = item["graph_context"]["interpretation"]
    assert "Topology was unavailable" in interpretation
    assert "could not be checked" in interpretation
