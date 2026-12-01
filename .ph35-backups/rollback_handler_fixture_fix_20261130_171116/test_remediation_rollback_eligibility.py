import pytest

from sqlalchemy import delete

from backend.app.db.database import AsyncSessionLocal
from backend.app.db.health_verification import HealthVerificationRecord
from backend.app.db.remediation_execution import RemediationExecutionRecord
from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.telemetry.remediation_rollback_eligibility import (
    RollbackEligibilityError,
)
from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.db.remediation_rollback import RemediationRollbackRecord
from backend.app.telemetry.health_comparison import compare_health_evidence
from backend.app.telemetry.health_verification_persistence import (
    persist_health_verification,
)
from backend.app.telemetry.remediation_execution_service import (
    execute_authorized_remediation,
)
from backend.app.telemetry.remediation_rollback_eligibility import (
    assess_rollback_eligibility,
    _require_aware_timestamp,
)
from tests.test_health_comparison import make_collections
from tests.test_remediation_execution_service import (
    create_authorized_execution,
    cleanup_execution,
)


async def create_completed_execution_with_verification(status="DEGRADED"):
    approval_id, execution_id = await create_authorized_execution()

    async def test_execution_handler(context):
        return {
            "mode": "test",
            "handler_id": "real_service_recovery",
            "outcome": "success",
            "service_name": context.service_name,
            "result_data": {},
        }

    try:
        async with AsyncSessionLocal() as db:
            execution = await execute_authorized_remediation(
                db,
                execution_id=execution_id,
                handler_registry={
                    "real_service_recovery": test_execution_handler,
                },
            )
            assert execution.status == "SUCCEEDED"

        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            assert execution is not None

            baseline, post = make_collections()

            result = compare_health_evidence(
                baseline,
                post,
                execution_id=execution_id,
                incident_id=execution.incident_id,
            )

            verification = await persist_health_verification(
                db,
                result=result,
            )

            if status != verification.status:
                verification.status = status
                await db.commit()

        return approval_id, execution_id, verification.verification_id

    except Exception:
        await cleanup_execution(approval_id, execution_id)
        raise


async def cleanup_eligibility_test(
    approval_id,
    execution_id,
):
    async with AsyncSessionLocal() as db:
        await db.execute(
            delete(HealthVerificationRecord).where(
                HealthVerificationRecord.execution_id == execution_id
            )
        )
        await db.commit()

    await cleanup_execution(approval_id, execution_id)


async def _ph35_test_execution_handler(context):
    return {
        "mode": "test",
        "handler_id": "real_service_recovery",
        "outcome": "success",
        "service_name": context.service_name,
        "result_data": {},
    }


@pytest.mark.asyncio
async def test_degraded_health_is_eligible_for_human_review():
    approval_id, execution_id, verification_id = (
        await create_completed_execution_with_verification("DEGRADED")
    )

    try:
        async with AsyncSessionLocal() as db:
            assessment = await assess_rollback_eligibility(
                db,
                execution_id=execution_id,
            )

            assert assessment.eligible is True
            assert assessment.execution_id == execution_id
            assert assessment.verification_id == verification_id
            assert assessment.strategy_id == "SERVICE_AVAILABILITY_RECOVERY"
            assert assessment.handler_id == "real_service_recovery"
            assert "Human authorization is still required" in assessment.reason

    finally:
        await cleanup_eligibility_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_healthy_verification_is_not_eligible():
    approval_id, execution_id, _ = (
        await create_completed_execution_with_verification("HEALTHY")
    )

    try:
        async with AsyncSessionLocal() as db:
            assessment = await assess_rollback_eligibility(
                db,
                execution_id=execution_id,
            )

            assert assessment.eligible is False
            assert "DEGRADED or UNHEALTHY" in assessment.reason

    finally:
        await cleanup_eligibility_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_missing_health_verification_is_not_eligible():
    approval_id, execution_id = await create_authorized_execution()

    try:
        async with AsyncSessionLocal() as db:
            execution = await execute_authorized_remediation(
                db,
                execution_id=execution_id,
                handler_registry={"real_service_recovery": _ph35_test_execution_handler},
            )
            assert execution.status == "SUCCEEDED"

        async with AsyncSessionLocal() as db:
            assessment = await assess_rollback_eligibility(
                db,
                execution_id=execution_id,
            )

            assert assessment.eligible is False
            assert "health verification is required" in assessment.reason

    finally:
        await cleanup_eligibility_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_non_successful_execution_is_not_eligible():
    approval_id, execution_id = await create_authorized_execution()

    try:
        async with AsyncSessionLocal() as db:
            assessment = await assess_rollback_eligibility(
                db,
                execution_id=execution_id,
            )

            assert assessment.eligible is False
            assert "must be SUCCEEDED" in assessment.reason

    finally:
        await cleanup_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_unhealthy_verification_is_eligible_for_human_review():
    approval_id, execution_id, verification_id = (
        await create_completed_execution_with_verification("UNHEALTHY")
    )

    try:
        async with AsyncSessionLocal() as db:
            assessment = await assess_rollback_eligibility(
                db,
                execution_id=execution_id,
            )

            assert assessment.eligible is True
            assert assessment.verification_id == verification_id
            assert "Human authorization is still required" in assessment.reason

    finally:
        await cleanup_eligibility_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_insufficient_data_verification_is_not_eligible():
    approval_id, execution_id, _ = (
        await create_completed_execution_with_verification("INSUFFICIENT_DATA")
    )

    try:
        async with AsyncSessionLocal() as db:
            assessment = await assess_rollback_eligibility(
                db,
                execution_id=execution_id,
            )

            assert assessment.eligible is False
            assert "DEGRADED or UNHEALTHY" in assessment.reason

    finally:
        await cleanup_eligibility_test(approval_id, execution_id)



