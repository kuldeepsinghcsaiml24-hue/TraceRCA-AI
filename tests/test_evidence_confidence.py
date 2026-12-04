from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.app.telemetry.evidence_confidence import (
    WEIGHTS,
    assess_evidence_confidence,
)
from backend.app.telemetry.incident import IncidentContext, IncidentEvidence
from backend.app.telemetry.normalized import NormalizedTelemetry
from backend.app.telemetry.rca_models import RCACandidate
from backend.app.telemetry.temporal_analysis import (
    TemporalAnalysisResult,
    TemporalEvent,
)
from backend.app.telemetry.topology import (
    DependencyEdge,
    ServiceNode,
    TopologyResponse,
)


NOW = datetime(2026, 10, 28, 12, 0, tzinfo=timezone.utc)


def make_event(
    event_id=1,
    *,
    event_type="trace",
    service_name="payment",
    seconds_before=10,
    status="ERROR",
    message=None,
):
    return NormalizedTelemetry(
        event_id=event_id,
        event_type=event_type,
        timestamp=NOW - timedelta(seconds=seconds_before),
        service_name=service_name,
        status=status,
        message=message,
    )


def make_candidate(**overrides):
    values = {
        "candidate_id": uuid4(),
        "service_name": "payment",
        "hypothesis": "Payment service caused the incident.",
        "ranking_score": 75.0,
        "score_breakdown": {"direct_fault": 60.0},
        "supporting_evidence_ids": [1],
        "contradictory_evidence_ids": [],
        "limitations": [],
        "verification_status": "HYPOTHESIS",
    }
    values.update(overrides)
    return RCACandidate(**values)


def make_topology():
    return TopologyResponse(
        services=[
            ServiceNode(
                service_name="checkout",
                first_seen=NOW - timedelta(hours=1),
                last_seen=NOW,
            ),
            ServiceNode(
                service_name="payment",
                first_seen=NOW - timedelta(hours=1),
                last_seen=NOW,
            ),
        ],
        dependencies=[
            DependencyEdge(
                source_service="checkout",
                target_service="payment",
                first_seen=NOW - timedelta(hours=1),
                last_seen=NOW,
            )
        ],
    )


def make_temporal(events):
    return TemporalAnalysisResult(
        anomaly_timestamp=NOW,
        events=[
            TemporalEvent(
                event_id=event.event_id,
                event_type=event.event_type,
                timestamp=event.timestamp,
                service_name=event.service_name,
                position=(
                    "BEFORE"
                    if event.timestamp < NOW
                    else "AT"
                    if event.timestamp == NOW
                    else "AFTER"
                ),
                seconds_from_anomaly=(event.timestamp - NOW).total_seconds(),
            )
            for event in events
        ],
    )


def make_evidence(
    events=None,
    *,
    topology=None,
    temporal=None,
    unavailable_sources=None,
):
    incident = IncidentContext(
        incident_id=uuid4(),
        service_name="checkout",
        start_time=NOW - timedelta(minutes=10),
        end_time=NOW + timedelta(minutes=10),
    )
    return IncidentEvidence(
        incident=incident,
        telemetry_events=events or [],
        topology=topology,
        temporal_analysis=temporal,
        upstream_dependencies=["payment"] if topology else [],
        unavailable_sources=unavailable_sources or [],
    )


def test_weights_sum_to_one():
    assert sum(WEIGHTS.values()) == pytest.approx(1.0)


def test_direct_error_evidence_scores_higher_than_healthy_telemetry():
    error_event = make_event()
    healthy_event = make_event(
        event_id=2,
        status="OK",
        seconds_before=5,
    )

    error_result = assess_evidence_confidence(
        make_evidence([error_event]),
        make_candidate(),
    )
    healthy_result = assess_evidence_confidence(
        make_evidence([healthy_event]),
        make_candidate(),
    )

    assert error_result.evidence_quality["direct_fault_evidence"] == 100.0
    assert healthy_result.evidence_quality["direct_fault_evidence"] == 0.0
    assert error_result.confidence_score > healthy_result.confidence_score


def test_error_log_message_can_identify_direct_fault_evidence():
    event = make_event(
        event_type="log",
        status=None,
        message="Payment request failed with timeout",
    )

    result = assess_evidence_confidence(
        make_evidence([event]),
        make_candidate(),
    )

    assert result.evidence_quality["direct_fault_evidence"] == 100.0


def test_missing_candidate_telemetry_is_unavailable_not_zero():
    event = make_event(service_name="checkout")

    result = assess_evidence_confidence(
        make_evidence([event]),
        make_candidate(),
    )

    assert result.evidence_quality["direct_fault_evidence"] is None
    assert any(
        "No telemetry directly emitted" in item
        for item in result.confidence_limitations
    )


