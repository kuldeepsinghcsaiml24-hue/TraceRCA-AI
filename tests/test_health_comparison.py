from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.app.telemetry.health_baseline_collector import (
    HealthBaselineCollection,
)
from backend.app.telemetry.health_post_remediation_collector import (
    HealthPostRemediationCollection,
)
from backend.app.telemetry.health_verification_schemas import (
    HealthMetricMeasurement,
    HealthWindowMeasurement,
)
from backend.app.telemetry.health_comparison import (
    compare_health_evidence,
)


NOW = datetime.now(timezone.utc)
SERVICE = "payment-service"


def make_measurement(
    start,
    end,
    *,
    error_rate=10.0,
    average_latency=200.0,
    p95_latency=300.0,
    metrics=None,
    service_name=SERVICE,
):
    return HealthWindowMeasurement(
        service_name=service_name,
        window_start=start,
        window_end=end,
        classified_span_count=100,
        error_span_count=int(error_rate),
        average_latency_ms=average_latency,
        p95_latency_ms=p95_latency,
        error_rate_pct=error_rate,
        metrics=metrics or [],
    )


def make_collections(
    *,
    baseline_values=(10.0, 200.0, 300.0),
    post_values=(5.0, 150.0, 250.0),
    baseline_evidence="AVAILABLE",
    post_evidence="AVAILABLE",
):
    baseline_start = NOW - timedelta(minutes=35)
    baseline_end = NOW - timedelta(minutes=20)
    post_start = NOW - timedelta(minutes=10)
    post_end = NOW

    baseline = HealthBaselineCollection(
        evidence_status=baseline_evidence,
        measurement=make_measurement(
            baseline_start,
            baseline_end,
            error_rate=baseline_values[0],
            average_latency=baseline_values[1],
            p95_latency=baseline_values[2],
        ),
        findings=(),
    )

    post = HealthPostRemediationCollection(
        evidence_status=post_evidence,
        measurement=make_measurement(
            post_start,
            post_end,
            error_rate=post_values[0],
            average_latency=post_values[1],
            p95_latency=post_values[2],
        ),
        findings=(),
    )

    return baseline, post


def compare(baseline, post, **kwargs):
    return compare_health_evidence(
        baseline,
        post,
        execution_id=uuid4(),
        incident_id=uuid4(),
        **kwargs,
    )


def test_all_primary_signals_improved_returns_healthy():
    baseline, post = make_collections()

    result = compare(baseline, post)

    assert result.status == "HEALTHY"
    assert result.evidence_status == "AVAILABLE"
    assert len(result.primary_comparisons) == 3
    assert all(
        item.outcome == "IMPROVED"
        for item in result.primary_comparisons
    )


def test_all_primary_signals_worsened_returns_unhealthy():
    baseline, post = make_collections(
        baseline_values=(5.0, 100.0, 150.0),
        post_values=(10.0, 200.0, 300.0),
    )

    result = compare(baseline, post)

    assert result.status == "UNHEALTHY"
    assert all(
        item.outcome == "WORSENED"
        for item in result.primary_comparisons
    )


def test_mixed_primary_outcomes_return_degraded():
    baseline, post = make_collections(
        baseline_values=(10.0, 200.0, 300.0),
        post_values=(5.0, 250.0, 300.0),
    )

    result = compare(baseline, post)

    assert result.status == "DEGRADED"
    assert [item.outcome for item in result.primary_comparisons] == [
        "IMPROVED",
        "WORSENED",
        "UNCHANGED",
    ]


def test_partial_evidence_cannot_return_healthy():
    baseline, post = make_collections(
        baseline_evidence="AVAILABLE",
        post_evidence="PARTIAL",
    )

    result = compare(baseline, post)

    assert result.status == "INSUFFICIENT_DATA"
    assert result.evidence_status == "PARTIAL"


def test_service_mismatch_is_rejected():
    baseline, post = make_collections()

    mismatched_measurement = post.measurement.model_copy(
        update={"service_name": "order-service"}
    )
    post = replace(post, measurement=mismatched_measurement)

    with pytest.raises(ValueError, match="services must match"):
        compare(baseline, post)


def test_overlapping_windows_are_rejected():
    baseline, post = make_collections()

    overlapping_measurement = post.measurement.model_copy(
        update={
            "window_start": baseline.measurement.window_end
            - timedelta(seconds=1)
        }
    )
    post = replace(post, measurement=overlapping_measurement)

    with pytest.raises(ValueError, match="must not overlap"):
        compare(baseline, post)


