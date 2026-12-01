from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete

from backend.app.db.database import AsyncSessionLocal
from backend.app.db.health_verification import HealthVerificationRecord
from backend.app.db.remediation_rollback import RemediationRollbackRecord
from backend.app.telemetry.remediation_approval_auth import ApprovalPrincipal
from backend.app.telemetry.remediation_rollback_authorization import (
    ROLLBACK_PERMISSION,
    RollbackAuthorizationError,
)
from backend.app.telemetry.remediation_rollback_persistence import (
    create_remediation_rollback_request,
    DuplicateRollbackError,
    RollbackExecutionNotFoundError,
    RollbackRequestNotEligibleError,
)
from tests.test_remediation_execution_service import cleanup_execution
from tests.test_remediation_rollback_eligibility import (
    create_completed_execution_with_verification,
)


def make_principal():
    return ApprovalPrincipal(
        subject="rollback-requester-001",
        permissions=frozenset({ROLLBACK_PERMISSION}),
    )


async def cleanup_persistence_test(approval_id, execution_id):
    async with AsyncSessionLocal() as db:
        await db.execute(
            delete(RemediationRollbackRecord).where(
                RemediationRollbackRecord.execution_id == execution_id
            )
        )
        await db.execute(
            delete(HealthVerificationRecord).where(
                HealthVerificationRecord.execution_id == execution_id
            )
        )
        await db.commit()

    await cleanup_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_eligible_execution_creates_pending_rollback_request():
    approval_id, execution_id, verification_id = (
        await create_completed_execution_with_verification("DEGRADED")
    )

    try:
        request_time = datetime.now(timezone.utc)
        idempotency_key = f"rollback-{uuid4()}"

        async with AsyncSessionLocal() as db:
            rollback = await create_remediation_rollback_request(
                db,
                execution_id=execution_id,
                principal=make_principal(),
                idempotency_key=idempotency_key,
                now=request_time,
            )

            assert rollback.execution_id == execution_id
            assert rollback.verification_id == verification_id
            assert rollback.status == "PENDING"
            assert rollback.idempotency_key == idempotency_key
            assert rollback.requested_by == "rollback-requester-001"
            assert rollback.requested_at == request_time
            assert rollback.authorized_by is None
            assert rollback.authorized_at is None
            assert rollback.started_at is None
            assert rollback.completed_at is None

    finally:
        await cleanup_persistence_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_duplicate_execution_cannot_create_second_rollback():
    approval_id, execution_id, _ = (
        await create_completed_execution_with_verification("DEGRADED")
    )

    try:
        async with AsyncSessionLocal() as db:
            await create_remediation_rollback_request(
                db,
                execution_id=execution_id,
                principal=make_principal(),
                idempotency_key=f"rollback-{uuid4()}",
            )

            with pytest.raises(DuplicateRollbackError):
                await create_remediation_rollback_request(
                    db,
                    execution_id=execution_id,
                    principal=make_principal(),
                    idempotency_key=f"rollback-{uuid4()}",
                )

    finally:
        await cleanup_persistence_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_healthy_execution_cannot_receive_rollback_request():
    approval_id, execution_id, _ = (
        await create_completed_execution_with_verification("HEALTHY")
    )

    try:
        async with AsyncSessionLocal() as db:
            with pytest.raises(RollbackRequestNotEligibleError):
                await create_remediation_rollback_request(
                    db,
                    execution_id=execution_id,
                    principal=make_principal(),
                    idempotency_key=f"rollback-{uuid4()}",
                )

    finally:
        await cleanup_persistence_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_missing_execution_is_rejected():
    async with AsyncSessionLocal() as db:
        with pytest.raises(RollbackExecutionNotFoundError):
            await create_remediation_rollback_request(
                db,
                execution_id=uuid4(),
                principal=make_principal(),
                idempotency_key=f"rollback-{uuid4()}",
            )


@pytest.mark.asyncio
async def test_principal_without_rollback_permission_is_rejected():
    approval_id, execution_id, _ = (
        await create_completed_execution_with_verification("DEGRADED")
    )

    try:
        unauthorized = ApprovalPrincipal(
            subject="unprivileged-user",
            permissions=frozenset(),
        )

        async with AsyncSessionLocal() as db:
            with pytest.raises(RollbackAuthorizationError):
                await create_remediation_rollback_request(
                    db,
                    execution_id=execution_id,
                    principal=unauthorized,
                    idempotency_key=f"rollback-{uuid4()}",
                )

    finally:
        await cleanup_persistence_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_invalid_idempotency_key_is_rejected():
    approval_id, execution_id, _ = (
        await create_completed_execution_with_verification("DEGRADED")
    )

    try:
        async with AsyncSessionLocal() as db:
            with pytest.raises(ValueError):
                await create_remediation_rollback_request(
                    db,
                    execution_id=execution_id,
                    principal=make_principal(),
                    idempotency_key="short",
                )

    finally:
        await cleanup_persistence_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_naive_request_timestamp_is_rejected():
    approval_id, execution_id, _ = (
        await create_completed_execution_with_verification("DEGRADED")
    )

    try:
        async with AsyncSessionLocal() as db:
            with pytest.raises(ValueError):
                await create_remediation_rollback_request(
                    db,
                    execution_id=execution_id,
                    principal=make_principal(),
                    idempotency_key=f"rollback-{uuid4()}",
                    now=datetime(2026, 1, 1, 12, 0, 0),
                )

    finally:
        await cleanup_persistence_test(approval_id, execution_id)
