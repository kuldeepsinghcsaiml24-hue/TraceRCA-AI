"""Relative health comparison and recovery assessment."""

import math
from datetime import datetime, timezone
from uuid import UUID, uuid4

from .health_baseline_collector import HealthBaselineCollection
from .health_post_remediation_collector import (
    HealthPostRemediationCollection,
)
from .health_comparison_schemas import (
    ComparisonDirection,
    HealthComparisonResult,
    HealthMetricComparison,
    HealthSignalComparison,
)
from .health_verification_schemas import (
    HealthEvidenceStatus,
    HealthStatus,
)


_PRIMARY_SIGNALS = (
    "error_rate_pct",
    "average_latency_ms",
    "p95_latency_ms",
)


def _percentage_change(
    baseline: float,
    post: float,
) -> float | None:
    """Return percentage change when the baseline is nonzero."""

    if baseline == 0:
        return None

    return ((post - baseline) / abs(baseline)) * 100.0


def _compare_lower_is_better(
    baseline: float | None,
    post: float | None,
    signal_name: str,
) -> HealthSignalComparison:
    """Compare a signal for which lower values indicate improvement."""

    if baseline is None or post is None:
        return HealthSignalComparison(
            signal_name=signal_name,
            outcome="UNAVAILABLE",
        )

    absolute_change = post - baseline
    percentage_change = _percentage_change(baseline, post)

    if math.isclose(baseline, post, rel_tol=1e-9, abs_tol=1e-9):
        outcome = "UNCHANGED"
    elif post < baseline:
        outcome = "IMPROVED"
    else:
        outcome = "WORSENED"

    return HealthSignalComparison(
        signal_name=signal_name,
        baseline_value=baseline,
        post_remediation_value=post,
        absolute_change=absolute_change,
        percentage_change=percentage_change,
        outcome=outcome,
    )


def _compare_metric(
    baseline_metric,
    post_metric,
    direction: ComparisonDirection,
) -> HealthMetricComparison:
    """Compare matching metrics while preserving one-sided evidence."""

    if baseline_metric is None or post_metric is None:
        return HealthMetricComparison(
            metric_name=(
                baseline_metric.metric_name
                if baseline_metric is not None
                else post_metric.metric_name
            ),
            direction=direction,
            baseline_value=(
                baseline_metric.average_value
                if baseline_metric is not None
                else None
            ),
            post_remediation_value=(
                post_metric.average_value
                if post_metric is not None
                else None
            ),
            baseline_sample_count=(
                baseline_metric.sample_count
                if baseline_metric is not None
                else 0
            ),
            post_remediation_sample_count=(
                post_metric.sample_count
                if post_metric is not None
                else 0
            ),
            outcome="UNAVAILABLE",
        )

    baseline = baseline_metric.average_value
    post = post_metric.average_value

    absolute_change = post - baseline
    percentage_change = _percentage_change(baseline, post)

    if direction == "UNKNOWN":
        outcome = "NOT_CLASSIFIED"
    elif math.isclose(baseline, post, rel_tol=1e-9, abs_tol=1e-9):
        outcome = "UNCHANGED"
    elif direction == "LOWER_IS_BETTER":
        outcome = "IMPROVED" if post < baseline else "WORSENED"
    else:
        outcome = "IMPROVED" if post > baseline else "WORSENED"

    return HealthMetricComparison(
        metric_name=baseline_metric.metric_name,
        direction=direction,
        baseline_value=baseline,
        post_remediation_value=post,
        baseline_sample_count=baseline_metric.sample_count,
        post_remediation_sample_count=post_metric.sample_count,
        absolute_change=absolute_change,
        percentage_change=percentage_change,
        outcome=outcome,
    )

def _determine_evidence_status(
    baseline: HealthBaselineCollection,
    post: HealthPostRemediationCollection,
) -> HealthEvidenceStatus:
    """Combine evidence availability from both observation windows."""

    if (
        baseline.evidence_status == "AVAILABLE"
        and post.evidence_status == "AVAILABLE"
    ):
        return "AVAILABLE"

    if (
        baseline.evidence_status == "INSUFFICIENT"
        or post.evidence_status == "INSUFFICIENT"
    ):
        return "INSUFFICIENT"

    return "PARTIAL"


