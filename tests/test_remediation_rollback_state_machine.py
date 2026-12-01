import pytest

from backend.app.telemetry.remediation_rollback_state_machine import (
    RollbackStatus,
    RollbackTransitionError,
    validate_rollback_transition,
)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("PENDING", "AUTHORIZED"),
        ("PENDING", "CANCELLED"),
        ("AUTHORIZED", "RUNNING"),
        ("AUTHORIZED", "CANCELLED"),
        ("RUNNING", "SUCCEEDED"),
        ("RUNNING", "FAILED"),
    ],
)
def test_allowed_rollback_transitions(current, target):
    result = validate_rollback_transition(current, target)
    assert result == RollbackStatus(target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("PENDING", "RUNNING"),
        ("PENDING", "SUCCEEDED"),
        ("AUTHORIZED", "SUCCEEDED"),
        ("AUTHORIZED", "FAILED"),
        ("RUNNING", "CANCELLED"),
        ("SUCCEEDED", "FAILED"),
        ("FAILED", "RUNNING"),
        ("CANCELLED", "AUTHORIZED"),
    ],
)
def test_invalid_rollback_transitions_are_rejected(current, target):
    with pytest.raises(RollbackTransitionError):
        validate_rollback_transition(current, target)


@pytest.mark.parametrize(
    "terminal_status",
    ["SUCCEEDED", "FAILED", "CANCELLED"],
)
def test_terminal_states_cannot_transition(terminal_status):
    with pytest.raises(RollbackTransitionError):
        validate_rollback_transition(terminal_status, "PENDING")


def test_unknown_current_status_is_rejected():
    with pytest.raises(RollbackTransitionError, match="Unknown rollback lifecycle status"):
        validate_rollback_transition("UNKNOWN", "PENDING")


def test_unknown_target_status_is_rejected():
    with pytest.raises(RollbackTransitionError, match="Unknown rollback lifecycle status"):
        validate_rollback_transition("PENDING", "UNKNOWN")


def test_transition_returns_enum_value():
    result = validate_rollback_transition("PENDING", "AUTHORIZED")
    assert isinstance(result, RollbackStatus)
    assert result is RollbackStatus.AUTHORIZED
