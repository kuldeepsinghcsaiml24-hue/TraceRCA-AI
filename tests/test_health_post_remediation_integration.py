from datetime import timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete

from backend.app.db.database import AsyncSessionLocal
from backend.app.db.models import TelemetryEvent
from backend.app.db.remediation_execution import RemediationExecutionRecord
from backend.app.telemetry.health_post_remediation_collector import (
    collect_post_remediation_health_evidence,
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
async def test_post_remediation_collection_reads_real_postgres_telemetry():
    approval_id, execution_id = await create_authorized_execution()

    test_id = uuid4().hex
    trace_prefix = f"p354-{test_id}"
    metric_prefix = f"p354_cpu_{test_id}"

    try:
        # Execute only the existing simulated remediation handler.
        async with AsyncSessionLocal() as db:
            execution = await execute_authorized_remediation(
                db,
                execution_id=execution_id,
                handler_registry={"real_service_recovery": health_test_execution_handler},
            )

            assert execution.status == "SUCCEEDED"
            assert execution.completed_at is not None

        # Retrieve the persisted completion timestamp.
        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )

            assert execution is not None
            completed_at = execution.completed_at

            assert completed_at.tzinfo is not None

        window_end = completed_at + timedelta(minutes=1)

        # Insert telemetry around the post-remediation observation window.
        async with AsyncSessionLocal() as db:
            db.add_all([
                # Trace events strictly after completion.
                TelemetryEvent(
                    event_type="trace",
                    timestamp=completed_at + timedelta(seconds=10),
                    service_name="payment-service",
                    trace_id=f"{trace_prefix}-ok",
                    status="OK",
                    duration_ms=100.0,
                ),
                TelemetryEvent(
                    event_type="trace",
                    timestamp=completed_at + timedelta(seconds=20),
                    service_name="payment-service",
                    trace_id=f"{trace_prefix}-error",
                    status="ERROR",
                    duration_ms=300.0,
                ),

                # Metric after completion.
                TelemetryEvent(
                    event_type="metric",
                    timestamp=completed_at + timedelta(seconds=30),
                    service_name="payment-service",
                    metric_name=f"{metric_prefix}_included",
                    metric_value=75.0,
                ),

                # Metric exactly at completion: must be excluded.
                TelemetryEvent(
                    event_type="metric",
                    timestamp=completed_at,
                    service_name="payment-service",
                    metric_name=f"{metric_prefix}_at_completion",
                    metric_value=999.0,
                ),

                # Metric exactly at the window end: must be included.
                TelemetryEvent(
                    event_type="metric",
                    timestamp=window_end,
                    service_name="payment-service",
                    metric_name=f"{metric_prefix}_at_end",
                    metric_value=85.0,
                ),

                # Metric after the window: must be excluded.
                TelemetryEvent(
                    event_type="metric",
                    timestamp=window_end + timedelta(seconds=1),
                    service_name="payment-service",
                    metric_name=f"{metric_prefix}_after_window",
                    metric_value=999.0,
                ),
            ])

            await db.commit()

        # Collect post-remediation evidence using the completed window.
        async with AsyncSessionLocal() as db:
            result = await collect_post_remediation_health_evidence(
                db,
                execution_id=execution_id,
                window_minutes=1,
                now=window_end.astimezone(timezone.utc),
            )

            measurement = result.measurement

            assert result.evidence_status == "AVAILABLE"
            assert measurement.service_name == "payment-service"

            assert measurement.window_start == completed_at
            assert measurement.window_end == window_end

            assert measurement.classified_span_count == 2
            assert measurement.error_span_count == 1
            assert measurement.error_rate_pct == pytest.approx(50.0)

            assert measurement.average_latency_ms == pytest.approx(200.0)
            assert measurement.p95_latency_ms == pytest.approx(300.0)

            metric_names = {
                metric.metric_name
                for metric in measurement.metrics
            }

            assert f"{metric_prefix}_included" in metric_names
            assert f"{metric_prefix}_at_end" in metric_names
            assert f"{metric_prefix}_at_completion" not in metric_names
            assert f"{metric_prefix}_after_window" not in metric_names

    finally:
        # Delete only telemetry inserted by this test.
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
