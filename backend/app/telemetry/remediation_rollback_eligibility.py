"""Fail-closed eligibility assessment for controlled remediation rollback."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.health_verification import HealthVerificationRecord
from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.db.remediation_execution import RemediationExecutionRecord
from backend.app.db.remediation_rollback import RemediationRollbackRecord

from .remediation_execution_authorization import (
    ALLOWED_STRATEGY_HANDLERS,
    ExecutionAuthorizationGateError,
    _load_authorization_snapshot,
)
from .remediation_policy_config import DEFAULT_REMEDIATION_POLICY


class RollbackEligibilityError(ValueError):
    """Raised when rollback eligibility evidence is inconsistent."""


class RollbackEligibilityRecordNotFoundError(LookupError):
    """Raised when a required execution record does not exist."""


@dataclass(frozen=True, slots=True)
class RollbackEligibilityAssessment:
    """Read-only assessment; eligibility does not authorize rollback."""

    eligible: bool
    reason: str
    execution_id: UUID
    incident_id: UUID
    verification_id: UUID | None = None
    strategy_id: str | None = None
    handler_id: str | None = None


def _require_aware_timestamp(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise RollbackEligibilityError(
            f"{field_name} must be timezone-aware."
        )


async def assess_rollback_eligibility(
    db: AsyncSession,
    *,
    execution_id: UUID,
    exclude_rollback_id: UUID | None = None,
) -> RollbackEligibilityAssessment:
    """
    Assess whether a completed remediation may be considered for human-reviewed
    rollback.

    This function is read-only. It does not authorize, create, or execute
    rollback operations.
    """

    execution_result = await db.execute(
        select(RemediationExecutionRecord).where(
            RemediationExecutionRecord.execution_id == execution_id
        )
    )
    execution = execution_result.scalar_one_or_none()

    if execution is None:
        raise RollbackEligibilityRecordNotFoundError(
            "Remediation execution record does not exist."
        )

    def ineligible(reason: str, **kwargs):
        return RollbackEligibilityAssessment(
            eligible=False,
            reason=reason,
            execution_id=execution.execution_id,
            incident_id=execution.incident_id,
            **kwargs,
        )

    if execution.status != "SUCCEEDED":
        return ineligible(
            "Original remediation execution must be SUCCEEDED."
        )

    if execution.completed_at is None:
        return ineligible(
            "Original remediation execution has no completion timestamp."
        )

    _require_aware_timestamp(
        execution.completed_at,
        "Execution completion timestamp",
    )

    approval_result = await db.execute(
        select(RemediationApprovalRequest).where(
            RemediationApprovalRequest.approval_id == execution.approval_id
        )
    )
    approval = approval_result.scalar_one_or_none()

    if approval is None:
        raise RollbackEligibilityRecordNotFoundError(
            "Linked approval request does not exist."
        )

    if (
        approval.incident_id != execution.incident_id
        or approval.recommendation_id != execution.recommendation_id
        or approval.validation_id != execution.validation_id
    ):
        raise RollbackEligibilityError(
            "Execution and approval linkage is inconsistent."
        )

    try:
        recommendation, _ = _load_authorization_snapshot(
            approval,
            execution,
            DEFAULT_REMEDIATION_POLICY,
            require_active_policy_version=False,
        )
    except ExecutionAuthorizationGateError as exc:
        raise RollbackEligibilityError(
            "Original remediation authorization evidence is invalid."
        ) from exc

    expected_handler = ALLOWED_STRATEGY_HANDLERS.get(
        recommendation.strategy_id
    )

    if expected_handler is None:
        return ineligible(
            "Remediation strategy has no allowlisted rollback handler.",
            strategy_id=recommendation.strategy_id,
        )

    if execution.handler_id != expected_handler:
        raise RollbackEligibilityError(
            "Execution handler does not match its allowlisted strategy."
        )

    verification_result = await db.execute(
        select(HealthVerificationRecord).where(
            HealthVerificationRecord.execution_id == execution.execution_id
        )
    )
    verification = verification_result.scalar_one_or_none()

    if verification is None:
        return ineligible(
            "Persisted post-remediation health verification is required.",
            strategy_id=recommendation.strategy_id,
            handler_id=expected_handler,
        )

    if (
        verification.execution_id != execution.execution_id
        or verification.incident_id != execution.incident_id
    ):
        raise RollbackEligibilityError(
            "Health verification linkage is inconsistent."
        )

    _require_aware_timestamp(
        verification.evaluated_at,
        "Health verification timestamp",
    )

    if verification.status not in {"DEGRADED", "UNHEALTHY"}:
        return ineligible(
            "Health verification must be DEGRADED or UNHEALTHY.",
            verification_id=verification.verification_id,
            strategy_id=recommendation.strategy_id,
            handler_id=expected_handler,
        )

    rollback_query = select(RemediationRollbackRecord).where(
        RemediationRollbackRecord.execution_id == execution.execution_id
    )

    if exclude_rollback_id is not None:
        rollback_query = rollback_query.where(
            RemediationRollbackRecord.rollback_id != exclude_rollback_id
        )

    rollback_result = await db.execute(rollback_query)
    existing_rollback = rollback_result.scalar_one_or_none()

    if existing_rollback is not None:
        return ineligible(
            "A rollback record already exists for this execution.",
            verification_id=verification.verification_id,
            strategy_id=recommendation.strategy_id,
            handler_id=expected_handler,
        )

    return RollbackEligibilityAssessment(
        eligible=True,
        reason=(
            "Execution, health verification, authorization evidence, "
            "and compensation handler satisfy rollback eligibility checks. "
            "Human authorization is still required."
        ),
        execution_id=execution.execution_id,
        incident_id=execution.incident_id,
        verification_id=verification.verification_id,
        strategy_id=recommendation.strategy_id,
        handler_id=expected_handler,
    )

