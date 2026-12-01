from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.telemetry.remediation_approval_auth import ApprovalPrincipal
from backend.app.telemetry.remediation_approval_service import (
    apply_approval_transition,
)


class DuplicateApprovalRequestError(ValueError):
    """An approval request already exists for this recommendation and validation."""


class ApprovalRequestNotFoundError(LookupError):
    """The requested approval record does not exist."""


async def create_approval_request(
    db: AsyncSession,
    *,
    incident_id: UUID,
    recommendation_id: UUID,
    validation_id: UUID,
    policy_version: str,
    expires_at: datetime,
    authorization_evidence: dict | None = None,
) -> RemediationApprovalRequest:
    """Persist an approval request with database-enforced duplicate protection."""

    approval = RemediationApprovalRequest(
        incident_id=incident_id,
        recommendation_id=recommendation_id,
        validation_id=validation_id,
        policy_version=policy_version,
        authorization_evidence=authorization_evidence,
        expires_at=expires_at,
        status="PENDING",
        execution_authorized=False,
        execution_status="NOT_EXECUTED",
    )

    try:
        db.add(approval)
        await db.commit()
        await db.refresh(approval)
        return approval
    except IntegrityError as exc:
        await db.rollback()
        raise DuplicateApprovalRequestError(
            "An approval request already exists for this recommendation "
            "and policy validation."
        ) from exc
    except Exception:
        await db.rollback()
        raise


async def decide_approval_request(
    db: AsyncSession,
    *,
    approval_id: UUID,
    action: str,
    principal: ApprovalPrincipal,
    reason: str | None = None,
    now: datetime | None = None,
) -> RemediationApprovalRequest:
    """
    Apply a human decision under a PostgreSQL row lock.

    Concurrent decisions for the same approval record are serialized.
    The first valid transaction wins; subsequent decisions see its
    committed terminal state and are rejected.
    """

    try:
        result = await db.execute(
            select(RemediationApprovalRequest)
            .where(
                RemediationApprovalRequest.approval_id == approval_id
            )
            .with_for_update()
        )

        approval = result.scalar_one_or_none()

        if approval is None:
            raise ApprovalRequestNotFoundError(
                f"Approval request not found: {approval_id}"
            )

        apply_approval_transition(
            approval=approval,
            action=action,
            principal=principal,
            reason=reason,
            now=now,
        )

        await db.commit()
        await db.refresh(approval)
        return approval

    except Exception:
        await db.rollback()
        raise

