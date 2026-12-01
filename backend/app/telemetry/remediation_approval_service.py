from datetime import datetime, timezone

from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.telemetry.remediation_approval_auth import (
    ApprovalPrincipal,
    authorize_approval_decision,
)
from backend.app.telemetry.remediation_approval_state_machine import (
    ApprovalStatus,
    resolve_approval_transition,
)


def apply_approval_transition(
    approval: RemediationApprovalRequest,
    action: str,
    principal: ApprovalPrincipal,
    reason: str | None = None,
    now: datetime | None = None,
) -> RemediationApprovalRequest:
    """
    Apply an authorized human decision to an approval ORM record.

    The caller owns database transaction management.
    Human approval never authorizes remediation execution.
    """

    approver_subject = authorize_approval_decision(principal)

    if len(approver_subject) > 255:
        raise ValueError("Approver identity cannot exceed 255 characters")

    if reason is not None and len(reason) > 2000:
        raise ValueError("Decision reason cannot exceed 2000 characters")

    current_time = now or datetime.now(timezone.utc)

    next_status = resolve_approval_transition(
        current_status=approval.status,
        action=action,
        expires_at=approval.expires_at,
        now=current_time,
    )

    approval.status = next_status.value
    approval.decided_at = current_time

    if next_status == ApprovalStatus.EXPIRED:
        approval.approver_subject = None
        approval.decision_reason = None
    else:
        approval.approver_subject = approver_subject
        approval.decision_reason = reason.strip() if reason else None

    approval.execution_authorized = False
    approval.execution_status = "NOT_EXECUTED"

    return approval
