from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, AsyncMock
from uuid import uuid4

import pytest

from backend.app.telemetry import health_baseline_collector as collector


def make_execution(started_at=None):
    approval_id = uuid4()
    incident_id = uuid4()
    recommendation_id = uuid4()
    validation_id = uuid4()

    execution = SimpleNamespace(
        execution_id=uuid4(),
        approval_id=approval_id,
        incident_id=incident_id,
        recommendation_id=recommendation_id,
        validation_id=validation_id,
        started_at=started_at,
        status="SUCCEEDED",
    )

    approval = SimpleNamespace(
        approval_id=approval_id,
        incident_id=incident_id,
        recommendation_id=recommendation_id,
        validation_id=validation_id,
        authorization_evidence={"snapshot_version": 1},
    )

    return execution, approval


def make_trace(timestamp, status="OK", duration=100.0, service="payment-service"):
    return SimpleNamespace(
        event_type="trace",
        timestamp=timestamp,
        service_name=service,
        status=status,
        duration_ms=duration,
        metric_name=None,
        metric_value=None,
    )


def make_metric(timestamp, name="cpu_usage", value=75.0, service="payment-service"):
    return SimpleNamespace(
        event_type="metric",
        timestamp=timestamp,
        service_name=service,
        status=None,
        duration_ms=None,
        metric_name=name,
        metric_value=value,
    )


def make_db(execution, approval, events):
    execution_result = MagicMock()
    execution_result.scalar_one_or_none.return_value = execution

    approval_result = MagicMock()
    approval_result.scalar_one_or_none.return_value = approval

    telemetry_result = MagicMock()
    telemetry_result.scalars.return_value.all.return_value = events

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            execution_result,
            approval_result,
            telemetry_result,
        ]
    )
    db.commit = AsyncMock()
    db.flush = AsyncMock()

    return db


def patch_snapshot(monkeypatch):
    monkeypatch.setattr(
        collector,
        "_load_authorization_snapshot",
        lambda approval, execution, config: (
            SimpleNamespace(service_name="payment-service"),
            None,
        ),
    )


@pytest.mark.asyncio
async def test_baseline_aggregates_trace_latency_errors_and_metrics(monkeypatch):
    started_at = datetime.now(timezone.utc)
    execution, approval = make_execution(started_at)

    events = [
        make_trace(started_at - timedelta(minutes=5), "OK", 100.0),
        make_trace(started_at - timedelta(minutes=4), "ERROR", 300.0),
        make_trace(started_at - timedelta(minutes=3), "OK", 200.0),
        make_metric(started_at - timedelta(minutes=2), "cpu_usage", 70.0),
        make_metric(started_at - timedelta(minutes=1), "cpu_usage", 90.0),
    ]

    patch_snapshot(monkeypatch)
    db = make_db(execution, approval, events)

    result = await collector.collect_baseline_health_evidence(
        db,
        execution_id=execution.execution_id,
    )

    measurement = result.measurement

    assert result.evidence_status == "AVAILABLE"
    assert measurement.service_name == "payment-service"
    assert measurement.classified_span_count == 3
    assert measurement.error_span_count == 1
    assert measurement.error_rate_pct == pytest.approx(100 / 3)
    assert measurement.average_latency_ms == pytest.approx(200.0)
    assert measurement.p95_latency_ms == pytest.approx(300.0)

    assert len(measurement.metrics) == 1
    assert measurement.metrics[0].metric_name == "cpu_usage"
    assert measurement.metrics[0].sample_count == 2
    assert measurement.metrics[0].average_value == pytest.approx(80.0)
    assert measurement.metrics[0].latest_value == pytest.approx(90.0)

    assert measurement.window_end == started_at
    assert measurement.window_start == started_at - timedelta(minutes=15)
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_events_at_or_after_execution_start_are_excluded(monkeypatch):
    started_at = datetime.now(timezone.utc)
    execution, approval = make_execution(started_at)

    events = [
        make_trace(started_at - timedelta(seconds=1), "OK", 100.0),
        make_trace(started_at, "ERROR", 900.0),
        make_trace(started_at + timedelta(seconds=1), "ERROR", 1000.0),
    ]

    patch_snapshot(monkeypatch)
    db = make_db(execution, approval, events)

    result = await collector.collect_baseline_health_evidence(
        db,
        execution_id=execution.execution_id,
    )

    assert result.measurement.classified_span_count == 1
    assert result.measurement.error_span_count == 0
    assert result.measurement.average_latency_ms == pytest.approx(100.0)