def _determine_health_status(
    comparisons: list[HealthSignalComparison],
    evidence_status: HealthEvidenceStatus,
) -> HealthStatus:
    """Determine relative health conservatively."""

    if len(comparisons) != len(_PRIMARY_SIGNALS):
        return "INSUFFICIENT_DATA"

    outcomes = [item.outcome for item in comparisons]
    comparable = [
        outcome for outcome in outcomes
        if outcome != "UNAVAILABLE"
    ]

    if not comparable:
        return "INSUFFICIENT_DATA"

    has_unavailable = "UNAVAILABLE" in outcomes
    has_worsening = "WORSENED" in comparable

    if has_worsening:
        if (
            evidence_status == "AVAILABLE"
            and not has_unavailable
            and len(comparable) == len(_PRIMARY_SIGNALS)
            and all(outcome == "WORSENED" for outcome in comparable)
        ):
            return "UNHEALTHY"

        return "DEGRADED"

    if evidence_status != "AVAILABLE" or has_unavailable:
        return "INSUFFICIENT_DATA"

    if all(outcome in ("IMPROVED", "UNCHANGED") for outcome in comparable):
        return "HEALTHY"

    return "INSUFFICIENT_DATA"

def compare_health_evidence(
    baseline: HealthBaselineCollection,
    post_remediation: HealthPostRemediationCollection,
    *,
    execution_id: UUID,
    incident_id: UUID,
    metric_directions: dict[str, ComparisonDirection] | None = None,
    evaluated_at: datetime | None = None,
) -> HealthComparisonResult:
    """
    Compare pre-remediation and post-remediation evidence.

    HEALTHY means all three primary signals are comparable and none
    regressed relative to baseline. It does not assert SLO compliance.
    """

    current_time = evaluated_at or datetime.now(timezone.utc)

    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("evaluated_at must be timezone-aware.")

    baseline_measurement = baseline.measurement
    post_measurement = post_remediation.measurement

    if baseline_measurement.service_name != post_measurement.service_name:
        raise ValueError("Baseline and post-remediation services must match.")

    if baseline_measurement.window_end > post_measurement.window_start:
        raise ValueError(
            "Baseline and post-remediation observation windows must not overlap."
        )

    if (
        baseline_measurement.window_start >= baseline_measurement.window_end
        or post_measurement.window_start >= post_measurement.window_end
    ):
        raise ValueError("Health observation windows must be valid.")

    service_name = baseline_measurement.service_name

    evidence_status = _determine_evidence_status(
        baseline,
        post_remediation,
    )

    primary_comparisons = [
        _compare_lower_is_better(
            getattr(baseline_measurement, signal_name),
            getattr(post_measurement, signal_name),
            signal_name,
        )
        for signal_name in _PRIMARY_SIGNALS
    ]

    baseline_metrics = {
        item.metric_name: item
        for item in baseline_measurement.metrics
    }
    post_metrics = {
        item.metric_name: item
        for item in post_measurement.metrics
    }

    directions = metric_directions or {}

    unknown_directions = set(directions) - (
        set(baseline_metrics) | set(post_metrics)
    )
    if unknown_directions:
        raise ValueError(
            "Metric directions contain unknown metric names: "
            + ", ".join(sorted(unknown_directions))
        )

    invalid_directions = {
        name: direction
        for name, direction in directions.items()
        if direction not in (
            "LOWER_IS_BETTER",
            "HIGHER_IS_BETTER",
            "UNKNOWN",
        )
    }
    if invalid_directions:
        raise ValueError("Metric directions contain unsupported values.")

    metric_comparisons = []

    for metric_name in sorted(set(baseline_metrics) | set(post_metrics)):
        direction = directions.get(metric_name, "UNKNOWN")

        metric_comparisons.append(
            _compare_metric(
                baseline_metrics.get(metric_name),
                post_metrics.get(metric_name),
                direction,
            )
        )

    if any(
        item.outcome == "UNAVAILABLE"
        for item in primary_comparisons
    ) and evidence_status == "AVAILABLE":
        evidence_status = "PARTIAL"

    status = _determine_health_status(
        primary_comparisons,
        evidence_status,
    )

    findings = [
        *baseline.findings,
        *post_remediation.findings,
    ]

    for comparison in primary_comparisons:
        findings.append(
            f"{comparison.signal_name}: {comparison.outcome}."
        )

    for comparison in metric_comparisons:
        findings.append(
            f"Metric '{comparison.metric_name}': {comparison.outcome}."
        )

    if status == "HEALTHY":
        findings.append(
            "No regression was observed across the three comparable "
            "primary signals. This is a relative assessment, not SLO compliance."
        )
    elif status == "DEGRADED":
        findings.append(
            "At least one primary health signal worsened relative to baseline."
        )
    elif status == "UNHEALTHY":
        findings.append(
            "All three primary health signals worsened relative to baseline."
        )
    else:
        findings.append(
            "Available evidence is insufficient for a complete relative "
            "health assessment."
        )

    return HealthComparisonResult(
        verification_id=uuid4(),
        execution_id=execution_id,
        incident_id=incident_id,
        service_name=service_name,
        status=status,
        evidence_status=evidence_status,
        baseline=baseline_measurement,
        post_remediation=post_measurement,
        primary_comparisons=primary_comparisons,
        metric_comparisons=metric_comparisons,
        findings=findings,
        evaluated_at=current_time,
    )



