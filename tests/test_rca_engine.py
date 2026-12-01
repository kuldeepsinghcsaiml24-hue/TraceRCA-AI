
from datetime import datetime, timezone
from uuid import uuid4

from backend.app.telemetry.anomaly import Anomaly
from backend.app.telemetry.incident import IncidentContext, IncidentEvidence
from backend.app.telemetry.normalized import NormalizedTelemetry
from backend.app.telemetry.rca_engine import rank_root_causes
from backend.app.telemetry.temporal_analysis import (
    TemporalAnalysisResult,
    TemporalEvent,
    analyze_temporal_events,
)
from backend.app.telemetry.topology import (
    DependencyEdge,
    ServiceNode,
    TopologyResponse,
)


INCIDENT_TIME = datetime(2026, 10, 25, 12, 0, tzinfo=timezone.utc)


def make_event(
    event_id,
    service_name,
    event_type="log",
    *,
    timestamp=None,
    status=None,
    message=None,
    metric_name=None,
    metric_value=None,
):
    return NormalizedTelemetry(
        event_id=event_id,
        event_type=event_type,
        timestamp=timestamp or INCIDENT_TIME,
        service_name=service_name,
        status=status,
        message=message,
        metric_name=metric_name,
        metric_value=metric_value,
    )


def make_topology():
    return TopologyResponse(
        services=[
            ServiceNode(
                service_name=name,
                first_seen=INCIDENT_TIME,
                last_seen=INCIDENT_TIME,
            )
            for name in ("checkout", "payment", "inventory")
        ],
        # checkout depends on payment; payment depends on inventory.
        dependencies=[
            DependencyEdge(
                source_service="checkout",
                target_service="payment",
                first_seen=INCIDENT_TIME,
                last_seen=INCIDENT_TIME,
            ),
            DependencyEdge(
                source_service="payment",
                target_service="inventory",
                first_seen=INCIDENT_TIME,
                last_seen=INCIDENT_TIME,
            ),
        ],
    )


def make_evidence(events, *, anomaly=None, topology=None, temporal=None):
    incident = IncidentContext(
        incident_id=uuid4(),
        service_name="checkout",
        start_time=INCIDENT_TIME.replace(minute=0),
        end_time=INCIDENT_TIME.replace(minute=30),
        anomaly=anomaly,
    )

    upstream = ["payment", "inventory"] if topology else []

    return IncidentEvidence(
        incident=incident,
        telemetry_events=events,
        topology=topology,
        upstream_dependencies=upstream,
        temporal_analysis=temporal,
    )


def test_erroring_upstream_service_ranks_as_candidate():
    events = [
        make_event(
            101,
            "payment",
            "trace",
            status="ERROR",
            timestamp=INCIDENT_TIME.replace(minute=1),
        ),
        make_event(
            102,
            "payment",
            "log",
            message="Payment processing failed",
            timestamp=INCIDENT_TIME.replace(minute=2),
        ),
        make_event(
            103,
            "checkout",
            "log",
            message="Checkout request failed",
            timestamp=INCIDENT_TIME.replace(minute=3),
        ),
    ]

    anomaly = Anomaly(
        service_name="checkout",
        anomaly_type="ERROR_RATE",
        timestamp=INCIDENT_TIME.replace(minute=3),
        observed_value=0.8,
        expected_value=0.01,
        severity="HIGH",
        description="Checkout error rate increased",
    )

    topology = make_topology()
    temporal = analyze_temporal_events(
        events,
        anomaly,
        incident_service_name="checkout",
        topology=topology,
        upstream_dependencies=["payment", "inventory"],
    )

    result = rank_root_causes(
        make_evidence(
            events,
            anomaly=anomaly,
            topology=topology,
            temporal=temporal,
        )
    )

    assert result.investigation_status == "CANDIDATES_FOUND"
    assert result.candidates

    payment = next(
        candidate
        for candidate in result.candidates
        if candidate.service_name == "payment"
    )
    assert payment.ranking_score > 0
    assert payment.verification_status == "HYPOTHESIS"
    assert 101 in payment.supporting_evidence_ids
    assert 102 in payment.supporting_evidence_ids


