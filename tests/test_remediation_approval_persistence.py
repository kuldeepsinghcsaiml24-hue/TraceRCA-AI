import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete

from backend.app.db.database import AsyncSessionLocal
from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.telemetry.remediation_approval_auth import (
    APPROVAL_PERMISSION,
    ApprovalPrincipal,
)
from backend.app.telemetry.remediation_approval_persistence import (
    ApprovalRequestNotFoundError,
    DuplicateApprovalRequestError,
    create_approval_request,
    decide_approval_request,
)
from backend.app.telemetry.remediation_approval_state_machine import (
    ApprovalTransitionError,
)


@pytest.fixture
def principal():
    return ApprovalPrincipal(
        subject="integration-test-approver",
        permissions=frozenset({APPROVAL_PERMISSION}),
    )


async def cleanup_approval(approval_id):
    async with AsyncSessionLocal() as db:
        await db.execute(
            delete(RemediationApprovalRequest).where(
                RemediationApprovalRequest.approval_id == approval_id
            )
        )
        await db.commit()


async def create_test_approval():
    incident_id = uuid4()
    recommendation_id = uuid4()
    validation_id = uuid4()

    async with AsyncSessionLocal() as db:
        approval = await create_approval_request(
            db,
            incident_id=incident_id,
            recommendation_id=recommendation_id,
            validation_id=validation_id,
            policy_version="test-policy-v1",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
            authorization_evidence={
                "snapshot_version": 1,
                "evidence_status": "AVAILABLE",
                "recommendation": {"strategy_id": "test-strategy"},
                "policy_result": {"decision": "ELIGIBLE_FOR_APPROVAL"},
            },
        )

        return approval.approval_id, recommendation_id, validation_id


@pytest.mark.asyncio
async def test_persistence_creates_approval_request():
    approval_id, _, _ = await create_test_approval()

    try:
        async with AsyncSessionLocal() as db:
            approval = await db.get(
                RemediationApprovalRequest,
                approval_id,
            )

            assert approval is not None
            assert approval.status == "PENDING"
            assert approval.execution_authorized is False
            assert approval.execution_status == "NOT_EXECUTED"
            assert approval.authorization_evidence is not None
            assert approval.authorization_evidence["snapshot_version"] == 1
            assert approval.authorization_evidence["evidence_status"] == "AVAILABLE"
            assert approval.authorization_evidence["recommendation"]["strategy_id"] == "test-strategy"
            assert approval.authorization_evidence["policy_result"]["decision"] == "ELIGIBLE_FOR_APPROVAL"
    finally:
        await cleanup_approval(approval_id)


@pytest.mark.asyncio
async def test_duplicate_recommendation_validation_is_rejected():
    approval_id, recommendation_id, validation_id = (
        await create_test_approval()
    )

    try:
        async with AsyncSessionLocal() as db:
            with pytest.raises(DuplicateApprovalRequestError):
                await create_approval_request(
                    db,
                    incident_id=uuid4(),
                    recommendation_id=recommendation_id,
                    validation_id=validation_id,
                    policy_version="test-policy-v1",
                    expires_at=(
                        datetime.now(timezone.utc) + timedelta(minutes=30)
                    ),
                )
    finally:
        await cleanup_approval(approval_id)


@pytest.mark.asyncio
async def test_concurrent_conflicting_decisions_only_allow_one(principal):
    approval_id, _, _ = await create_test_approval()

    async def decide(action):
        async with AsyncSessionLocal() as db:
            return await decide_approval_request(
                db,
                approval_id=approval_id,
                action=action,
                principal=principal,
                reason=f"Integration test: {action}",
            )

    try:
        results = await asyncio.gather(
            decide("APPROVE"),
            decide("REJECT"),
            return_exceptions=True,
        )

        successes = [
            result for result in results
            if isinstance(result, RemediationApprovalRequest)
        ]

        failures = [
            result for result in results
            if isinstance(result, ApprovalTransitionError)
        ]

        assert len(successes) == 1
        assert len(failures) == 1

        assert successes[0].status in {"APPROVED", "REJECTED"}
        assert successes[0].execution_authorized is False
        assert successes[0].execution_status == "NOT_EXECUTED"

        async with AsyncSessionLocal() as db:
            persisted = await db.get(
                RemediationApprovalRequest,
                approval_id,
            )

            assert persisted.status == successes[0].status
            assert persisted.execution_authorized is False
            assert persisted.execution_status == "NOT_EXECUTED"
    finally:
        await cleanup_approval(approval_id)


@pytest.mark.asyncio
async def test_missing_approval_request_is_rejected(principal):
    async with AsyncSessionLocal() as db:
        with pytest.raises(ApprovalRequestNotFoundError):
            await decide_approval_request(
                db,
                approval_id=uuid4(),
                action="APPROVE",
                principal=principal,
            )

