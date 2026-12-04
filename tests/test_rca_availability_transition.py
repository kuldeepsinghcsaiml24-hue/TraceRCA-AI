from datetime import datetime, timedelta, timezone

from backend.app.telemetry.incident import (
    IncidentContext,
    IncidentEvidence,
)
from backend.app.telemetry.normalized import NormalizedTelemetry
from backend.app.telemetry.rca_models import RCACandidate
from backend.app.telemetry.topology import (
    DependencyEdge,
    ServiceNode,
    TopologyResponse,
)
from backend.app.telemetry.evidence_confidence import (
    assess_evidence_confidence,
)
from backend.app.telemetry.rca_verification import (
    verify_availability_candidate,
)


NOW = datetime.now(timezone.utc)


def make_case(trace_count=2):
    events = []
    supporting_ids = []

    for index in range(trace_count):
        base = index * 3
        trace_id = f"trace-{index}"
        caller_span = f"caller-{index}"
        target_span = f"target-{index}"

        events.extend([
            NormalizedTelemetry(
                event_id=base + 1,
                event_type="trace",
                timestamp=NOW,
                service_name="order-service",
                trace_id=trace_id,
                span_id=caller_span,
                status="ERROR",
            ),
            NormalizedTelemetry(
                event_id=base + 2,
                event_type="trace",
                timestamp=NOW,
                service_name="payment-service",
                trace_id=trace_id,
                span_id=target_span,
                parent_span_id=caller_span,
                status="ERROR",
                attributes={
                    "http.response.status_code": 503,
                },
            ),
            NormalizedTelemetry(
                event_id=base + 3,
                event_type="log",
                timestamp=NOW,
                service_name="payment-service",
                trace_id=trace_id,
                message="Payment processor unavailable",
            ),
        ])

        supporting_ids.extend([base + 2, base + 3])

    topology = TopologyResponse(
        services=[
            ServiceNode(
                service_name=name,
                first_seen=NOW,
                last_seen=NOW,
            )
            for name in (
                "order-service",
                "payment-service",
            )
        ],
        dependencies=[
            DependencyEdge(
                source_service="order-service",
                target_service="payment-service",
                first_seen=NOW,
                last_seen=NOW,
            )
        ],
    )

    evidence = IncidentEvidence(
        incident=IncidentContext(
            service_name="order-service",
            start_time=NOW - timedelta(minutes=5),
            end_time=NOW + timedelta(minutes=5),
        ),
        telemetry_events=events,
        topology=topology,
        upstream_dependencies=["payment-service"],
    )

    candidate = RCACandidate(
        service_name="payment-service",
        hypothesis="Payment service availability failure",
        ranking_score=80,
        supporting_evidence_ids=supporting_ids,
    )

    candidate.confidence_assessment = (
        assess_evidence_confidence(evidence, candidate)
    )

    return evidence, candidate


def test_multiple_corroborated_traces_are_verified():
    evidence, candidate = make_case()

    assert candidate.confidence_assessment.confidence_level == "HIGH"

    result = verify_availability_candidate(evidence, candidate)

    assert result.verification_status == "VERIFIED"


def test_single_failed_trace_remains_hypothesis():
    evidence, candidate = make_case(trace_count=1)

    result = verify_availability_candidate(evidence, candidate)

    assert result.verification_status == "HYPOTHESIS"


def test_missing_confidence_blocks_verification():
    evidence, candidate = make_case()
    candidate.confidence_assessment = None

    result = verify_availability_candidate(evidence, candidate)

    assert result.verification_status == "HYPOTHESIS"


def test_contradictory_evidence_blocks_verification():
    evidence, candidate = make_case()
    candidate.contradictory_evidence_ids = [999]

    result = verify_availability_candidate(evidence, candidate)

    assert result.verification_status == "HYPOTHESIS"


def test_conflicting_trace_blocks_verification():
    evidence, candidate = make_case()

    evidence.telemetry_events.append(
        NormalizedTelemetry(
            event_id=999,
            event_type="trace",
            timestamp=NOW,
            service_name="order-service",
            trace_id="trace-1",
            span_id="caller-1",
            status="OK",
        )
    )

    result = verify_availability_candidate(evidence, candidate)

    assert result.verification_status == "HYPOTHESIS"


def test_verification_preserves_original_candidate():
    evidence, candidate = make_case()

    result = verify_availability_candidate(evidence, candidate)

    assert candidate.verification_status == "HYPOTHESIS"
    assert result.candidate_id == candidate.candidate_id
    assert result.ranking_score == candidate.ranking_score


def test_rejected_candidate_cannot_be_promoted():
    evidence, candidate = make_case()
    candidate.verification_status = "REJECTED"

    result = verify_availability_candidate(evidence, candidate)

    assert result.verification_status == "REJECTED"