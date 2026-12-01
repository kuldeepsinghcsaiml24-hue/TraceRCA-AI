import pytest

from backend.app.telemetry.remediation_execution_state_machine import (
    ExecutionStatus,
    ExecutionTransitionError,
    validate_execution_transition,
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
def test_valid_execution_transitions(current, target):
    result = validate_execution_transition(current, target)
    assert result == ExecutionStatus(target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("PENDING", "RUNNING"),
        ("PENDING", "SUCCEEDED"),
        ("AUTHORIZED", "SUCCEEDED"),
        ("AUTHORIZED", "FAILED"),
        ("RUNNING", "CANCELLED"),
        ("SUCCEEDED", "RUNNING"),
        ("SUCCEEDED", "FAILED"),
        ("FAILED", "RUNNING"),
        ("CANCELLED", "AUTHORIZED"),
    ],
)
def test_invalid_execution_transitions(current, target):
    with pytest.raises(ExecutionTransitionError):
        validate_execution_transition(current, target)


def test_unknown_current_status_is_rejected():
    with pytest.raises(ExecutionTransitionError):
        validate_execution_transition("UNKNOWN", "RUNNING")


def test_unknown_target_status_is_rejected():
    with pytest.raises(ExecutionTransitionError):
        validate_execution_transition("PENDING", "UNKNOWN")
