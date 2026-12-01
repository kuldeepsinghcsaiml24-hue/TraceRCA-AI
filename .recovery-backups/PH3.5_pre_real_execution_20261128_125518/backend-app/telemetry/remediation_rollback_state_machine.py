from enum import Enum


class RollbackStatus(str, Enum):
    PENDING = "PENDING"
    AUTHORIZED = "AUTHORIZED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class RollbackTransitionError(ValueError):
    """Raised when a rollback lifecycle transition is invalid."""


ALLOWED_ROLLBACK_TRANSITIONS = {
    RollbackStatus.PENDING: {
        RollbackStatus.AUTHORIZED,
        RollbackStatus.CANCELLED,
    },
    RollbackStatus.AUTHORIZED: {
        RollbackStatus.RUNNING,
        RollbackStatus.CANCELLED,
    },
    RollbackStatus.RUNNING: {
        RollbackStatus.SUCCEEDED,
        RollbackStatus.FAILED,
    },
    RollbackStatus.SUCCEEDED: set(),
    RollbackStatus.FAILED: set(),
    RollbackStatus.CANCELLED: set(),
}


def validate_rollback_transition(
    current_status: RollbackStatus | str,
    target_status: RollbackStatus | str,
) -> RollbackStatus:
    """Validate a requested rollback lifecycle transition."""

    try:
        current = RollbackStatus(current_status)
        target = RollbackStatus(target_status)
    except ValueError as exc:
        raise RollbackTransitionError(
            "Unknown rollback lifecycle status"
        ) from exc

    allowed = ALLOWED_ROLLBACK_TRANSITIONS[current]

    if target not in allowed:
        raise RollbackTransitionError(
            f"Invalid rollback transition: "
            f"{current.value} -> {target.value}"
        )

    return target
