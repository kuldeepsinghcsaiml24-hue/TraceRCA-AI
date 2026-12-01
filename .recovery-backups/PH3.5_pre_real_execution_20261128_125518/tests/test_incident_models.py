
from datetime import datetime, timedelta, timezone

from backend.app.telemetry.anomaly import Anomaly
from backend.app.telemetry.correlation import CorrelationResult
from backend.app.telemetry.incident import (
    IncidentContext,
    IncidentEvidence,
)
from backend.app.telemetry.normalized import NormalizedTelemetry


def test_incident_context_creation():
    now = datetime.now(timezone.utc)

    incident = IncidentContext(
        service_name="payment-service",
        start_time=now - timedelta(minutes=5),
        end_time=now,
    )

    assert incident.service_name == "payment-service"
    assert incident.start_time < incident.end_time
    assert incident.anomaly is None


def test_incident_evidence_with_no_evidence():
    now = datetime.now(timezone.utc)

    incident = IncidentContext(
        service_name="payment-service",
        start_time=now - timedelta(minutes=5),
        end_time=now,
    )

    evidence = IncidentEvidence(incident=incident)

    assert evidence.telemetry_events == []
    assert evidence.correlations == []
    assert evidence.topology is None
    assert evidence.evidence_status == "NONE"


def test_incident_evidence_with_telemetry_and_correlation():
    now = datetime.now(timezone.utc)

    incident = IncidentContext(
        service_name="payment-service",
        start_time=now - timedelta(minutes=5),
        end_time=now,
    )

    trace = NormalizedTelemetry(
        event_type="trace",
        timestamp=now,
        service_name="payment-service",
        trace_id="trace-123",
        span_id="span-123",
        status="ERROR",
    )

    log = NormalizedTelemetry(
        event_type="log",
        timestamp=now,
        service_name="payment-service",
        trace_id="trace-123",
        span_id="span-123",
        message="Database connection timeout",
    )

    correlation = CorrelationResult(
        source_event_id=trace.event_id,
        target_event_id=log.event_id,
        correlation_type="span_id",
        strength="VERY_STRONG",
        reason="Same trace_id and span_id",
    )

    evidence = IncidentEvidence(
        incident=incident,
        telemetry_events=[trace, log],
        correlations=[correlation],
        evidence_status="AVAILABLE",
    )

    assert len(evidence.telemetry_events) == 2
    assert len(evidence.correlations) == 1
    assert evidence.evidence_status == "AVAILABLE"


def test_incident_context_accepts_anomaly():
    now = datetime.now(timezone.utc)

    anomaly = Anomaly(
        service_name="payment-service",
        anomaly_type="LATENCY",
        timestamp=now,
        observed_value=500,
        expected_value=100,
        severity="HIGH",
        description="Payment latency is unusually high",
    )

    incident = IncidentContext(
        service_name="payment-service",
        start_time=now - timedelta(minutes=5),
        end_time=now,
        anomaly=anomaly,
    )

    assert incident.anomaly is not None
    assert incident.anomaly.severity == "HIGH"


def test_incident_context_rejects_equal_times():
    import pytest
    from pydantic import ValidationError

    now = datetime.now(timezone.utc)

    with pytest.raises(ValidationError):
        IncidentContext(
            service_name="payment-service",
            start_time=now,
            end_time=now,
        )


def test_incident_context_rejects_reversed_times():
    import pytest
    from pydantic import ValidationError

    now = datetime.now(timezone.utc)

    with pytest.raises(ValidationError):
        IncidentContext(
            service_name="payment-service",
            start_time=now,
            end_time=now - timedelta(minutes=1),
        )


def test_incident_context_rejects_naive_timestamps():
    import pytest
    from pydantic import ValidationError

    now = datetime.now()

    with pytest.raises(ValidationError):
        IncidentContext(
            service_name="payment-service",
            start_time=now - timedelta(minutes=5),
            end_time=now,
        )


def test_incident_context_rejects_whitespace_service_name():
    import pytest
    from pydantic import ValidationError

    now = datetime.now(timezone.utc)

    with pytest.raises(ValidationError):
        IncidentContext(
            service_name="   ",
            start_time=now - timedelta(minutes=5),
            end_time=now,
        )


def test_incident_evidence_marks_partial_when_source_unavailable():
    now = datetime.now(timezone.utc)
    incident = IncidentContext(
        service_name="payment-service",
        start_time=now - timedelta(minutes=5),
        end_time=now,
    )

    evidence = IncidentEvidence(
        incident=incident,
        unavailable_sources=["telemetry"],
    )

    assert evidence.evidence_status == "PARTIAL"


def test_incident_evidence_marks_available_with_telemetry():
    now = datetime.now(timezone.utc)
    incident = IncidentContext(
        service_name="payment-service",
        start_time=now - timedelta(minutes=5),
        end_time=now,
    )
    trace = NormalizedTelemetry(
        event_type="trace",
        timestamp=now,
        service_name="payment-service",
        trace_id="trace-step-2",
        span_id="span-step-2",
        status="OK",
    )

    evidence = IncidentEvidence(
        incident=incident,
        telemetry_events=[trace],
    )

    assert evidence.evidence_status == "AVAILABLE"