def test_unknown_metric_direction_is_not_classified():
    baseline, post = make_collections()

    baseline_measurement = baseline.measurement.model_copy(
        update={
            "metrics": [
                HealthMetricMeasurement(
                    metric_name="queue_depth",
                    sample_count=5,
                    average_value=10.0,
                    latest_value=12.0,
                )
            ]
        }
    )
    post_measurement = post.measurement.model_copy(
        update={
            "metrics": [
                HealthMetricMeasurement(
                    metric_name="queue_depth",
                    sample_count=5,
                    average_value=5.0,
                    latest_value=4.0,
                )
            ]
        }
    )

    baseline = replace(baseline, measurement=baseline_measurement)
    post = replace(post, measurement=post_measurement)

    result = compare(baseline, post)

    metric = result.metric_comparisons[0]

    assert metric.metric_name == "queue_depth"
    assert metric.direction == "UNKNOWN"
    assert metric.outcome == "NOT_CLASSIFIED"


def test_configured_metric_direction_classifies_metric():
    baseline, post = make_collections()

    baseline_measurement = baseline.measurement.model_copy(
        update={
            "metrics": [
                HealthMetricMeasurement(
                    metric_name="queue_depth",
                    sample_count=5,
                    average_value=10.0,
                    latest_value=12.0,
                )
            ]
        }
    )
    post_measurement = post.measurement.model_copy(
        update={
            "metrics": [
                HealthMetricMeasurement(
                    metric_name="queue_depth",
                    sample_count=5,
                    average_value=5.0,
                    latest_value=4.0,
                )
            ]
        }
    )

    baseline = replace(baseline, measurement=baseline_measurement)
    post = replace(post, measurement=post_measurement)

    result = compare(
        baseline,
        post,
        metric_directions={"queue_depth": "LOWER_IS_BETTER"},
    )

    assert result.metric_comparisons[0].outcome == "IMPROVED"


def test_zero_baseline_does_not_cause_division_error():
    baseline, post = make_collections(
        baseline_values=(0.0, 0.0, 0.0),
        post_values=(0.0, 10.0, 20.0),
    )

    result = compare(baseline, post)

    assert result.primary_comparisons[0].percentage_change is None
    assert result.primary_comparisons[1].percentage_change is None
    assert result.primary_comparisons[2].percentage_change is None


def test_naive_evaluation_timestamp_is_rejected():
    baseline, post = make_collections()

    with pytest.raises(ValueError, match="timezone-aware"):
        compare(
            baseline,
            post,
            evaluated_at=datetime(2026, 11, 25, 12, 0, 0),
        )

def test_missing_primary_signal_downgrades_evidence_and_status():
    baseline, post = make_collections()

    post_measurement = post.measurement.model_copy(
        update={"p95_latency_ms": None}
    )
    post = replace(post, measurement=post_measurement)

    result = compare(baseline, post)

    assert result.evidence_status == "PARTIAL"
    assert result.status == "INSUFFICIENT_DATA"
    assert result.primary_comparisons[2].outcome == "UNAVAILABLE"


def test_missing_signal_with_observed_regression_returns_degraded():
    baseline, post = make_collections(
        baseline_values=(10.0, 200.0, 300.0),
        post_values=(15.0, 250.0, 300.0),
    )

    post_measurement = post.measurement.model_copy(
        update={"p95_latency_ms": None}
    )
    post = replace(post, measurement=post_measurement)

    result = compare(baseline, post)

    assert result.evidence_status == "PARTIAL"
    assert result.status == "DEGRADED"

def test_metric_available_in_only_one_window_preserves_its_value():
    baseline, post = make_collections()

    baseline_measurement = baseline.measurement.model_copy(
        update={
            "metrics": [
                HealthMetricMeasurement(
                    metric_name="queue_depth",
                    sample_count=5,
                    average_value=10.0,
                    latest_value=12.0,
                )
            ]
        }
    )

    baseline = replace(baseline, measurement=baseline_measurement)

    result = compare(baseline, post)
    metric = result.metric_comparisons[0]

    assert metric.outcome == "UNAVAILABLE"
    assert metric.baseline_value == 10.0
    assert metric.post_remediation_value is None
    assert metric.baseline_sample_count == 5
    assert metric.post_remediation_sample_count == 0