def test_candidates_are_sorted_by_score_then_service_name():
    events = [
        make_event(201, "payment", "trace", status="ERROR"),
        make_event(202, "inventory", "log", message="Inventory timeout"),
    ]

    result = rank_root_causes(make_evidence(events))

    assert result.candidates
    expected = sorted(
        result.candidates,
        key=lambda candidate: (
            -candidate.ranking_score,
            candidate.service_name,
        ),
    )
    assert [
        candidate.service_name for candidate in result.candidates
    ] == [candidate.service_name for candidate in expected]


def test_no_telemetry_returns_insufficient_evidence():
    result = rank_root_causes(make_evidence([]))

    assert result.investigation_status == "INSUFFICIENT_EVIDENCE"
    assert result.evidence_status == "NONE"
    assert result.candidates == []


def test_healthy_telemetry_does_not_create_fault_candidate():
    events = [
        make_event(301, "checkout", "trace", status="OK"),
        make_event(302, "payment", "log", message="Payment request received"),
    ]

    result = rank_root_causes(make_evidence(events))

    assert result.candidates == []
    assert result.investigation_status == "INSUFFICIENT_EVIDENCE"


def test_ranking_is_deterministic_for_same_evidence():
    events = [
        make_event(401, "payment", "trace", status="ERROR"),
        make_event(402, "checkout", "log", message="Checkout timeout"),
    ]
    evidence = make_evidence(events)

    first = rank_root_causes(evidence)
    second = rank_root_causes(evidence)

    first_ranking = [
        (candidate.service_name, candidate.ranking_score)
        for candidate in first.candidates
    ]
    second_ranking = [
        (candidate.service_name, candidate.ranking_score)
        for candidate in second.candidates
    ]

    assert first_ranking == second_ranking


def test_candidate_scores_are_bounded_and_not_probabilities():
    events = [
        make_event(501, "payment", "trace", status="ERROR"),
        make_event(502, "payment", "log", message="Payment exception"),
    ]

    result = rank_root_causes(make_evidence(events))

    for candidate in result.candidates:
        assert 0 <= candidate.ranking_score <= 100
        assert candidate.verification_status == "HYPOTHESIS"
        assert any(
            "not probabilities" in limitation
            for limitation in result.limitations
        )


def test_topology_alone_does_not_create_root_cause_candidate():
    topology = make_topology()
    events = [
        make_event(601, "checkout", "log", message="Request received"),
    ]

    result = rank_root_causes(
        make_evidence(events, topology=topology)
    )

    assert all(
        candidate.service_name != "payment"
        for candidate in result.candidates
    )


def test_missing_temporal_analysis_is_reported_as_limitation():
    events = [
        make_event(701, "payment", "trace", status="ERROR"),
    ]

    result = rank_root_causes(make_evidence(events))

    payment = next(
        candidate
        for candidate in result.candidates
        if candidate.service_name == "payment"
    )

    assert "Temporal analysis was unavailable." in payment.limitations



def test_failed_dependency_named_in_caller_log_ranks_above_caller():
    events = [
        make_event(
            801,
            "checkout",
            "trace",
            status="ERROR",
        ),
        make_event(
            802,
            "checkout",
            "log",
            message=(
                "Payment service request failed: "
                "All connection attempts failed"
            ),
        ),
    ]

    result = rank_root_causes(
        make_evidence(
            events,
            topology=make_topology(),
        )
    )

    assert result.candidates
    assert result.candidates[0].service_name == "payment"



def test_healthy_event_before_anomaly_is_not_supporting_evidence():
    anomaly = Anomaly(
        service_name="checkout",
        anomaly_type="ERROR_RATE",
        timestamp=INCIDENT_TIME,
        observed_value=0.8,
        expected_value=0.01,
        severity="HIGH",
        description="Checkout error rate increased",
    )
    events = [
        make_event(
            901,
            "checkout",
            "trace",
            status="OK",
            timestamp=INCIDENT_TIME.replace(second=30),
        ),
    ]
    # Place the healthy event before the anomaly.
    from datetime import timedelta
    events[0].timestamp = INCIDENT_TIME - timedelta(seconds=30)

    temporal = analyze_temporal_events(events, anomaly)
    result = rank_root_causes(
        make_evidence(events, anomaly=anomaly, temporal=temporal)
    )

    checkout = next(
        candidate
        for candidate in result.candidates
        if candidate.service_name == "checkout"
    )

    assert 901 not in checkout.supporting_evidence_ids