def test_temporal_error_before_anomaly_is_relevant():
    event = make_event()
    evidence = make_evidence([event], temporal=make_temporal([event]))

    result = assess_evidence_confidence(evidence, make_candidate())

    assert result.evidence_quality["temporal_relevance"] == 100.0


def test_temporal_error_after_anomaly_is_not_preceding_evidence():
    event = make_event(seconds_before=-10)
    evidence = make_evidence([event], temporal=make_temporal([event]))

    result = assess_evidence_confidence(evidence, make_candidate())

    assert result.evidence_quality["temporal_relevance"] == 0.0


def test_unavailable_temporal_analysis_adds_limitation():
    result = assess_evidence_confidence(
        make_evidence([make_event()]),
        make_candidate(),
    )

    assert result.evidence_quality["temporal_relevance"] is None
    assert any(
        "Temporal analysis was unavailable" in item
        for item in result.confidence_limitations
    )


def test_related_topology_is_context_not_proof_of_fault():
    result = assess_evidence_confidence(
        make_evidence(
            [make_event(status="OK")],
            topology=make_topology(),
        ),
        make_candidate(),
    )

    assert result.evidence_quality["topology_relevance"] == 100.0
    assert result.evidence_quality["direct_fault_evidence"] == 0.0


def test_missing_topology_adds_limitation():
    result = assess_evidence_confidence(
        make_evidence([make_event()]),
        make_candidate(),
    )

    assert result.evidence_quality["topology_relevance"] is None
    assert any("Topology was unavailable" in item
               for item in result.confidence_limitations)


def test_distinct_fault_event_types_provide_corroboration():
    events = [
        make_event(event_id=1, event_type="trace"),
        make_event(event_id=2, event_type="log",
                   message="request failed"),
    ]

    result = assess_evidence_confidence(
        make_evidence(events),
        make_candidate(supporting_evidence_ids=[1, 2]),
    )

    assert result.evidence_quality["cross_source_corroboration"] == 50.0


def test_single_fault_source_has_limited_corroboration():
    result = assess_evidence_confidence(
        make_evidence([make_event()]),
        make_candidate(),
    )

    assert result.evidence_quality["cross_source_corroboration"] == 0.0


def test_duplicate_event_id_does_not_inflate_corroboration():
    event = make_event(event_id=1, event_type="trace")
    duplicate = make_event(event_id=1, event_type="log",
                           message="request failed")

    result = assess_evidence_confidence(
        make_evidence([event, duplicate]),
        make_candidate(),
    )

    assert result.evidence_quality["cross_source_corroboration"] == 0.0


def test_coverage_reflects_available_telemetry_and_topology():
    result = assess_evidence_confidence(
        make_evidence(
            [make_event()],
            topology=make_topology(),
        ),
        make_candidate(),
    )

    assert result.evidence_quality["evidence_coverage"] == 100.0


def test_partial_coverage_when_topology_is_unavailable():
    result = assess_evidence_confidence(
        make_evidence(
            [make_event()],
            unavailable_sources=["topology"],
        ),
        make_candidate(),
    )

    assert result.evidence_quality["evidence_coverage"] == 50.0


def test_no_evidence_does_not_produce_high_confidence():
    result = assess_evidence_confidence(
        make_evidence(),
        make_candidate(),
    )

    assert result.confidence_level != "HIGH"
    assert result.evidence_quality["direct_fault_evidence"] is None


def test_assessment_does_not_mutate_d25_ranking_score():
    candidate = make_candidate(ranking_score=82.5)
    original_score = candidate.ranking_score

    assess_evidence_confidence(
        make_evidence([make_event()]),
        candidate,
    )

    assert candidate.ranking_score == original_score


def test_assessment_score_is_bounded():
    result = assess_evidence_confidence(
        make_evidence(
            [make_event(event_id=1, event_type="trace"),
             make_event(event_id=2, event_type="log",
                        message="request failed")],
            topology=make_topology(),
            temporal=make_temporal([
                make_event(event_id=1, event_type="trace"),
                make_event(event_id=2, event_type="log",
                           message="request failed"),
            ]),
        ),
        make_candidate(),
    )

    assert 0.0 <= result.confidence_score <= 100.0
    assert result.confidence_level in {"LOW", "MODERATE", "HIGH"}


def test_missing_contradiction_ids_do_not_claim_full_consistency():
    result = assess_evidence_confidence(
        make_evidence([make_event()]),
        make_candidate(contradictory_evidence_ids=[]),
    )

    # Conservative expectation: no recorded contradictions alone should
    # not be treated as proof that consistency was fully assessed.
    assert result.evidence_quality["evidence_consistency"] != 100.0

