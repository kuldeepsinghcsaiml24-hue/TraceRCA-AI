import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete

from backend.app.db.database import AsyncSessionLocal
from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.db.remediation_execution import RemediationExecutionRecord

from backend.app.telemetry.rca_models import (
    CONFIDENCE_DIMENSIONS,
    EvidenceConfidenceAssessment,
)
from backend.app.telemetry.remediation_approval_auth import (
    APPROVAL_PERMISSION,
    EXECUTION_PERMISSION,
    ApprovalPrincipal,
)
from backend.app.telemetry.remediation_approval_persistence import (
    create_approval_request,
    decide_approval_request,
)
from backend.app.telemetry.remediation_catalog import get_strategy_by_id
from backend.app.telemetry.remediation_execution_authorization import (
    authorize_remediation_execution,
)
from backend.app.telemetry.remediation_execution_handlers import (
    ExecutionHandlerContext,
)
from backend.app.telemetry.remediation_execution_service import (
    ControlledExecutionError,
    execute_authorized_remediation,
)
from backend.app.telemetry.remediation_models import RemediationRecommendation
from backend.app.telemetry.remediation_policy_config import (
    DEFAULT_REMEDIATION_POLICY,
)
from backend.app.telemetry.remediation_policy_evaluator import (
    evaluate_recommendation_policy,
)


def make_recommendation():
    strategy = get_strategy_by_id("SERVICE_AVAILABILITY_RECOVERY")
    assert strategy is not None

    quality = {
        dimension: 85.0
        for dimension in CONFIDENCE_DIMENSIONS
    }

    confidence = EvidenceConfidenceAssessment(
        confidence_score=85.0,
        confidence_level="HIGH",
        evidence_quality=quality,
        confidence_limitations=[],
    )

    return RemediationRecommendation(
        candidate_id=uuid4(),
        service_name="payment-service",
        category=strategy.category,
        classification_status="SUPPORTED",
        strategy_id=strategy.strategy_id,
        recommendation_type=strategy.recommendation_type,
        recommended_action=strategy.recommended_action,
        rationale=strategy.rationale,
        priority="HIGH",
        risk_level=strategy.risk_level,
        impact_level=strategy.impact_level,
        expected_impact=strategy.expected_impact,
        source_ranking_score=85.0,
        source_confidence_assessment=confidence,
        source_verification_status="VERIFIED",
        supporting_evidence_ids=[101, 102],
        execution_status="NOT_EXECUTED",
    )


async def health_test_execution_handler(context):
    """Inert handler used by health verification integration tests."""
    return {
        "mode": "test",
        "handler_id": "real_service_recovery",
        "outcome": "success",
        "service_name": context.service_name,
        "result_data": {},
    }


async def create_authorized_execution():
    now = datetime.now(timezone.utc)
    incident_id = uuid4()
    recommendation = make_recommendation()

    policy_result = evaluate_recommendation_policy(
        recommendation=recommendation,
        evidence_status="AVAILABLE",
        config=DEFAULT_REMEDIATION_POLICY,
    )

    assert policy_result.decision == "ELIGIBLE_FOR_APPROVAL"

    snapshot = {
        "snapshot_version": 1,
        "captured_at": now.isoformat(),
        "incident_id": str(incident_id),
        "evidence_status": "AVAILABLE",
        "validation_status": "VALIDATED",
        "recommendation": recommendation.model_dump(mode="json"),
        "policy_result": policy_result.model_dump(mode="json"),
    }

    approval_principal = ApprovalPrincipal(
        subject="execution-service-test-approver",
        permissions=frozenset({APPROVAL_PERMISSION}),
    )

    execution_principal = ApprovalPrincipal(
        subject="execution-service-test-executor",
        permissions=frozenset({EXECUTION_PERMISSION}),
    )

    async with AsyncSessionLocal() as db:
        approval = await create_approval_request(
            db,
            incident_id=incident_id,
            recommendation_id=recommendation.recommendation_id,
            validation_id=policy_result.validation_id,
            policy_version=DEFAULT_REMEDIATION_POLICY.policy_version,
            expires_at=now + timedelta(minutes=30),
            authorization_evidence=snapshot,
        )

        approval_id = approval.approval_id

        await decide_approval_request(
            db,
            approval_id=approval_id,
            action="APPROVE",
            principal=approval_principal,
            reason="Controlled execution integration test",
            now=now,
        )

        execution = await db.execute(
            __import__("sqlalchemy").select(RemediationApprovalRequest).where(
                RemediationApprovalRequest.approval_id == approval_id
            )
        )
        assert execution.scalar_one().status == "APPROVED"

        from backend.app.telemetry.remediation_execution_persistence import (
            create_execution_record,
        )

        record = await create_execution_record(
            db,
            approval_id=approval_id,
            handler_id="real_service_recovery",
            idempotency_key=f"service-test-{uuid4()}",
            requested_by="execution-service-test-requester",
            now=now,
        )

        execution_id = record.execution_id

    async with AsyncSessionLocal() as db:
        await authorize_remediation_execution(
            db,
            execution_id=execution_id,
            principal=execution_principal,
            now=now,
        )

    return approval_id, execution_id


