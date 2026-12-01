from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete

from backend.app.db.database import AsyncSessionLocal
from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.db.remediation_execution import RemediationExecutionRecord
from backend.app.telemetry.remediation_approval_persistence import (
    create_approval_request,
    decide_approval_request,
)
from backend.app.telemetry.remediation_approval_auth import (
    APPROVAL_PERMISSION,
    ApprovalPrincipal,
)
from backend.app.telemetry.remediation_execution_persistence import (
    create_execution_record,
    get_execution_record,
    ExecutionApprovalNotEligibleError,
    DuplicateExecutionError,
    ExecutionRecordNotFoundError,
)


@pytest.fixture
def principal():
    return ApprovalPrincipal(
        subject="execution-test-approver",
        permissions=frozenset({APPROVAL_PERMISSION}),
    )


async def create_test_approval():
    async with AsyncSessionLocal() as db:
        approval = await create_approval_request(
            db,
            incident_id=uuid4(),
            recommendation_id=uuid4(),
            validation_id=uuid4(),
            policy_version="test-policy-v1",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        )
        return approval.approval_id


async def approve_test_request(approval_id, principal):
    async with AsyncSessionLocal() as db:
        return await decide_approval_request(
            db,
            approval_id=approval_id,
            action="APPROVE",
            principal=principal,
            reason="Execution persistence integration test",
        )


async def cleanup_approval(approval_id):
    async with AsyncSessionLocal() as db:
        await db.execute(
            delete(RemediationExecutionRecord).where(
                RemediationExecutionRecord.approval_id == approval_id
            )
        )
        await db.execute(
            delete(RemediationApprovalRequest).where(
                RemediationApprovalRequest.approval_id == approval_id
            )
        )
        await db.commit()


async def create_execution(approval_id, key=None):
    async with AsyncSessionLocal() as db:
        return await create_execution_record(
            db,
            approval_id=approval_id,
            handler_id="simulated_service_recovery",
            idempotency_key=key or f"execution-{uuid4()}",
            requested_by="integration-test-operator",
        )


@pytest.mark.asyncio
async def test_execution_record_created_for_approved_request(principal):
    approval_id = await create_test_approval()

    try:
        await approve_test_request(approval_id, principal)
        execution = await create_execution(approval_id)

        assert execution.approval_id == approval_id
        assert execution.status == "PENDING"
        assert execution.handler_id == "simulated_service_recovery"
        assert execution.requested_by == "integration-test-operator"
        assert execution.started_at is None
        assert execution.completed_at is None
    finally:
        await cleanup_approval(approval_id)


@pytest.mark.asyncio
async def test_pending_approval_cannot_create_execution():
    approval_id = await create_test_approval()

    try:
        with pytest.raises(ExecutionApprovalNotEligibleError):
            await create_execution(approval_id)
    finally:
        await cleanup_approval(approval_id)


@pytest.mark.asyncio
async def test_rejected_approval_cannot_create_execution(principal):
    approval_id = await create_test_approval()

    try:
        async with AsyncSessionLocal() as db:
            await decide_approval_request(
                db,
                approval_id=approval_id,
                action="REJECT",
                principal=principal,
                reason="Test rejection",
            )

        with pytest.raises(ExecutionApprovalNotEligibleError):
            await create_execution(approval_id)
    finally:
        await cleanup_approval(approval_id)


@pytest.mark.asyncio
async def test_expired_approval_cannot_create_execution(principal):
    approval_id = await create_test_approval()

    try:
        await approve_test_request(approval_id, principal)

        async with AsyncSessionLocal() as db:
            approval = await db.get(
                RemediationApprovalRequest,
                approval_id,
            )
            approval.expires_at = datetime.now(timezone.utc) - timedelta(
                minutes=1
            )
            await db.commit()

        with pytest.raises(ExecutionApprovalNotEligibleError):
            await create_execution(approval_id)
    finally:
        await cleanup_approval(approval_id)


@pytest.mark.asyncio
async def test_missing_approval_cannot_create_execution():
    async with AsyncSessionLocal() as db:
        with pytest.raises(ExecutionApprovalNotEligibleError):
            await create_execution_record(
                db,
                approval_id=uuid4(),
                handler_id="simulated_service_recovery",
                idempotency_key=f"missing-{uuid4()}",
                requested_by="integration-test-operator",
            )


@pytest.mark.asyncio
async def test_duplicate_execution_for_approval_is_rejected(principal):
    approval_id = await create_test_approval()

    try:
        await approve_test_request(approval_id, principal)
        await create_execution(approval_id)

        with pytest.raises(DuplicateExecutionError):
            await create_execution(approval_id)
    finally:
        await cleanup_approval(approval_id)


@pytest.mark.asyncio
async def test_idempotency_key_cannot_be_reused(principal):
    first_approval = await create_test_approval()
    second_approval = await create_test_approval()
    shared_key = f"shared-{uuid4()}"

    try:
        await approve_test_request(first_approval, principal)
        await approve_test_request(second_approval, principal)

        await create_execution(first_approval, shared_key)

        with pytest.raises(DuplicateExecutionError):
            await create_execution(second_approval, shared_key)
    finally:
        await cleanup_approval(first_approval)
        await cleanup_approval(second_approval)


@pytest.mark.asyncio
async def test_execution_retrieval_returns_persisted_record(principal):
    approval_id = await create_test_approval()

    try:
        await approve_test_request(approval_id, principal)
        execution = await create_execution(approval_id)

        async with AsyncSessionLocal() as db:
            retrieved = await get_execution_record(
                db,
                execution_id=execution.execution_id,
            )

            assert retrieved is not None
            assert retrieved.execution_id == execution.execution_id
            assert retrieved.approval_id == approval_id
            assert retrieved.status == "PENDING"
    finally:
        await cleanup_approval(approval_id)


@pytest.mark.asyncio
async def test_missing_execution_retrieval_is_rejected():
    async with AsyncSessionLocal() as db:
        with pytest.raises(ExecutionRecordNotFoundError):
            await get_execution_record(
                db,
                execution_id=uuid4(),
            )


@pytest.mark.asyncio
async def test_execution_creation_does_not_authorize_approval(principal):
    approval_id = await create_test_approval()

    try:
        await approve_test_request(approval_id, principal)
        await create_execution(approval_id)

        async with AsyncSessionLocal() as db:
            approval = await db.get(
                RemediationApprovalRequest,
                approval_id,
            )

            assert approval.status == "APPROVED"
            assert approval.execution_authorized is False
            assert approval.execution_status == "NOT_EXECUTED"
    finally:
        await cleanup_approval(approval_id)
