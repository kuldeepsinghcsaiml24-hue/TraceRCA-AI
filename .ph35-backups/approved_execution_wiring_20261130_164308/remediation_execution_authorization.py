"""Fail-closed authorization gate for controlled remediation execution."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.db.remediation_execution import RemediationExecutionRecord

from .remediation_approval_auth import (
    ApprovalPrincipal,
    authorize_execution as authorize_execution_principal,
)
from .remediation_execution_state_machine import (
    ExecutionStatus,
    validate_execution_transition,
)
from .remediation_models import RemediationRecommendation
from .remediation_policy_config import (
    DEFAULT_REMEDIATION_POLICY,
    RemediationPolicyConfig,
)
from .remediation_policy_evaluator import evaluate_recommendation_policy
from .remediation_policy_models import RecommendationPolicyResult


# Explicit mapping. This authorizes a handler identifier only;
# it does not register or invoke an execution handler.
ALLOWED_STRATEGY_HANDLERS = {
    "SERVICE_AVAILABILITY_RECOVERY": "simulated_service_recovery",
}


class ExecutionAuthorizationGateError(PermissionError):
    """Raised whenever remediation execution authorization fails."""


class ExecutionAuthorizationNotFoundError(LookupError):
    """Raised when the requested approval or execution record is missing."""


def _require_timezone_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ExecutionAuthorizationGateError(
            f"{field_name} must be timezone-aware."
        )


def _load_authorization_snapshot(
    approval: RemediationApprovalRequest,
    execution: RemediationExecutionRecord,
    config: RemediationPolicyConfig,
    *,
    require_active_policy_version: bool = True,
) -> tuple[RemediationRecommendation, RecommendationPolicyResult]:
    """Validate and reconstruct trusted authorization evidence."""

    snapshot = approval.authorization_evidence

    if not isinstance(snapshot, dict):
        raise ExecutionAuthorizationGateError(
            "Trusted authorization evidence is missing."
        )

    if snapshot.get("snapshot_version") != 1:
        raise ExecutionAuthorizationGateError(
            "Unsupported authorization snapshot version."
        )

    if snapshot.get("incident_id") != str(approval.incident_id):
        raise ExecutionAuthorizationGateError(
            "Authorization snapshot incident does not match approval."
        )

    if snapshot.get("evidence_status") not in {"AVAILABLE", "PARTIAL", "NONE"}:
        raise ExecutionAuthorizationGateError(
            "Authorization snapshot evidence status is invalid."
        )

    if snapshot.get("validation_status") != "VALIDATED":
        raise ExecutionAuthorizationGateError(
            "Original policy validation was not fully validated."
        )

    try:
        recommendation = RemediationRecommendation.model_validate(
            snapshot["recommendation"]
        )
        original_policy_result = RecommendationPolicyResult.model_validate(
            snapshot["policy_result"]
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ExecutionAuthorizationGateError(
            "Authorization snapshot failed integrity validation."
        ) from exc

    if recommendation.recommendation_id != approval.recommendation_id:
        raise ExecutionAuthorizationGateError(
            "Snapshot recommendation does not match approval."
        )

    if recommendation.recommendation_id != execution.recommendation_id:
        raise ExecutionAuthorizationGateError(
            "Snapshot recommendation does not match execution."
        )

    if recommendation.candidate_id != original_policy_result.candidate_id:
        raise ExecutionAuthorizationGateError(
            "Recommendation candidate does not match policy evidence."
        )

    if original_policy_result.recommendation_id != approval.recommendation_id:
        raise ExecutionAuthorizationGateError(
            "Policy result recommendation does not match approval."
        )

    if original_policy_result.validation_id != approval.validation_id:
        raise ExecutionAuthorizationGateError(
            "Policy validation ID does not match approval."
        )

    if original_policy_result.policy_version != approval.policy_version:
        raise ExecutionAuthorizationGateError(
            "Snapshot policy version does not match approval."
        )

    if (
        require_active_policy_version
        and original_policy_result.policy_version != config.policy_version
    ):
        raise ExecutionAuthorizationGateError(
            "Approval policy version differs from the active policy. "
            "Fresh policy validation and human approval are required."
        )

    if original_policy_result.decision != "ELIGIBLE_FOR_APPROVAL":
        raise ExecutionAuthorizationGateError(
            "Original policy result was not eligible for approval."
        )

    if original_policy_result.human_approval_required is not True:
        raise ExecutionAuthorizationGateError(
            "Original policy evidence has an invalid approval requirement."
        )

    if original_policy_result.execution_authorized is not False:
        raise ExecutionAuthorizationGateError(
            "Original policy evidence contains an unsafe authorization state."
        )

    if original_policy_result.execution_status != "NOT_EXECUTED":
        raise ExecutionAuthorizationGateError(
            "Original policy evidence contains an unsafe execution state."
        )

    if recommendation.execution_status != "NOT_EXECUTED":
        raise ExecutionAuthorizationGateError(
            "Recommendation is not in its original unexecuted state."
        )

    return recommendation, original_policy_result


async def authorize_remediation_execution(
    db: AsyncSession,
    *,
    execution_id: UUID,
    principal: ApprovalPrincipal | None,
    now: datetime | None = None,
    config: RemediationPolicyConfig = DEFAULT_REMEDIATION_POLICY,
) -> RemediationExecutionRecord:
    """
    Authorize one existing execution record.

    This function performs authorization only. It never invokes a handler,
    runs a command, or modifies infrastructure.
    """

    authorized_subject = authorize_execution_principal(principal)
    current_time = now or datetime.now(timezone.utc)

    _require_timezone_aware(current_time, "Authorization time")

    try:
        # Always lock approval before execution to preserve lock ordering.
        execution_lookup = await db.execute(
            select(RemediationExecutionRecord).where(
                RemediationExecutionRecord.execution_id == execution_id
            )
        )
        initial_execution = execution_lookup.scalar_one_or_none()

        if initial_execution is None:
            raise ExecutionAuthorizationNotFoundError(
                "Execution record does not exist."
            )

        approval_lookup = await db.execute(
            select(RemediationApprovalRequest)
            .where(
                RemediationApprovalRequest.approval_id
                == initial_execution.approval_id
            )
            .with_for_update()
        )
        approval = approval_lookup.scalar_one_or_none()

        if approval is None:
            raise ExecutionAuthorizationNotFoundError(
                "Linked approval request does not exist."
            )

        execution_lookup = await db.execute(
            select(RemediationExecutionRecord)
            .where(
                RemediationExecutionRecord.execution_id == execution_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        execution = execution_lookup.scalar_one_or_none()

        if execution is None:
            raise ExecutionAuthorizationNotFoundError(
                "Execution record does not exist."
            )

        if execution.approval_id != approval.approval_id:
            raise ExecutionAuthorizationGateError(
                "Execution and approval linkage is inconsistent."
            )

        if approval.status != "APPROVED":
            raise ExecutionAuthorizationGateError(
                "Only approved requests can be authorized for execution."
            )

        _require_timezone_aware(approval.expires_at, "Approval expiry")

        if approval.expires_at <= current_time:
            raise ExecutionAuthorizationGateError(
                "Approval request has expired."
            )

        if approval.execution_authorized is not False:
            raise ExecutionAuthorizationGateError(
                "Approval execution authorization state is invalid."
            )

        if approval.execution_status != "NOT_EXECUTED":
            raise ExecutionAuthorizationGateError(
                "Approval execution status is not NOT_EXECUTED."
            )

        if execution.status != ExecutionStatus.PENDING.value:
            raise ExecutionAuthorizationGateError(
                "Only PENDING execution records can be authorized."
            )

        if execution.incident_id != approval.incident_id:
            raise ExecutionAuthorizationGateError(
                "Execution incident does not match approval."
            )

        if execution.recommendation_id != approval.recommendation_id:
            raise ExecutionAuthorizationGateError(
                "Execution recommendation does not match approval."
            )

        if execution.validation_id != approval.validation_id:
            raise ExecutionAuthorizationGateError(
                "Execution validation does not match approval."
            )

        recommendation, _ = _load_authorization_snapshot(
            approval,
            execution,
            config,
        )

        expected_handler = ALLOWED_STRATEGY_HANDLERS.get(
            recommendation.strategy_id
        )

        if expected_handler is None or execution.handler_id != expected_handler:
            raise ExecutionAuthorizationGateError(
                "Execution handler is not allowlisted for this strategy."
            )

        # Re-evaluate against the active policy, not just the saved decision.
        current_policy_result = evaluate_recommendation_policy(
            recommendation=recommendation,
            evidence_status=approval.authorization_evidence["evidence_status"],
            config=config,
        )

        if current_policy_result.decision != "ELIGIBLE_FOR_APPROVAL":
            raise ExecutionAuthorizationGateError(
                "Current policy no longer permits this remediation."
            )

        target_status = validate_execution_transition(
            execution.status,
            ExecutionStatus.AUTHORIZED,
        )

        execution.status = target_status.value
        execution.authorized_by = authorized_subject
        execution.authorized_at = current_time
        execution.authorization_policy_version = config.policy_version

        await db.commit()
        await db.refresh(execution)

        return execution

    except Exception:
        await db.rollback()
        raise