async def cleanup_execution(approval_id, execution_id):
    async with AsyncSessionLocal() as db:
        await db.execute(
            delete(RemediationExecutionRecord).where(
                RemediationExecutionRecord.execution_id == execution_id
            )
        )
        await db.execute(
            delete(RemediationApprovalRequest).where(
                RemediationApprovalRequest.approval_id == approval_id
            )
        )
        await db.commit()


@pytest.mark.asyncio
async def test_injected_test_handler_execution_succeeds():
    approval_id, execution_id = await create_authorized_execution()

    async def test_handler(context: ExecutionHandlerContext):
        return {
            "mode": "test",
            "handler_id": "real_service_recovery",
            "outcome": "success",
            "service_name": context.service_name,
        }

    try:
        async with AsyncSessionLocal() as db:
            result = await execute_authorized_remediation(
                db,
                execution_id=execution_id,
                handler_registry={"real_service_recovery": test_handler},
            )

            assert result.status == "SUCCEEDED"
            assert result.started_at is not None
            assert result.completed_at is not None
            assert result.result["mode"] == "test"
            assert result.result["handler_id"] == "real_service_recovery"
            assert result.result["service_name"] == "payment-service"
            assert result.error_code is None
            assert result.error_message is None

        async with AsyncSessionLocal() as db:
            approval = await db.get(
                RemediationApprovalRequest,
                approval_id,
            )
            assert approval.execution_authorized is False
            assert approval.execution_status == "NOT_EXECUTED"
    finally:
        await cleanup_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_handler_failure_is_persisted_without_exposing_exception():
    approval_id, execution_id = await create_authorized_execution()

    async def failing_handler(context: ExecutionHandlerContext):
        raise RuntimeError("sensitive internal handler details")

    try:
        async with AsyncSessionLocal() as db:
            result = await execute_authorized_remediation(
                db,
                execution_id=execution_id,
                handler_registry={
                    "real_service_recovery": failing_handler,
                },
            )

            assert result.status == "FAILED"
            assert result.started_at is not None
            assert result.completed_at is not None
            assert result.error_code == "HANDLER_EXECUTION_FAILED"
            assert "sensitive" not in result.error_message
            assert result.result is None
    finally:
        await cleanup_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_unknown_handler_is_rejected_before_execution():
    approval_id, execution_id = await create_authorized_execution()

    try:
        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            execution.handler_id = "unknown_handler"
            await db.commit()

        async with AsyncSessionLocal() as db:
            with pytest.raises(ControlledExecutionError):
                await execute_authorized_remediation(
                    db,
                    execution_id=execution_id,
                )

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            assert persisted.status == "AUTHORIZED"
            assert persisted.started_at is None
    finally:
        await cleanup_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_non_authorized_execution_cannot_invoke_handler():
    approval_id, execution_id = await create_authorized_execution()
    invocation_count = 0

    async def counting_handler(context: ExecutionHandlerContext):
        nonlocal invocation_count
        invocation_count += 1
        return {"mode": "test"}

    try:
        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            execution.status = "PENDING"
            await db.commit()

        async with AsyncSessionLocal() as db:
            with pytest.raises(ControlledExecutionError):
                await execute_authorized_remediation(
                    db,
                    execution_id=execution_id,
                    handler_registry={
                        "real_service_recovery": counting_handler,
                    },
                )

        assert invocation_count == 0
    finally:
        await cleanup_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_missing_authorization_metadata_prevents_execution():
    approval_id, execution_id = await create_authorized_execution()

    try:
        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            execution.authorized_by = None
            await db.commit()

        async with AsyncSessionLocal() as db:
            with pytest.raises(
                ControlledExecutionError,
                match="identity",
            ):
                await execute_authorized_remediation(
                    db,
                    execution_id=execution_id,
                )

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            assert persisted.status == "AUTHORIZED"
            assert persisted.started_at is None
    finally:
        await cleanup_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_concurrent_execution_invokes_handler_only_once():
    approval_id, execution_id = await create_authorized_execution()
    invocation_count = 0

    async def counting_handler(context: ExecutionHandlerContext):
        nonlocal invocation_count
        invocation_count += 1
        await asyncio.sleep(0.1)
        return {"mode": "test", "outcome": "success"}

    async def execute_once():
        async with AsyncSessionLocal() as db:
            try:
                return await execute_authorized_remediation(
                    db,
                    execution_id=execution_id,
                    handler_registry={
                        "real_service_recovery": counting_handler,
                    },
                )
            except ControlledExecutionError as exc:
                return exc

    try:
        results = await asyncio.gather(
            execute_once(),
            execute_once(),
        )

        successes = [
            item for item in results
            if isinstance(item, RemediationExecutionRecord)
        ]
        failures = [
            item for item in results
            if isinstance(item, ControlledExecutionError)
        ]

        assert len(successes) == 1
        assert len(failures) == 1
        assert invocation_count == 1
        assert successes[0].status == "SUCCEEDED"

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            assert persisted.status == "SUCCEEDED"
    finally:
        await cleanup_execution(approval_id, execution_id)