def test_unlinked_error_event_does_not_inflate_candidate_evidence():
    supported_event = make_event(
        event_id=1,
        status="OK",
    )
    unrelated_error = make_event(
        event_id=2,
        event_type="log",
        message="Payment request failed",
    )

    result = assess_evidence_confidence(
        make_evidence([supported_event, unrelated_error]),
        make_candidate(supporting_evidence_ids=[1]),
    )

    assert result.evidence_quality["direct_fault_evidence"] == 0.0
    assert result.evidence_quality["cross_source_corroboration"] == 0.0

def test_caller_error_log_is_not_direct_candidate_fault_evidence():
    caller_log = make_event(
        event_id=99,
        event_type="log",
        service_name="checkout",
        message="Payment request failed with timeout",
    )

    result = assess_evidence_confidence(
        make_evidence([caller_log], topology=make_topology()),
        make_candidate(supporting_evidence_ids=[99]),
    )

    assert result.evidence_quality["direct_fault_evidence"] is None
    assert result.evidence_quality["cross_source_corroboration"] is None
    assert result.confidence_level != "HIGH"

def test_unmatched_supporting_evidence_id_does_not_claim_direct_fault():
    event = make_event(event_id=1, status="OK")

    result = assess_evidence_confidence(
        make_evidence([event], topology=make_topology()),
        make_candidate(supporting_evidence_ids=[999]),
    )

    assert result.evidence_quality["direct_fault_evidence"] == 0.0
    assert result.evidence_quality["cross_source_corroboration"] == 0.0
    assert result.confidence_level != "HIGH"
    assert any(
        "supporting evidence IDs did not match" in limitation
        for limitation in result.confidence_limitations
    )


def make_availability_scenario():
    target = make_event(
        event_id=101,
        service_name="payment",
        event_type="trace",
        status="ERROR",
    ).model_copy(update={
        "trace_id": "trace-availability-1",
        "span_id": "payment-span",
        "parent_span_id": "caller-span",
        "attributes": {
            "http.response.status_code": 503
        },
    })

    caller = make_event(
        event_id=102,
        service_name="checkout",
        event_type="trace",
        status="ERROR",
    ).model_copy(update={
        "trace_id": "trace-availability-1",
        "span_id": "caller-span",
    })

    log = make_event(
        event_id=103,
        service_name="payment",
        event_type="log",
        message="Payment processor unavailable",
    )

    candidate = make_candidate(
        supporting_evidence_ids=[101, 103]
    )

    return [target, caller, log], candidate


def test_linked_availability_evidence_consistency():
    events, candidate = make_availability_scenario()

    evidence = make_evidence(
        events,
        topology=make_topology(),
    )

    result = assess_evidence_confidence(
        evidence,
        candidate,
    )

    assert result.evidence_quality[
        "evidence_consistency"
    ] == 100.0

    assert result.confidence_score == pytest.approx(
        72.5
    )

    assert result.confidence_level == "HIGH"

    assert candidate.verification_status == "HYPOTHESIS"


def test_conflicting_dependency_span_blocks_high_confidence():
    events, candidate = make_availability_scenario()

    conflict = events[0].model_copy(update={
        "event_id": 104,
        "status": "OK",
        "attributes": {
            "http.response.status_code": 200
        },
    })

    evidence = make_evidence(
        events + [conflict],
        topology=make_topology(),
    )

    result = assess_evidence_confidence(
        evidence,
        candidate,
    )

    assert result.evidence_quality[
        "evidence_consistency"
    ] == 0.0

    assert result.confidence_level != "HIGH"


def test_unlinked_trace_cannot_establish_consistency():
    events, candidate = make_availability_scenario()

    events[1] = events[1].model_copy(update={
        "span_id": "unrelated-span",
    })

    evidence = make_evidence(
        events,
        topology=make_topology(),
    )

    result = assess_evidence_confidence(
        evidence,
        candidate,
    )

    assert result.evidence_quality[
        "evidence_consistency"
    ] is None

    assert result.confidence_level != "HIGH"


def test_missing_topology_blocks_consistency():
    events, candidate = make_availability_scenario()

    result = assess_evidence_confidence(
        make_evidence(events),
        candidate,
    )

    assert result.evidence_quality[
        "evidence_consistency"
    ] is None

    assert result.confidence_level != "HIGH"


def test_explicit_conflicting_log_blocks_high_confidence():
    events, candidate = make_availability_scenario()

    conflict = make_event(
        event_id=105,
        event_type="log",
        service_name="payment",
        message="Failure ruled out",
    ).model_copy(update={
        "trace_id": "trace-availability-1",
    })

    evidence = make_evidence(
        events + [conflict],
        topology=make_topology(),
    )

    result = assess_evidence_confidence(
        evidence,
        candidate,
    )

    assert result.evidence_quality[
        "evidence_consistency"
    ] == 0.0

    assert result.confidence_level != "HIGH"