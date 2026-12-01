from datetime import datetime, timedelta, timezone

import pytest

from backend.app.db.database import AsyncSessionLocal
from backend.app.db.remediation_rollback import RemediationRollbackRecord
from backend.app.telemetry.remediation_rollback_authorization import (
    authorize_remediation_rollback,
)
from backend.app.telemetry.remediation_rollback_execution_service import (
    ControlledRollbackError,
    execute_authorized_rollback,
)
from tests.test_remediation_rollback_authorization_integration import (
    cleanup_rollback_test,
    create_pending_rollback,
    make_rollback_principal,
)


async def _ph35_test_rollback_handler(context):
    return {
        "mode": "test",
        "handler_id": "real_service_recovery",
        "operation": "rollback_compensation",
        "outcome": "success",
        "infrastructure_modified": False,
    }


@pytest.mark.asyncio
async def test_authorized_rollback_executes_and_persists_success():
    approval_id, execution_id, _, rollback_id = (
        await create_pending_rollback()
    )

    try:
        authorization_time = datetime.now(timezone.utc)

        async with AsyncSessionLocal() as db:
            await authorize_remediation_rollback(
                db,
                rollback_id=rollback_id,
                principal=make_rollback_principal(),
                now=authorization_time,
            )

        execution_time = authorization_time + timedelta(seconds=1)

        async with AsyncSessionLocal() as db:
            rollback = await execute_authorized_rollback(
                db,
                rollback_id=rollback_id,
                now=execution_time,
                handler_registry={
                    "real_service_recovery": _ph35_test_rollback_handler,
                },
            )

            assert rollback.status == "SUCCEEDED"
            assert rollback.started_at == execution_time
            assert rollback.completed_at is not None
            assert rollback.completed_at >= rollback.started_at
            assert rollback.result["mode"] == "simulation"
            assert rollback.result["operation"] == "rollback_compensation"
            assert rollback.result["infrastructure_modified"] is False
            assert rollback.error_code is None
            assert rollback.error_message is None

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationRollbackRecord,
                rollback_id,
            )

            assert persisted is not None
            assert persisted.status == "SUCCEEDED"
            assert persisted.result["infrastructure_modified"] is False

    finally:
        await cleanup_rollback_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_handler_failure_persists_failed_result():
    approval_id, execution_id, _, rollback_id = (
        await create_pending_rollback()
    )

    async def failing_handler(context):
        raise RuntimeError("Simulated compensation failure")

    try:
        authorization_time = datetime.now(timezone.utc)

        async with AsyncSessionLocal() as db:
            await authorize_remediation_rollback(
                db,
                rollback_id=rollback_id,
                principal=make_rollback_principal(),
                now=authorization_time,
            )

        async with AsyncSessionLocal() as db:
            rollback = await execute_authorized_rollback(
                db,
                rollback_id=rollback_id,
                now=authorization_time + timedelta(seconds=1),
                handler_registry={
                    "real_service_recovery": failing_handler,
                },
            )

            assert rollback.status == "FAILED"
            assert rollback.completed_at is not None
            assert rollback.result is None
            assert rollback.error_code == "ROLLBACK_HANDLER_FAILED"
            assert "No automatic retry" in rollback.error_message

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationRollbackRecord,
                rollback_id,
            )

            assert persisted is not None
            assert persisted.status == "FAILED"
            assert persisted.error_code == "ROLLBACK_HANDLER_FAILED"

    finally:
        await cleanup_rollback_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_pending_rollback_cannot_execute():
    approval_id, execution_id, _, rollback_id = (
        await create_pending_rollback()
    )

    try:
        async with AsyncSessionLocal() as db:
            with pytest.raises(
                ControlledRollbackError,
                match="Only AUTHORIZED",
            ):
                await execute_authorized_rollback(
            db,
            rollback_id=rollback_id,
            handler_registry={"real_service_recovery": _ph35_test_rollback_handler},
        )

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationRollbackRecord,
                rollback_id,
            )

            assert persisted is not None
            assert persisted.status == "PENDING"
            assert persisted.started_at is None

    finally:
        await cleanup_rollback_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_completed_rollback_cannot_execute_twice():
    approval_id, execution_id, _, rollback_id = (
        await create_pending_rollback()
    )

    try:
        authorization_time = datetime.now(timezone.utc)

        async with AsyncSessionLocal() as db:
            await authorize_remediation_rollback(
                db,
                rollback_id=rollback_id,
                principal=make_rollback_principal(),
                now=authorization_time,
            )

        async with AsyncSessionLocal() as db:
            await execute_authorized_rollback(
                db,
                rollback_id=rollback_id,
                now=authorization_time + timedelta(seconds=1),
                handler_registry={
                    "real_service_recovery": _ph35_test_rollback_handler,
                },
            )

        async with AsyncSessionLocal() as db:
            with pytest.raises(
                ControlledRollbackError,
                match="Only AUTHORIZED",
            ):
                await execute_authorized_rollback(
            db,
            rollback_id=rollback_id,
            handler_registry={"real_service_recovery": _ph35_test_rollback_handler},
        )

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationRollbackRecord,
                rollback_id,
            )

            assert persisted is not None
            assert persisted.status == "SUCCEEDED"

    finally:
        await cleanup_rollback_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_health_change_after_authorization_blocks_rollback_execution():
    from backend.app.db.health_verification import HealthVerificationRecord

    approval_id, execution_id, verification_id, rollback_id = (
        await create_pending_rollback()
    )

    try:
        authorization_time = datetime.now(timezone.utc)

        async with AsyncSessionLocal() as db:
            await authorize_remediation_rollback(
                db,
                rollback_id=rollback_id,
                principal=make_rollback_principal(),
                now=authorization_time,
            )

        # Health recovers after authorization but before execution.
        async with AsyncSessionLocal() as db:
            verification = await db.get(
                HealthVerificationRecord,
                verification_id,
            )
            assert verification is not None

            verification.status = "HEALTHY"
            await db.commit()

        async with AsyncSessionLocal() as db:
            with pytest.raises(
                ControlledRollbackError,
                match="Current health verification does not permit rollback",
            ):
                await execute_authorized_rollback(
                    db,
                    rollback_id=rollback_id,
                    now=authorization_time + timedelta(seconds=1),
                )

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationRollbackRecord,
                rollback_id,
            )

            assert persisted is not None
            assert persisted.status == "AUTHORIZED"
            assert persisted.started_at is None
            assert persisted.completed_at is None
            assert persisted.result is None

    finally:
        await cleanup_rollback_test(approval_id, execution_id)
