from datetime import datetime, timezone

from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.telemetry.remediation_approval_state_machine import (
    ApprovalStatus,
    ApprovalTransitionError,
)


def expire_approval_request(
    approval: RemediationApprovalRequest,
    now: datetime | None = None,
) -> RemediationApprovalRequest:
    """
    Expire a pending approval request once its deadline is reached.

    This is a system-driven transition, not a human approval decision.
    The caller owns database transaction management.
    """

    current_time = now or datetime.now(timezone.utc)

    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ApprovalTransitionError(
            "Current time must be timezone-aware"
        )

    if (
        approval.expires_at.tzinfo is None
        or approval.expires_at.utcoffset() is None
    ):
        raise ApprovalTransitionError(
            "Approval expiration time must be timezone-aware"
        )

    try:
        current_status = ApprovalStatus(approval.status)
    except ValueError as exc:
        raise ApprovalTransitionError(
            f"Unknown approval status: {approval.status}"
        ) from exc

    if current_status != ApprovalStatus.PENDING:
        return approval

    if current_time < approval.expires_at:
        return approval

    approval.status = ApprovalStatus.EXPIRED.value
    approval.decided_at = current_time
    approval.approver_subject = None
    approval.decision_reason = None

    approval.execution_authorized = False
    approval.execution_status = "NOT_EXECUTED"

    return approval
