from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from backend.app.telemetry import health_post_remediation_collector as collector


def make_execution(completed_at=None, status="SUCCEEDED"):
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
        completed_at=completed_at,
        status=status,
    )

    approval = SimpleNamespace(
        approval_id=approval_id,
        incident_id=incident_id,
        recommendation_id=recommendation_id,
        validation_id=validation_id,
        authorization_evidence={"snapshot_version": 1},
    )

    return execution, approval


def make_trace(timestamp, status="OK", duration=100.0):
    return SimpleNamespace(
        event_type="trace",
        timestamp=timestamp,
        service_name="payment-service",
        status=status,
        duration_ms=duration,
        metric_name=None,
        metric_value=None,
    )


def make_metric(timestamp, name="cpu_usage", value=75.0):
    return SimpleNamespace(
        event_type="metric",
        timestamp=timestamp,
        service_name="payment-service",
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
async def test_post_remediation_aggregates_traces_and_metrics(monkeypatch):
    completed_at = datetime.now(timezone.utc)
    execution, approval = make_execution(completed_at)

    events = [
        make_trace(completed_at + timedelta(minutes=2), "OK", 100.0),
        make_trace(completed_at + timedelta(minutes=4), "ERROR", 300.0),
        make_trace(completed_at + timedelta(minutes=6), "OK", 200.0),
        make_metric(completed_at + timedelta(minutes=7), "cpu_usage", 70.0),
        make_metric(completed_at + timedelta(minutes=8), "cpu_usage", 90.0),
    ]

    patch_snapshot(monkeypatch)
    db = make_db(execution, approval, events)

    result = await collector.collect_post_remediation_health_evidence(
        db,
        execution_id=execution.execution_id,
        now=completed_at + timedelta(minutes=15),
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
    assert measurement.metrics[0].sample_count == 2
    assert measurement.metrics[0].average_value == pytest.approx(80.0)
    assert measurement.metrics[0].latest_value == pytest.approx(90.0)

    assert measurement.window_start == completed_at
    assert measurement.window_end == completed_at + timedelta(minutes=15)
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_events_at_or_before_completion_and_after_window_are_excluded(
    monkeypatch,
):
    completed_at = datetime.now(timezone.utc)
    execution, approval = make_execution(completed_at)

    events = [
        make_trace(completed_at - timedelta(seconds=1), "ERROR", 900.0),
        make_trace(completed_at, "ERROR", 800.0),
        make_trace(completed_at + timedelta(seconds=1), "OK", 100.0),
        make_trace(completed_at + timedelta(minutes=15), "OK", 200.0),
        make_trace(completed_at + timedelta(minutes=15, seconds=1), "ERROR", 1000.0),
    ]

    patch_snapshot(monkeypatch)
    db = make_db(execution, approval, events)

    result = await collector.collect_post_remediation_health_evidence(
        db,
        execution_id=execution.execution_id,
        now=completed_at + timedelta(minutes=15),
    )

    assert result.measurement.classified_span_count == 2
    assert result.measurement.error_span_count == 0
    assert result.measurement.average_latency_ms == pytest.approx(150.0)


@pytest.mark.asyncio
async def test_partial_evidence_when_only_numeric_metrics_exist(monkeypatch):
    completed_at = datetime.now(timezone.utc)
    execution, approval = make_execution(completed_at)

    events = [
        make_metric(completed_at + timedelta(minutes=2), "cpu_usage", 65.0),
    ]

    patch_snapshot(monkeypatch)
    db = make_db(execution, approval, events)

    result = await collector.collect_post_remediation_health_evidence(
        db,
        execution_id=execution.execution_id,
        now=completed_at + timedelta(minutes=15),
    )

    assert result.evidence_status == "PARTIAL"
    assert result.measurement.classified_span_count == 0
    assert result.measurement.error_rate_pct is None
    assert len(result.measurement.metrics) == 1


@pytest.mark.asyncio
async def test_insufficient_evidence_when_no_usable_measurements_exist(
    monkeypatch,
):
    completed_at = datetime.now(timezone.utc)
    execution, approval = make_execution(completed_at)

    patch_snapshot(monkeypatch)
    db = make_db(execution, approval, [])

    result = await collector.collect_post_remediation_health_evidence(
        db,
        execution_id=execution.execution_id,
        now=completed_at + timedelta(minutes=15),
    )

    assert result.evidence_status == "INSUFFICIENT"
    assert result.measurement.classified_span_count == 0
    assert result.measurement.average_latency_ms is None
    assert result.measurement.p95_latency_ms is None
    assert result.measurement.metrics == []


@pytest.mark.asyncio
async def test_failed_execution_is_rejected():
    completed_at = datetime.now(timezone.utc)
    execution, approval = make_execution(completed_at, status="FAILED")

    db = make_db(execution, approval, [])

    with pytest.raises(
        collector.PostRemediationCollectionError,
        match="SUCCEEDED",
    ):
        await collector.collect_post_remediation_health_evidence(
            db,
            execution_id=execution.execution_id,
            now=completed_at + timedelta(minutes=15),
        )

    assert db.execute.await_count == 1


@pytest.mark.asyncio
async def test_execution_without_completed_at_is_rejected():
    execution, approval = make_execution(None)
    db = make_db(execution, approval, [])

    with pytest.raises(
        collector.PostRemediationCollectionError,
        match="completed_at",
    ):
        await collector.collect_post_remediation_health_evidence(
            db,
            execution_id=execution.execution_id,
        )

    assert db.execute.await_count == 1


@pytest.mark.asyncio
async def test_collection_before_full_observation_window_is_rejected(
    monkeypatch,
):
    completed_at = datetime.now(timezone.utc)
    execution, approval = make_execution(completed_at)

    patch_snapshot(monkeypatch)
    db = make_db(execution, approval, [])

    with pytest.raises(
        collector.PostRemediationCollectionError,
        match="not fully elapsed",
    ):
        await collector.collect_post_remediation_health_evidence(
            db,
            execution_id=execution.execution_id,
            now=completed_at + timedelta(minutes=14),
        )

    assert db.execute.await_count == 2


@pytest.mark.asyncio
async def test_inconsistent_approval_linkage_is_rejected(monkeypatch):
    completed_at = datetime.now(timezone.utc)
    execution, approval = make_execution(completed_at)
    approval.incident_id = uuid4()

    db = make_db(execution, approval, [])

    with pytest.raises(
        collector.PostRemediationCollectionError,
        match="linkage",
    ):
        await collector.collect_post_remediation_health_evidence(
            db,
            execution_id=execution.execution_id,
            now=completed_at + timedelta(minutes=15),
        )

    assert db.execute.await_count == 2


@pytest.mark.asyncio
async def test_invalid_authorization_snapshot_fails_closed(monkeypatch):
    completed_at = datetime.now(timezone.utc)
    execution, approval = make_execution(completed_at)

    db = make_db(execution, approval, [])

    def reject_snapshot(*args, **kwargs):
        raise ValueError("invalid snapshot")

    monkeypatch.setattr(
        collector,
        "_load_authorization_snapshot",
        reject_snapshot,
    )

    with pytest.raises(
        collector.PostRemediationCollectionError,
        match="snapshot is invalid",
    ):
        await collector.collect_post_remediation_health_evidence(
            db,
            execution_id=execution.execution_id,
            now=completed_at + timedelta(minutes=15),
        )


@pytest.mark.asyncio
async def test_invalid_window_size_is_rejected():
    db = MagicMock()
    db.execute = AsyncMock()

    with pytest.raises(ValueError):
        await collector.collect_post_remediation_health_evidence(
            db,
            execution_id=uuid4(),
            window_minutes=0,
        )

    with pytest.raises(ValueError):
        await collector.collect_post_remediation_health_evidence(
            db,
            execution_id=uuid4(),
            window_minutes=1441,
        )

    db.execute.assert_not_awaited()
