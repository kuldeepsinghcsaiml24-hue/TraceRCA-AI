from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.telemetry.health_verification_schemas import (
    HealthMetricMeasurement,
    HealthVerificationRequest,
    HealthVerificationResult,
    HealthWindowMeasurement,
)


NOW = datetime.now(timezone.utc)


def make_window(**overrides):
    data = {
        "service_name": "payment-service",
        "window_start": NOW - timedelta(minutes=10),
        "window_end": NOW,
        "classified_span_count": 100,
        "error_span_count": 5,
        "average_latency_ms": 120.0,
        "p95_latency_ms": 250.0,
        "error_rate_pct": 5.0,
        "metrics": [],
    }
    data.update(overrides)
    return HealthWindowMeasurement(**data)


def make_result(**overrides):
    data = {
        "verification_id": uuid4(),
        "execution_id": uuid4(),
        "incident_id": uuid4(),
        "service_name": "payment-service",
        "status": "HEALTHY",
        "evidence_status": "AVAILABLE",
        "baseline": make_window(),
        "post_remediation": make_window(),
        "findings": ["Post-remediation telemetry is available."],
        "evaluated_at": NOW,
    }
    data.update(overrides)
    return HealthVerificationResult(**data)


def test_health_verification_request_accepts_execution_uuid():
    execution_id = uuid4()

    request = HealthVerificationRequest(execution_id=execution_id)

    assert request.execution_id == execution_id


def test_health_verification_request_rejects_extra_fields():
    with pytest.raises(ValidationError):
        HealthVerificationRequest(
            execution_id=uuid4(),
            service_name="payment-service",
        )


def test_health_metric_measurement_accepts_valid_data():
    metric = HealthMetricMeasurement(
        metric_name="cpu_usage",
        sample_count=10,
        average_value=65.5,
        latest_value=70.0,
    )

    assert metric.sample_count == 10
    assert metric.metric_name == "cpu_usage"


def test_health_metric_measurement_rejects_zero_samples():
    with pytest.raises(ValidationError):
        HealthMetricMeasurement(
            metric_name="cpu_usage",
            sample_count=0,
            average_value=65.5,
            latest_value=70.0,
        )


def test_health_window_accepts_valid_measurements():
    window = make_window()

    assert window.service_name == "payment-service"
    assert window.classified_span_count == 100
    assert window.error_span_count == 5


def test_health_window_rejects_naive_timestamp():
    with pytest.raises(ValidationError, match="timezone-aware"):
        make_window(
            window_start=datetime(2026, 11, 25, 10, 0),
        )


def test_health_window_rejects_invalid_time_range():
    with pytest.raises(ValidationError, match="later than"):
        make_window(
            window_start=NOW,
            window_end=NOW - timedelta(minutes=1),
        )


def test_health_window_rejects_more_errors_than_classified_spans():
    with pytest.raises(ValidationError, match="cannot exceed"):
        make_window(
            classified_span_count=5,
            error_span_count=10,
        )


def test_health_window_rejects_errors_without_classified_samples():
    with pytest.raises(ValidationError, match="cannot exceed"):
        make_window(
            classified_span_count=0,
            error_span_count=1,
        )


def test_health_result_accepts_valid_healthy_result():
    result = make_result()

    assert result.status == "HEALTHY"
    assert result.evidence_status == "AVAILABLE"


def test_health_result_rejects_healthy_with_insufficient_evidence():
    with pytest.raises(ValidationError, match="requires available evidence"):
        make_result(evidence_status="INSUFFICIENT")


def test_health_result_rejects_insufficient_data_with_available_evidence():
    with pytest.raises(ValidationError, match="fully available"):
        make_result(
            status="INSUFFICIENT_DATA",
            evidence_status="AVAILABLE",
        )


def test_health_result_rejects_mismatched_service_names():
    with pytest.raises(ValidationError, match="must match"):
        make_result(
            post_remediation=make_window(service_name="order-service"),
        )


def test_health_result_rejects_naive_evaluation_timestamp():
    with pytest.raises(ValidationError, match="timezone-aware"):
        make_result(evaluated_at=datetime(2026, 11, 25, 10, 0))


def test_health_window_accepts_missing_optional_measurements():
    window = make_window(
        average_latency_ms=None,
        p95_latency_ms=None,
        error_rate_pct=None,
    )

    assert window.average_latency_ms is None
    assert window.p95_latency_ms is None
    assert window.error_rate_pct is None


def test_health_result_rejects_healthy_without_baseline():
    with pytest.raises(ValidationError, match="requires baseline"):
        make_result(baseline=None)


def test_health_result_rejects_healthy_with_partial_evidence():
    with pytest.raises(ValidationError, match="requires available evidence"):
        make_result(evidence_status="PARTIAL")


def test_health_result_rejects_degraded_without_post_measurement():
    with pytest.raises(ValidationError, match="requires baseline"):
        make_result(
            status="DEGRADED",
            evidence_status="PARTIAL",
            post_remediation=None,
        )

