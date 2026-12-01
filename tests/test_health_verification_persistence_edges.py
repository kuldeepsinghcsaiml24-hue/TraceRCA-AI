from uuid import uuid4

import pytest

from backend.app.db.database import AsyncSessionLocal
from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.db.remediation_execution import RemediationExecutionRecord
from backend.app.telemetry.health_comparison import compare_health_evidence
from backend.app.telemetry.health_verification_persistence import (
    ExecutionNotEligibleForVerificationError,
    HealthVerificationRecordNotFoundError,
    get_health_verification,
    persist_health_verification,
)
from backend.app.telemetry.remediation_execution_service import (
    execute_authorized_remediation,
)
from tests.test_health_comparison import make_collections
from tests.test_remediation_execution_service import (
    create_authorized_execution,
    cleanup_execution,
)
from tests.test_remediation_execution_service import health_test_execution_handler


def make_result(execution_id, incident_id, **updates):
    baseline, post = make_collections()
    result = compare_health_evidence(
        baseline,
        post,
        execution_id=execution_id,
        incident_id=incident_id,
    )
    return result.model_copy(update=updates)


async def create_successful_execution():
    approval_id, execution_id = await create_authorized_execution()

    async with AsyncSessionLocal() as db:
        execution = await execute_authorized_remediation(
            db,
            execution_id=execution_id,
            handler_registry={"real_service_recovery": health_test_execution_handler},
        )
        assert execution.status == "SUCCEEDED"

    return approval_id, execution_id


@pytest.mark.asyncio
async def test_missing_execution_is_rejected():
    result = make_result(uuid4(), uuid4())

    async with AsyncSessionLocal() as db:
        with pytest.raises(ExecutionNotEligibleForVerificationError):
            await persist_health_verification(db, result=result)


@pytest.mark.asyncio
async def test_incident_mismatch_is_rejected():
    approval_id, execution_id = await create_successful_execution()

    try:
        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            result = make_result(
                execution_id,
                execution.incident_id,
            ).model_copy(update={"incident_id": uuid4()})

            with pytest.raises(
                ExecutionNotEligibleForVerificationError,
                match="incident linkage",
            ):
                await persist_health_verification(db, result=result)
    finally:
        await cleanup_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_service_mismatch_is_rejected():
    approval_id, execution_id = await create_successful_execution()

    try:
        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            result = make_result(
                execution_id,
                execution.incident_id,
                service_name="order-service",
            )

            with pytest.raises(
                ExecutionNotEligibleForVerificationError,
                match="target service",
            ):
                await persist_health_verification(db, result=result)
    finally:
        await cleanup_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_invalid_authorization_snapshot_is_rejected():
    approval_id, execution_id = await create_successful_execution()

    try:
        async with AsyncSessionLocal() as db:
            approval = await db.get(
                RemediationApprovalRequest,
                approval_id,
            )
            assert approval is not None

            approval.authorization_evidence = {}
            await db.commit()

        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            result = make_result(
                execution_id,
                execution.incident_id,
            )

            with pytest.raises(
                ExecutionNotEligibleForVerificationError,
                match="snapshot is invalid",
            ):
                await persist_health_verification(db, result=result)
    finally:
        await cleanup_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_missing_verification_id_raises_not_found():
    async with AsyncSessionLocal() as db:
        with pytest.raises(HealthVerificationRecordNotFoundError):
            await get_health_verification(
                db,
                verification_id=uuid4(),
            )

