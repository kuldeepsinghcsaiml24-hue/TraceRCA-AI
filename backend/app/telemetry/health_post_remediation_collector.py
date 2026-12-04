"""Collect post-remediation health evidence for a successful execution."""

from .health_status_classifier import classify_health_status

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from statistics import mean
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.models import TelemetryEvent
from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.db.remediation_execution import RemediationExecutionRecord

from .health_baseline_collector import _percentile_95
from .health_verification_schemas import (
    HealthMetricMeasurement,
    HealthWindowMeasurement,
)
from .remediation_execution_authorization import _load_authorization_snapshot
from .remediation_policy_config import DEFAULT_REMEDIATION_POLICY


DEFAULT_POST_REMEDIATION_WINDOW_MINUTES = 15


class PostRemediationCollectionError(RuntimeError):
    """Raised when post-remediation evidence cannot be safely collected."""


@dataclass(frozen=True)
class HealthPostRemediationCollection:
    evidence_status: str
    measurement: HealthWindowMeasurement
    findings: tuple[str, ...]


def _require_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise PostRemediationCollectionError(
            f"{field_name} must be timezone-aware."
        )


async def collect_post_remediation_health_evidence(
    db: AsyncSession,
    *,
    execution_id: UUID,
    window_minutes: int = DEFAULT_POST_REMEDIATION_WINDOW_MINUTES,
    now: datetime | None = None,
) -> HealthPostRemediationCollection:
    """
    Collect telemetry strictly after successful remediation completion.

    The full observation window must have elapsed before collection.
    This function only reads data and never modifies execution or approval
    records.
    """

    if not isinstance(window_minutes, int) or isinstance(window_minutes, bool):
        raise ValueError("window_minutes must be an integer.")

    if window_minutes < 1 or window_minutes > 1440:
        raise ValueError("window_minutes must be between 1 and 1440.")

    current_time = now or datetime.now(timezone.utc)
    _require_aware(current_time, "Collection time")
    current_time = current_time.astimezone(timezone.utc)

    execution_result = await db.execute(
        select(RemediationExecutionRecord).where(
            RemediationExecutionRecord.execution_id == execution_id
        )
    )
    execution = execution_result.scalar_one_or_none()

    if execution is None:
        raise PostRemediationCollectionError("Execution record does not exist.")

    if execution.status != "SUCCEEDED":
        raise PostRemediationCollectionError(
            "Post-remediation collection requires a SUCCEEDED execution."
        )

    if execution.completed_at is None:
        raise PostRemediationCollectionError(
            "Post-remediation collection requires an execution completed_at timestamp."
        )

    _require_aware(execution.completed_at, "Execution completed_at")

    approval_result = await db.execute(
        select(RemediationApprovalRequest).where(
            RemediationApprovalRequest.approval_id == execution.approval_id
        )
    )
    approval = approval_result.scalar_one_or_none()

    if approval is None:
        raise PostRemediationCollectionError(
            "Linked approval request does not exist."
        )

    if execution.incident_id != approval.incident_id:
        raise PostRemediationCollectionError(
            "Execution and approval incident linkage is inconsistent."
        )

    if execution.recommendation_id != approval.recommendation_id:
        raise PostRemediationCollectionError(
            "Execution and approval recommendation linkage is inconsistent."
        )

    if execution.validation_id != approval.validation_id:
        raise PostRemediationCollectionError(
            "Execution and approval validation linkage is inconsistent."
        )

    try:
        recommendation, _ = _load_authorization_snapshot(
            approval,
            execution,
            DEFAULT_REMEDIATION_POLICY,
        )
    except Exception as exc:
        raise PostRemediationCollectionError(
            "The execution authorization snapshot is invalid."
        ) from exc

    service_name = recommendation.service_name
    window_start = execution.completed_at.astimezone(timezone.utc)
    window_end = window_start + timedelta(minutes=window_minutes)

    if current_time < window_end:
        raise PostRemediationCollectionError(
            "The post-remediation observation window has not fully elapsed."
        )

    telemetry_result = await db.execute(
        select(TelemetryEvent)
        .where(
            TelemetryEvent.service_name == service_name,
            TelemetryEvent.timestamp > window_start,
            TelemetryEvent.timestamp <= window_end,
            TelemetryEvent.event_type.in_(("trace", "metric")),
        )
        .order_by(
            TelemetryEvent.timestamp.asc(),
            TelemetryEvent.id.asc(),
        )
    )
    events = telemetry_result.scalars().all()

    classified_statuses = {"OK", "ERROR"}
    classified_span_count = 0
    error_span_count = 0
    latency_values: list[float] = []

    metric_samples: dict[str, list[tuple[datetime, float]]] = defaultdict(list)
    findings: list[str] = []

    for event in events:
        timestamp = event.timestamp

        if timestamp is None:
            continue

        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            findings.append(
                "Some telemetry events had timezone-naive timestamps and were excluded."
            )
            continue

        timestamp_utc = timestamp.astimezone(timezone.utc)

        if not (window_start < timestamp_utc <= window_end):
            continue

        if event.event_type == "trace":
            status = classify_health_status(event.status, getattr(event, "attributes", None))

            if status in classified_statuses:
                classified_span_count += 1

                if status == "ERROR":
                    error_span_count += 1

            duration = event.duration_ms

            if (
                duration is not None
                and isinstance(duration, (int, float))
                and math.isfinite(float(duration))
                and duration >= 0
            ):
                latency_values.append(float(duration))

        elif event.event_type == "metric":
            metric_name = event.metric_name
            metric_value = event.metric_value

            if (
                isinstance(metric_name, str)
                and metric_name.strip()
                and isinstance(metric_value, (int, float))
                and math.isfinite(float(metric_value))
            ):
                metric_samples[metric_name].append(
                    (timestamp_utc, float(metric_value))
                )

    metric_measurements: list[HealthMetricMeasurement] = []

    for metric_name in sorted(metric_samples):
        samples = metric_samples[metric_name]
        values = [value for _, value in samples]
        latest_value = max(samples, key=lambda item: item[0])[1]

        metric_measurements.append(
            HealthMetricMeasurement(
                metric_name=metric_name,
                sample_count=len(values),
                average_value=float(mean(values)),
                latest_value=latest_value,
            )
        )

    average_latency = (
        float(mean(latency_values)) if latency_values else None
    )
    p95_latency = _percentile_95(latency_values)

    error_rate = (
        (error_span_count / classified_span_count) * 100.0
        if classified_span_count > 0
        else None
    )

    measurement = HealthWindowMeasurement(
        service_name=service_name,
        window_start=window_start,
        window_end=window_end,
        classified_span_count=classified_span_count,
        error_span_count=error_span_count,
        average_latency_ms=average_latency,
        p95_latency_ms=p95_latency,
        error_rate_pct=error_rate,
        metrics=metric_measurements,
    )

    has_trace_evidence = classified_span_count > 0 or bool(latency_values)
    has_metric_evidence = bool(metric_measurements)

    if classified_span_count > 0:
        evidence_status = "AVAILABLE"

        if not latency_values:
            findings.append(
                "Classified trace spans were available, but latency measurements were unavailable."
            )

    elif has_trace_evidence or has_metric_evidence:
        evidence_status = "PARTIAL"
        findings.append(
            "Some telemetry was available, but classified trace status evidence was insufficient."
        )

    else:
        evidence_status = "INSUFFICIENT"
        findings.append(
            "No usable trace or metric measurements were found in the post-remediation window."
        )

    if not metric_measurements:
        findings.append(
            "No usable numeric metric measurements were found."
        )

    return HealthPostRemediationCollection(
        evidence_status=evidence_status,
        measurement=measurement,
        findings=tuple(findings),
    )
