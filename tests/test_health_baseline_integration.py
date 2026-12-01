from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete

from backend.app.db.database import AsyncSessionLocal
from backend.app.db.models import TelemetryEvent
from backend.app.db.remediation_execution import RemediationExecutionRecord
from backend.app.telemetry.health_baseline_collector import (
    collect_baseline_health_evidence,
)
from backend.app.telemetry.remediation_execution_service import (
    execute_authorized_remediation,
)
from tests.test_remediation_execution_service import (
    create_authorized_execution,
    cleanup_execution,
)
from tests.test_remediation_execution_service import health_test_execution_handler


@pytest.mark.asyncio
async def test_baseline_collection_reads_real_postgres_telemetry():
    approval_id, execution_id = await create_authorized_execution()
    test_id = uuid4().hex
    trace_prefix = f"p353-{test_id}"
    metric_prefix = f"p353_cpu_{test_id}"

    try:
        # Execute only the existing simulated handler.
        async with AsyncSessionLocal() as db:
            execution = await execute_authorized_remediation(
                db,
                execution_id=execution_id,
                handler_registry={"real_service_recovery": health_test_execution_handler},
            )
            assert execution.status == "SUCCEEDED"
            assert execution.started_at is not None

        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            assert execution is not None
            started_at = execution.started_at
            assert started_at is not None

            # Two trace spans strictly before remediation started.
            db.add_all([
                TelemetryEvent(
                    event_type="trace",
                    timestamp=started_at - timedelta(seconds=30),
                    service_name="payment-service",
                    trace_id=f"{trace_prefix}-ok",
                    span_id=f"{test_id[:16]}01",
                    operation_name="baseline-success",
                    duration_ms=100.0,
                    status="OK",
                ),
                TelemetryEvent(
                    event_type="trace",
                    timestamp=started_at - timedelta(seconds=20),
                    service_name="payment-service",
                    trace_id=f"{trace_prefix}-error",
                    span_id=f"{test_id[:16]}02",
                    operation_name="baseline-error",
                    duration_ms=200.0,
                    status="ERROR",
                ),
                TelemetryEvent(
                    event_type="metric",
                    timestamp=started_at - timedelta(seconds=10),
                    service_name="payment-service",
                    metric_name=f"{metric_prefix}_before",
                    metric_value=42.5,
                ),
                # These metric samples must be excluded.
                TelemetryEvent(
                    event_type="metric",
                    timestamp=started_at,
                    service_name="payment-service",
                    metric_name=f"{metric_prefix}_at_start",
                    metric_value=99.0,
                ),
                TelemetryEvent(
                    event_type="metric",
                    timestamp=started_at + timedelta(seconds=10),
                    service_name="payment-service",
                    metric_name=f"{metric_prefix}_after",
                    metric_value=100.0,
                ),
            ])
            await db.commit()

        # Collect a one-minute baseline ending at started_at.
        async with AsyncSessionLocal() as db:
            result = await collect_baseline_health_evidence(
                db,
                execution_id=execution_id,
                window_minutes=1,
            )

            measurement = result.measurement

            assert measurement.service_name == "payment-service"
            assert measurement.window_end == started_at
            assert measurement.classified_span_count >= 2
            assert measurement.error_span_count >= 1

            metrics_by_name = {
                item.metric_name: item
                for item in measurement.metrics
            }

            included_metric = metrics_by_name[
                f"{metric_prefix}_before"
            ]
            assert included_metric.sample_count == 1
            assert included_metric.average_value == pytest.approx(42.5)

            assert f"{metric_prefix}_at_start" not in metrics_by_name
            assert f"{metric_prefix}_after" not in metrics_by_name

            assert result.evidence_status == "AVAILABLE"

    finally:
        # Remove only telemetry created by this test.
        async with AsyncSessionLocal() as db:
            await db.execute(
                delete(TelemetryEvent).where(
                    TelemetryEvent.trace_id.like(f"{trace_prefix}%")
                )
            )
            await db.execute(
                delete(TelemetryEvent).where(
                    TelemetryEvent.metric_name.like(f"{metric_prefix}%")
                )
            )
            await db.commit()

        await cleanup_execution(approval_id, execution_id)
