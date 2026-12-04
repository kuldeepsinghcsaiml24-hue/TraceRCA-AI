from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from backend.app.telemetry.normalized import NormalizedTelemetry
from backend.app.telemetry.rca_models import RCACandidate
from backend.app.telemetry.rca_verification import (
    check_availability_evidence,
)


@pytest.fixture
def scenario():
    now = datetime.now(timezone.utc)

    caller = NormalizedTelemetry(
        event_id=63,
        event_type="trace",
        timestamp=now,
        service_name="order-service",
        trace_id="trace-1",
        span_id="caller-span",
        status="ERROR",
    )

    target = NormalizedTelemetry(
        event_id=70,
        event_type="trace",
        timestamp=now,
        service_name="payment-service",
        trace_id="trace-1",
        span_id="payment-span",
        parent_span_id="caller-span",
        status="ERROR",
        attributes={
            "http.response.status_code": 503
        },
    )

    evidence = SimpleNamespace(
        evidence_status="AVAILABLE",
        incident=SimpleNamespace(
            service_name="order-service",
            start_time=now - timedelta(minutes=5),
            end_time=now + timedelta(minutes=5),
        ),
        topology=SimpleNamespace(
            dependencies=[
                SimpleNamespace(
                    source_service="order-service",
                    target_service="payment-service",
                )
            ]
        ),
        telemetry_events=[caller, target],
    )

    candidate = RCACandidate(
        service_name="payment-service",
        hypothesis="Possible payment service failure.",
        ranking_score=80,
        supporting_evidence_ids=[70],
    )

    return evidence, candidate, caller, target


def test_valid_dependency_failure(scenario):
    evidence, candidate, _, _ = scenario

    result = check_availability_evidence(
        evidence, candidate
    )

    assert result.corroborated is True
    assert result.evidence_ids == ("70", "63")
    assert candidate.verification_status == "HYPOTHESIS"


@pytest.mark.parametrize(
    "invalid_case",
    [
        "missing_topology",
        "missing_dependency",
        "partial_evidence",
        "different_trace",
        "wrong_parent_span",
        "wrong_http_status",
        "missing_support",
        "contradictory_evidence",
        "outside_window",
    ],
)
def test_invalid_evidence_rejected(
    scenario, invalid_case
):
    evidence, candidate, caller, target = scenario

    if invalid_case == "missing_topology":
        evidence.topology = None

    elif invalid_case == "missing_dependency":
        evidence.topology.dependencies = []

    elif invalid_case == "partial_evidence":
        evidence.evidence_status = "PARTIAL"

    elif invalid_case == "different_trace":
        target.trace_id = "different-trace"

    elif invalid_case == "wrong_parent_span":
        target.parent_span_id = "unrelated-span"

    elif invalid_case == "wrong_http_status":
        target.attributes = {
            "http.response.status_code": 200
        }

    elif invalid_case == "missing_support":
        candidate.supporting_evidence_ids = []

    elif invalid_case == "contradictory_evidence":
        candidate.contradictory_evidence_ids = [99]

    elif invalid_case == "outside_window":
        target.timestamp = (
            evidence.incident.end_time
            + timedelta(seconds=1)
        )

    result = check_availability_evidence(
        evidence, candidate
    )

    assert result.corroborated is False
    assert result.evidence_ids == ()
    assert candidate.verification_status == "HYPOTHESIS"