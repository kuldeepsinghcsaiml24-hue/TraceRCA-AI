from datetime import datetime, timezone
from enum import Enum


class ApprovalStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class ApprovalAction(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    CANCEL = "CANCEL"


class ApprovalTransitionError(ValueError):
    """Raised when an approval state transition is invalid."""


TERMINAL_STATES = {
    ApprovalStatus.APPROVED,
    ApprovalStatus.REJECTED,
    ApprovalStatus.EXPIRED,
    ApprovalStatus.CANCELLED,
}

ACTION_TRANSITIONS = {
    ApprovalAction.APPROVE: ApprovalStatus.APPROVED,
    ApprovalAction.REJECT: ApprovalStatus.REJECTED,
    ApprovalAction.CANCEL: ApprovalStatus.CANCELLED,
}


def resolve_approval_transition(
    current_status: str,
    action: str,
    expires_at: datetime,
    now: datetime | None = None,
) -> ApprovalStatus:
    """
    Resolve a requested approval transition without modifying persistence.

    Only PENDING requests can transition.
    Expired pending requests transition to EXPIRED.
    Terminal states cannot transition again.
    """

    try:
        status = ApprovalStatus(current_status)
    except ValueError as exc:
        raise ApprovalTransitionError(
            f"Unknown approval status: {current_status}"
        ) from exc

    try:
        requested_action = ApprovalAction(action)
    except ValueError as exc:
        raise ApprovalTransitionError(
            f"Unsupported approval action: {action}"
        ) from exc

    if status in TERMINAL_STATES:
        raise ApprovalTransitionError(
            f"Approval request is already in terminal state: {status.value}"
        )

    if status != ApprovalStatus.PENDING:
        raise ApprovalTransitionError(
            f"Cannot transition from status: {status.value}"
        )

    current_time = now or datetime.now(timezone.utc)

    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ApprovalTransitionError(
            "Current time must be timezone-aware"
        )

    if expires_at.tzinfo is None or expires_at.utcoffset() is None:
        raise ApprovalTransitionError(
            "Approval expiration time must be timezone-aware"
        )

    if current_time >= expires_at:
        return ApprovalStatus.EXPIRED

    return ACTION_TRANSITIONS[requested_action]
