from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete

from backend.app.db.database import AsyncSessionLocal
from backend.app.db.health_verification import HealthVerificationRecord
from backend.app.db.remediation_execution import RemediationExecutionRecord
from backend.app.db.remediation_rollback import RemediationRollbackRecord
from backend.app.telemetry.remediation_approval_auth import ApprovalPrincipal
from backend.app.telemetry.remediation_rollback_authorization import (
    ROLLBACK_PERMISSION,
    RollbackAuthorizationError,
    RollbackAuthorizationNotFoundError,
    authorize_remediation_rollback,
)
from tests.test_remediation_execution_service import cleanup_execution
from tests.test_remediation_rollback_eligibility import (
    create_completed_execution_with_verification,
)


def make_rollback_principal():
    return ApprovalPrincipal(
        subject="rollback-reviewer-001",
        permissions=frozenset({ROLLBACK_PERMISSION}),
    )


async def create_pending_rollback():
    approval_id, execution_id, verification_id = (
        await create_completed_execution_with_verification("DEGRADED")
    )

    try:
        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            assert execution is not None

            rollback = RemediationRollbackRecord(
                execution_id=execution_id,
                verification_id=verification_id,
                incident_id=execution.incident_id,
                strategy_id="SERVICE_AVAILABILITY_RECOVERY",
                handler_id="simulated_service_recovery",
                status="PENDING",
                idempotency_key=f"rollback-auth-{uuid4()}",
                requested_at=datetime.now(timezone.utc),
                requested_by="rollback-requester-001",
            )

            db.add(rollback)
            await db.commit()
            await db.refresh(rollback)

            rollback_id = rollback.rollback_id

        return approval_id, execution_id, verification_id, rollback_id

    except Exception:
        await cleanup_rollback_test(approval_id, execution_id)
        raise


async def cleanup_rollback_test(approval_id, execution_id):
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
async def test_pending_rollback_is_authorized_and_audit_is_persisted():
    (
        approval_id,
        execution_id,
        verification_id,
        rollback_id,
    ) = await create_pending_rollback()

    try:
        authorization_time = datetime.now(timezone.utc)

        async with AsyncSessionLocal() as db:
            rollback = await authorize_remediation_rollback(
                db,
                rollback_id=rollback_id,
                principal=make_rollback_principal(),
                now=authorization_time,
            )

            assert rollback.status == "AUTHORIZED"
            assert rollback.authorized_by == "rollback-reviewer-001"
            assert rollback.authorized_at == authorization_time
            assert rollback.execution_id == execution_id
            assert rollback.verification_id == verification_id
            assert rollback.started_at is None
            assert rollback.completed_at is None
            assert rollback.result is None

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationRollbackRecord,
                rollback_id,
            )

            assert persisted is not None
            assert persisted.status == "AUTHORIZED"
            assert persisted.authorized_by == "rollback-reviewer-001"
            assert persisted.authorized_at == authorization_time

    finally:
        await cleanup_rollback_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_repeated_authorization_is_rejected():
    approval_id, execution_id, _, rollback_id = (
        await create_pending_rollback()
    )

    try:
        async with AsyncSessionLocal() as db:
            await authorize_remediation_rollback(
                db,
                rollback_id=rollback_id,
                principal=make_rollback_principal(),
            )

        async with AsyncSessionLocal() as db:
            with pytest.raises(
                RollbackAuthorizationError,
                match="Only PENDING",
            ):
                await authorize_remediation_rollback(
                    db,
                    rollback_id=rollback_id,
                    principal=make_rollback_principal(),
                )

    finally:
        await cleanup_rollback_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_missing_rollback_record_is_rejected():
    async with AsyncSessionLocal() as db:
        with pytest.raises(RollbackAuthorizationNotFoundError):
            await authorize_remediation_rollback(
                db,
                rollback_id=uuid4(),
                principal=make_rollback_principal(),
            )


