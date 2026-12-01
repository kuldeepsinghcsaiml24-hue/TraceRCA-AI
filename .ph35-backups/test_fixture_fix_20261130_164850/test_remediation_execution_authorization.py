import asyncio
from dataclasses import replace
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
    ExecutionAuthorizationGateError,
    authorize_remediation_execution,
)
from backend.app.telemetry.remediation_execution_persistence import (
    create_execution_record,
)
from backend.app.telemetry.remediation_policy_config import (
    DEFAULT_REMEDIATION_POLICY,
)
from backend.app.telemetry.remediation_policy_evaluator import (
    evaluate_recommendation_policy,
)
from backend.app.telemetry.remediation_models import RemediationRecommendation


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


async def create_authorized_test_execution():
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
        subject="authorization-test-approver",
        permissions=frozenset({APPROVAL_PERMISSION}),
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
            reason="Integration test approval",
            now=now,
        )

        execution = await create_execution_record(
            db,
            approval_id=approval_id,
            handler_id="simulated_service_recovery",
            idempotency_key=f"auth-test-{uuid4()}",
            requested_by="authorization-test-requester",
            now=now,
        )

        execution_id = execution.execution_id

    return approval_id, execution_id


async def cleanup_test_execution(approval_id, execution_id):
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


def execution_principal():
    return ApprovalPrincipal(
        subject="authorization-test-executor",
        permissions=frozenset({EXECUTION_PERMISSION}),
    )