def test_erroring_event_before_anomaly_is_supporting_evidence():
    anomaly = Anomaly(
        service_name="checkout",
        anomaly_type="ERROR_RATE",
        timestamp=INCIDENT_TIME,
        observed_value=0.8,
        expected_value=0.01,
        severity="HIGH",
        description="Checkout error rate increased",
    )
    from datetime import timedelta
    events = [
        make_event(
            902,
            "checkout",
            "trace",
            status="ERROR",
            timestamp=INCIDENT_TIME - timedelta(seconds=30),
        ),
    ]

    temporal = analyze_temporal_events(events, anomaly)
    result = rank_root_causes(
        make_evidence(events, anomaly=anomaly, temporal=temporal)
    )

    checkout = next(
        candidate
        for candidate in result.candidates
        if candidate.service_name == "checkout"
    )

    assert 902 in checkout.supporting_evidence_ids


def test_healthy_event_after_anomaly_is_not_supporting_evidence():
    from datetime import timedelta

    anomaly = Anomaly(
        service_name="checkout",
        anomaly_type="ERROR_RATE",
        timestamp=INCIDENT_TIME,
        observed_value=0.8,
        expected_value=0.01,
        severity="HIGH",
        description="Checkout error rate increased",
    )
    events = [
        make_event(
            903,
            "checkout",
            "trace",
            status="OK",
            timestamp=INCIDENT_TIME + timedelta(seconds=30),
        ),
    ]

    temporal = analyze_temporal_events(events, anomaly)
    result = rank_root_causes(
        make_evidence(events, anomaly=anomaly, temporal=temporal)
    )

    checkout = next(
        candidate
        for candidate in result.candidates
        if candidate.service_name == "checkout"
    )

    assert 903 not in checkout.supporting_evidence_ids
def test_d26_confidence_assessment_is_attached_to_each_candidate():
    from backend.app.telemetry.rca_models import CONFIDENCE_DIMENSIONS

    events = [
        make_event(
            9901,
            "payment",
            "trace",
            status="ERROR",
            timestamp=INCIDENT_TIME.replace(minute=1),
        ),
        make_event(
            9902,
            "checkout",
            "log",
            message="Checkout request failed",
            timestamp=INCIDENT_TIME.replace(minute=2),
        ),
    ]

    result = rank_root_causes(make_evidence(events))

    assert result.candidates
    for candidate in result.candidates:
        assessment = candidate.confidence_assessment
        assert assessment is not None
        assert set(assessment.evidence_quality) == set(
            CONFIDENCE_DIMENSIONS
        )
        assert 0 <= assessment.confidence_score <= 100
        assert assessment.confidence_level in {"LOW", "MODERATE", "HIGH"}
        assert candidate.verification_status == "HYPOTHESIS"


def test_d26_assessment_does_not_change_d25_ranking_scores_or_order(
    monkeypatch,
):
    import backend.app.telemetry.rca_engine as rca_engine

    events = [
        make_event(
            9911,
            "payment",
            "trace",
            status="ERROR",
            timestamp=INCIDENT_TIME.replace(minute=1),
        ),
        make_event(
            9912,
            "checkout",
            "log",
            message="Checkout request failed",
            timestamp=INCIDENT_TIME.replace(minute=2),
        ),
    ]

    scores_before_assessment = {}
    original_assessor = rca_engine.assess_evidence_confidence

    def recording_assessor(evidence, candidate):
        scores_before_assessment[candidate.service_name] = (
            candidate.ranking_score
        )
        return original_assessor(evidence, candidate)

    monkeypatch.setattr(
        rca_engine,
        "assess_evidence_confidence",
        recording_assessor,
    )

    result = rca_engine.rank_root_causes(make_evidence(events))

    scores_after_assessment = {
        candidate.service_name: candidate.ranking_score
        for candidate in result.candidates
    }

    assert scores_before_assessment
    assert scores_after_assessment == scores_before_assessment
    assert result.candidates == sorted(
        result.candidates,
        key=lambda candidate: (
            -candidate.ranking_score,
            candidate.service_name,
        ),
    )
    assert all(
        candidate.confidence_assessment is not None
        for candidate in result.candidates
    )
