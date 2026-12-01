from enum import Enum


class ExecutionStatus(str, Enum):
    PENDING = "PENDING"
    AUTHORIZED = "AUTHORIZED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ExecutionTransitionError(ValueError):
    """Raised when an execution lifecycle transition is invalid."""


ALLOWED_EXECUTION_TRANSITIONS = {
    ExecutionStatus.PENDING: {
        ExecutionStatus.AUTHORIZED,
        ExecutionStatus.CANCELLED,
    },
    ExecutionStatus.AUTHORIZED: {
        ExecutionStatus.RUNNING,
        ExecutionStatus.CANCELLED,
    },
    ExecutionStatus.RUNNING: {
        ExecutionStatus.SUCCEEDED,
        ExecutionStatus.FAILED,
    },
    ExecutionStatus.SUCCEEDED: set(),
    ExecutionStatus.FAILED: set(),
    ExecutionStatus.CANCELLED: set(),
}


def validate_execution_transition(
    current_status: ExecutionStatus | str,
    target_status: ExecutionStatus | str,
) -> ExecutionStatus:
    """Validate a requested execution lifecycle transition."""

    try:
        current = ExecutionStatus(current_status)
        target = ExecutionStatus(target_status)
    except ValueError as exc:
        raise ExecutionTransitionError(
            "Unknown execution lifecycle status"
        ) from exc

    allowed = ALLOWED_EXECUTION_TRANSITIONS[current]

    if target not in allowed:
        raise ExecutionTransitionError(
            f"Invalid execution transition: "
            f"{current.value} -> {target.value}"
        )

    return target