@pytest.mark.asyncio
async def test_execution_gate_authorizes_valid_approved_execution():
    approval_id, execution_id = await create_authorized_test_execution()

    try:
        async with AsyncSessionLocal() as db:
            execution = await authorize_remediation_execution(
                db,
                execution_id=execution_id,
                principal=execution_principal(),
            )

            assert execution.status == "AUTHORIZED"
            assert execution.authorized_by == "authorization-test-executor"
            assert execution.authorized_at is not None
            assert execution.authorization_policy_version == (
                DEFAULT_REMEDIATION_POLICY.policy_version
            )

        async with AsyncSessionLocal() as db:
            approval = await db.get(RemediationApprovalRequest, approval_id)

            assert approval.status == "APPROVED"
            assert approval.execution_authorized is False
            assert approval.execution_status == "NOT_EXECUTED"
    finally:
        await cleanup_test_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_execution_gate_rejects_missing_principal():
    approval_id, execution_id = await create_authorized_test_execution()

    try:
        async with AsyncSessionLocal() as db:
            with pytest.raises(PermissionError):
                await authorize_remediation_execution(
                    db,
                    execution_id=execution_id,
                    principal=None,
                )
    finally:
        await cleanup_test_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_execution_gate_rejects_approval_only_permission():
    approval_id, execution_id = await create_authorized_test_execution()

    approval_only_principal = ApprovalPrincipal(
        subject="approval-only-user",
        permissions=frozenset({APPROVAL_PERMISSION}),
    )

    try:
        async with AsyncSessionLocal() as db:
            with pytest.raises(PermissionError):
                await authorize_remediation_execution(
                    db,
                    execution_id=execution_id,
                    principal=approval_only_principal,
                )
    finally:
        await cleanup_test_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_execution_gate_rejects_expired_approval():
    approval_id, execution_id = await create_authorized_test_execution()

    try:
        async with AsyncSessionLocal() as db:
            approval = await db.get(RemediationApprovalRequest, approval_id)
            approval.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            await db.commit()

        async with AsyncSessionLocal() as db:
            with pytest.raises(ExecutionAuthorizationGateError, match="expired"):
                await authorize_remediation_execution(
                    db,
                    execution_id=execution_id,
                    principal=execution_principal(),
                )
    finally:
        await cleanup_test_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_execution_gate_rejects_changed_policy_version():
    approval_id, execution_id = await create_authorized_test_execution()

    changed_policy = replace(
        DEFAULT_REMEDIATION_POLICY,
        policy_version="2.0.0",
    )

    try:
        async with AsyncSessionLocal() as db:
            with pytest.raises(
                ExecutionAuthorizationGateError,
                match="policy version",
            ):
                await authorize_remediation_execution(
                    db,
                    execution_id=execution_id,
                    principal=execution_principal(),
                    config=changed_policy,
                )
    finally:
        await cleanup_test_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_execution_gate_rejects_current_policy_blocked_service():
    approval_id, execution_id = await create_authorized_test_execution()

    blocked_policy = replace(
        DEFAULT_REMEDIATION_POLICY,
        blocked_service_names=frozenset({"payment-service"}),
    )

    try:
        async with AsyncSessionLocal() as db:
            with pytest.raises(ExecutionAuthorizationGateError):
                await authorize_remediation_execution(
                    db,
                    execution_id=execution_id,
                    principal=execution_principal(),
                    config=blocked_policy,
                )
    finally:
        await cleanup_test_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_execution_gate_rejects_handler_strategy_mismatch():
    approval_id, execution_id = await create_authorized_test_execution()

    try:
        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            execution.handler_id = "unapproved_handler"
            await db.commit()

        async with AsyncSessionLocal() as db:
            with pytest.raises(
                ExecutionAuthorizationGateError,
                match="handler",
            ):
                await authorize_remediation_execution(
                    db,
                    execution_id=execution_id,
                    principal=execution_principal(),
                )
    finally:
        await cleanup_test_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_execution_gate_rejects_tampered_snapshot():
    approval_id, execution_id = await create_authorized_test_execution()

    try:
        async with AsyncSessionLocal() as db:
            approval = await db.get(
                RemediationApprovalRequest,
                approval_id,
            )
            tampered_snapshot = dict(approval.authorization_evidence)
            tampered_snapshot["incident_id"] = str(uuid4())
            approval.authorization_evidence = tampered_snapshot
            await db.commit()

        async with AsyncSessionLocal() as db:
            with pytest.raises(
                ExecutionAuthorizationGateError,
                match="incident",
            ):
                await authorize_remediation_execution(
                    db,
                    execution_id=execution_id,
                    principal=execution_principal(),
                )
    finally:
        await cleanup_test_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_execution_gate_rejects_repeated_authorization():
    approval_id, execution_id = await create_authorized_test_execution()

    try:
        async with AsyncSessionLocal() as db:
            first = await authorize_remediation_execution(
                db,
                execution_id=execution_id,
                principal=execution_principal(),
            )
            assert first.status == "AUTHORIZED"

        async with AsyncSessionLocal() as db:
            with pytest.raises(
                ExecutionAuthorizationGateError,
                match="PENDING",
            ):
                await authorize_remediation_execution(
                    db,
                    execution_id=execution_id,
                    principal=execution_principal(),
                )
    finally:
        await cleanup_test_execution(approval_id, execution_id)


@pytest.mark.asyncio
async def test_concurrent_authorization_allows_only_one_request():
    approval_id, execution_id = await create_authorized_test_execution()

    async def authorize_once():
        async with AsyncSessionLocal() as db:
            return await authorize_remediation_execution(
                db,
                execution_id=execution_id,
                principal=execution_principal(),
            )

    try:
        results = await asyncio.gather(
            authorize_once(),
            authorize_once(),
            return_exceptions=True,
        )

        successes = [
            result
            for result in results
            if isinstance(result, RemediationExecutionRecord)
        ]
        failures = [
            result
            for result in results
            if isinstance(result, ExecutionAuthorizationGateError)
        ]

        assert len(successes) == 1
        assert len(failures) == 1
        assert successes[0].status == "AUTHORIZED"

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            assert persisted.status == "AUTHORIZED"
            assert persisted.authorized_by == "authorization-test-executor"
    finally:
        await cleanup_test_execution(approval_id, execution_id)