@pytest.mark.asyncio
async def test_partial_evidence_when_only_numeric_metrics_exist(monkeypatch):
    started_at = datetime.now(timezone.utc)
    execution, approval = make_execution(started_at)

    events = [
        make_metric(started_at - timedelta(minutes=2), "cpu_usage", 65.0),
    ]

    patch_snapshot(monkeypatch)
    db = make_db(execution, approval, events)

    result = await collector.collect_baseline_health_evidence(
        db,
        execution_id=execution.execution_id,
    )

    assert result.evidence_status == "PARTIAL"
    assert result.measurement.classified_span_count == 0
    assert result.measurement.error_rate_pct is None
    assert len(result.measurement.metrics) == 1


@pytest.mark.asyncio
async def test_insufficient_evidence_when_no_usable_measurements_exist(monkeypatch):
    started_at = datetime.now(timezone.utc)
    execution, approval = make_execution(started_at)

    patch_snapshot(monkeypatch)
    db = make_db(execution, approval, [])

    result = await collector.collect_baseline_health_evidence(
        db,
        execution_id=execution.execution_id,
    )

    assert result.evidence_status == "INSUFFICIENT"
    assert result.measurement.classified_span_count == 0
    assert result.measurement.average_latency_ms is None
    assert result.measurement.p95_latency_ms is None
    assert result.measurement.metrics == []


@pytest.mark.asyncio
async def test_other_service_events_are_not_included(monkeypatch):
    started_at = datetime.now(timezone.utc)
    execution, approval = make_execution(started_at)

    events = [
        make_trace(
            started_at - timedelta(minutes=2),
            "OK",
            100.0,
            service="payment-service",
        ),
        make_trace(
            started_at - timedelta(minutes=1),
            "ERROR",
            900.0,
            service="order-service",
        ),
    ]

    patch_snapshot(monkeypatch)
    db = make_db(
        execution,
        approval,
        [event for event in events if event.service_name == "payment-service"],
    )

    result = await collector.collect_baseline_health_evidence(
        db,
        execution_id=execution.execution_id,
    )

    assert result.measurement.service_name == "payment-service"
    assert result.measurement.classified_span_count == 1
    assert result.measurement.error_span_count == 0


@pytest.mark.asyncio
async def test_missing_execution_is_rejected():
    execution_result = MagicMock()
    execution_result.scalar_one_or_none.return_value = None

    db = MagicMock()
    db.execute = AsyncMock(return_value=execution_result)

    with pytest.raises(collector.BaselineCollectionError, match="does not exist"):
        await collector.collect_baseline_health_evidence(
            db,
            execution_id=uuid4(),
        )


@pytest.mark.asyncio
async def test_execution_without_started_at_is_rejected():
    execution, approval = make_execution(None)

    execution_result = MagicMock()
    execution_result.scalar_one_or_none.return_value = execution

    db = MagicMock()
    db.execute = AsyncMock(return_value=execution_result)

    with pytest.raises(collector.BaselineCollectionError, match="started_at"):
        await collector.collect_baseline_health_evidence(
            db,
            execution_id=execution.execution_id,
        )


@pytest.mark.asyncio
async def test_inconsistent_approval_linkage_is_rejected(monkeypatch):
    started_at = datetime.now(timezone.utc)
    execution, approval = make_execution(started_at)
    approval.incident_id = uuid4()

    execution_result = MagicMock()
    execution_result.scalar_one_or_none.return_value = execution

    approval_result = MagicMock()
    approval_result.scalar_one_or_none.return_value = approval

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[execution_result, approval_result]
    )

    with pytest.raises(collector.BaselineCollectionError, match="linkage"):
        await collector.collect_baseline_health_evidence(
            db,
            execution_id=execution.execution_id,
        )


@pytest.mark.asyncio
async def test_invalid_authorization_snapshot_fails_closed(monkeypatch):
    started_at = datetime.now(timezone.utc)
    execution, approval = make_execution(started_at)

    execution_result = MagicMock()
    execution_result.scalar_one_or_none.return_value = execution

    approval_result = MagicMock()
    approval_result.scalar_one_or_none.return_value = approval

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[execution_result, approval_result]
    )

    def reject_snapshot(*args, **kwargs):
        raise ValueError("invalid snapshot")

    monkeypatch.setattr(
        collector,
        "_load_authorization_snapshot",
        reject_snapshot,
    )

    with pytest.raises(
        collector.BaselineCollectionError,
        match="snapshot is invalid",
    ):
        await collector.collect_baseline_health_evidence(
            db,
            execution_id=execution.execution_id,
        )


@pytest.mark.asyncio
async def test_invalid_window_size_is_rejected():
    db = MagicMock()
    db.execute = AsyncMock()

    with pytest.raises(ValueError):
        await collector.collect_baseline_health_evidence(
            db,
            execution_id=uuid4(),
            window_minutes=0,
        )

    db.execute.assert_not_awaited()