@pytest.mark.asyncio
async def test_existing_rollback_record_prevents_duplicate_eligibility():
    from datetime import datetime, timezone

    from uuid import uuid4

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
                idempotency_key=f"rollback-test-{uuid4()}",
                requested_at=datetime.now(timezone.utc),
                requested_by="rollback-eligibility-test",
            )

            db.add(rollback)
            await db.commit()

        async with AsyncSessionLocal() as db:
            assessment = await assess_rollback_eligibility(
                db,
                execution_id=execution_id,
            )

            assert assessment.eligible is False
            assert "rollback record already exists" in assessment.reason

    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(
                delete(RemediationRollbackRecord).where(
                    RemediationRollbackRecord.execution_id == execution_id
                )
            )
            await db.commit()

        await cleanup_eligibility_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_historical_policy_version_remains_eligible_for_rollback_review():
    approval_id, execution_id, verification_id = (
        await create_completed_execution_with_verification("DEGRADED")
    )

    try:
        async with AsyncSessionLocal() as db:
            approval = await db.get(
                RemediationApprovalRequest,
                approval_id,
            )
            assert approval is not None
            assert approval.authorization_evidence is not None

            snapshot = dict(approval.authorization_evidence)
            policy_result = dict(snapshot["policy_result"])

            approval.policy_version = "0.9.0"
            policy_result["policy_version"] = "0.9.0"
            snapshot["policy_result"] = policy_result
            approval.authorization_evidence = snapshot

            await db.commit()

        async with AsyncSessionLocal() as db:
            assessment = await assess_rollback_eligibility(
                db,
                execution_id=execution_id,
            )

            assert assessment.eligible is True
            assert assessment.verification_id == verification_id
            assert assessment.strategy_id == "SERVICE_AVAILABILITY_RECOVERY"
            assert "Human authorization is still required" in assessment.reason

    finally:
        await cleanup_eligibility_test(approval_id, execution_id)

@pytest.mark.asyncio
async def test_missing_execution_completion_timestamp_is_not_eligible():
    approval_id, execution_id, _ = (
        await create_completed_execution_with_verification("DEGRADED")
    )

    try:
        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            assert execution is not None

            execution.completed_at = None
            await db.commit()

        async with AsyncSessionLocal() as db:
            assessment = await assess_rollback_eligibility(
                db,
                execution_id=execution_id,
            )

            assert assessment.eligible is False
            assert "no completion timestamp" in assessment.reason

    finally:
        await cleanup_eligibility_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_inconsistent_approval_linkage_is_rejected():
    from uuid import uuid4

    approval_id, execution_id, _ = (
        await create_completed_execution_with_verification("DEGRADED")
    )

    try:
        async with AsyncSessionLocal() as db:
            approval = await db.get(
                RemediationApprovalRequest,
                approval_id,
            )
            assert approval is not None

            approval.incident_id = uuid4()
            await db.commit()

        async with AsyncSessionLocal() as db:
            with pytest.raises(
                RollbackEligibilityError,
                match="linkage is inconsistent",
            ):
                await assess_rollback_eligibility(
                    db,
                    execution_id=execution_id,
                )

    finally:
        await cleanup_eligibility_test(approval_id, execution_id)


@pytest.mark.asyncio
async def test_corrupted_authorization_snapshot_is_rejected():
    approval_id, execution_id, _ = (
        await create_completed_execution_with_verification("DEGRADED")
    )

    try:
        async with AsyncSessionLocal() as db:
            approval = await db.get(
                RemediationApprovalRequest,
                approval_id,
            )
            assert approval is not None
            assert approval.authorization_evidence is not None

            snapshot = dict(approval.authorization_evidence)
            snapshot.pop("policy_result", None)
            approval.authorization_evidence = snapshot
            await db.commit()

        async with AsyncSessionLocal() as db:
            with pytest.raises(
                RollbackEligibilityError,
                match="authorization evidence is invalid",
            ):
                await assess_rollback_eligibility(
                    db,
                    execution_id=execution_id,
                )

    finally:
        await cleanup_eligibility_test(approval_id, execution_id)


def test_naive_timestamps_are_rejected_by_timestamp_guard():
    from datetime import datetime, timezone

    naive_timestamp = datetime(2026, 1, 1, 12, 0, 0)

    with pytest.raises(
        RollbackEligibilityError,
        match="must be timezone-aware",
    ):
        _require_aware_timestamp(
            naive_timestamp,
            "Execution completion timestamp",
        )

    with pytest.raises(
        RollbackEligibilityError,
        match="must be timezone-aware",
    ):
        _require_aware_timestamp(
            naive_timestamp,
            "Health verification timestamp",
        )

    aware_timestamp = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    _require_aware_timestamp(
        aware_timestamp,
        "Execution completion timestamp",
    )