@pytest.mark.asyncio
async def test_rollback_without_permission_is_rejected_without_mutation():
    approval_id, execution_id, _, rollback_id = (
        await create_pending_rollback()
    )

    try:
        principal = ApprovalPrincipal(
            subject="execution-only-user",
            permissions=frozenset({"remediation:execute"}),
        )

        async with AsyncSessionLocal() as db:
            with pytest.raises(RollbackAuthorizationError):
                await authorize_remediation_rollback(
                    db,
                    rollback_id=rollback_id,
                    principal=principal,
                )

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationRollbackRecord,
                rollback_id,
            )

            assert persisted is not None
            assert persisted.status == "PENDING"
            assert persisted.authorized_by is None
            assert persisted.authorized_at is None

    finally:
        await cleanup_rollback_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_non_pending_rollback_cannot_be_authorized():
    approval_id, execution_id, _, rollback_id = (
        await create_pending_rollback()
    )

    try:
        async with AsyncSessionLocal() as db:
            rollback = await db.get(
                RemediationRollbackRecord,
                rollback_id,
            )
            assert rollback is not None

            rollback.status = "CANCELLED"
            await db.commit()

        async with AsyncSessionLocal() as db:
            with pytest.raises(
                RollbackAuthorizationError,
                match="Only PENDING",
            ):
                await authorize_remediation_rollback(
                    db,
                    rollback_id=rollback_id,
                    principal=make_rollback_principal(),
                )

    finally:
        await cleanup_rollback_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_changed_health_status_blocks_rollback_authorization():
    approval_id, execution_id, verification_id, rollback_id = (
        await create_pending_rollback()
    )

    try:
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
                RollbackAuthorizationError,
                match="no longer permits rollback",
            ):
                await authorize_remediation_rollback(
                    db,
                    rollback_id=rollback_id,
                    principal=make_rollback_principal(),
                )

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationRollbackRecord,
                rollback_id,
            )

            assert persisted is not None
            assert persisted.status == "PENDING"
            assert persisted.authorized_by is None
            assert persisted.authorized_at is None

    finally:
        await cleanup_rollback_test(approval_id, execution_id)

import asyncio


@pytest.mark.asyncio
async def test_concurrent_authorization_allows_only_one_success():
    approval_id, execution_id, _, rollback_id = (
        await create_pending_rollback()
    )

    try:
        async def authorize_once():
            async with AsyncSessionLocal() as db:
                return await authorize_remediation_rollback(
                    db,
                    rollback_id=rollback_id,
                    principal=make_rollback_principal(),
                )

        results = await asyncio.gather(
            authorize_once(),
            authorize_once(),
            return_exceptions=True,
        )

        successes = [
            result for result in results
            if isinstance(result, RemediationRollbackRecord)
        ]
        failures = [
            result for result in results
            if isinstance(result, Exception)
        ]

        assert len(successes) == 1
        assert len(failures) == 1
        assert isinstance(failures[0], RollbackAuthorizationError)

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationRollbackRecord,
                rollback_id,
            )

            assert persisted is not None
            assert persisted.status == "AUTHORIZED"
            assert persisted.authorized_by == "rollback-reviewer-001"
            assert persisted.authorized_at is not None

    finally:
        await cleanup_rollback_test(approval_id, execution_id)

@pytest.mark.asyncio
async def test_authorization_before_request_time_is_rejected_without_mutation():
    approval_id, execution_id, _, rollback_id = (
        await create_pending_rollback()
    )

    try:
        authorization_time = datetime(2000, 1, 1, 12, 0, tzinfo=timezone.utc)

        async with AsyncSessionLocal() as db:
            with pytest.raises(
                RollbackAuthorizationError,
                match="cannot precede its request time",
            ):
                await authorize_remediation_rollback(
                    db,
                    rollback_id=rollback_id,
                    principal=make_rollback_principal(),
                    now=authorization_time,
                )

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationRollbackRecord,
                rollback_id,
            )

            assert persisted is not None
            assert persisted.status == "PENDING"
            assert persisted.authorized_by is None
            assert persisted.authorized_at is None

    finally:
        await cleanup_rollback_test(approval_id, execution_id)
