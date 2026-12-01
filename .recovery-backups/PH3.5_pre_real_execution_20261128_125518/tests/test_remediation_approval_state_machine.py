from datetime import datetime, timedelta, timezone

import pytest

from backend.app.telemetry.remediation_approval_state_machine import (
    ApprovalStatus,
    ApprovalTransitionError,
    resolve_approval_transition,
)


@pytest.fixture
def current_time():
    return datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def future_expiry(current_time):
    return current_time + timedelta(minutes=30)


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        ("APPROVE", ApprovalStatus.APPROVED),
        ("REJECT", ApprovalStatus.REJECTED),
        ("CANCEL", ApprovalStatus.CANCELLED),
    ],
)
def test_pending_request_allows_valid_transitions(
    action,
    expected,
    current_time,
    future_expiry,
):
    result = resolve_approval_transition(
        current_status="PENDING",
        action=action,
        expires_at=future_expiry,
        now=current_time,
    )

    assert result == expected


def test_expired_pending_request_transitions_to_expired(
    current_time,
):
    expiry = current_time - timedelta(seconds=1)

    result = resolve_approval_transition(
        current_status="PENDING",
        action="APPROVE",
        expires_at=expiry,
        now=current_time,
    )

    assert result == ApprovalStatus.EXPIRED


def test_request_expires_at_exact_boundary(current_time):
    result = resolve_approval_transition(
        current_status="PENDING",
        action="APPROVE",
        expires_at=current_time,
        now=current_time,
    )

    assert result == ApprovalStatus.EXPIRED


@pytest.mark.parametrize(
    "terminal_status",
    ["APPROVED", "REJECTED", "EXPIRED", "CANCELLED"],
)
def test_terminal_states_reject_further_transitions(
    terminal_status,
    current_time,
    future_expiry,
):
    with pytest.raises(ApprovalTransitionError, match="terminal state"):
        resolve_approval_transition(
            current_status=terminal_status,
            action="APPROVE",
            expires_at=future_expiry,
            now=current_time,
        )


def test_unknown_status_is_rejected(current_time, future_expiry):
    with pytest.raises(ApprovalTransitionError, match="Unknown approval status"):
        resolve_approval_transition(
            current_status="UNKNOWN",
            action="APPROVE",
            expires_at=future_expiry,
            now=current_time,
        )


def test_unknown_action_is_rejected(current_time, future_expiry):
    with pytest.raises(ApprovalTransitionError, match="Unsupported approval action"):
        resolve_approval_transition(
            current_status="PENDING",
            action="DELETE",
            expires_at=future_expiry,
            now=current_time,
        )


def test_naive_current_time_is_rejected(future_expiry):
    with pytest.raises(ApprovalTransitionError, match="Current time must be timezone-aware"):
        resolve_approval_transition(
            current_status="PENDING",
            action="APPROVE",
            expires_at=future_expiry,
            now=datetime(2026, 11, 24, 10, 0),
        )


def test_naive_expiration_time_is_rejected(current_time):
    with pytest.raises(ApprovalTransitionError, match="expiration time must be timezone-aware"):
        resolve_approval_transition(
            current_status="PENDING",
            action="APPROVE",
            expires_at=datetime(2026, 11, 24, 10, 30),
            now=current_time,
        )
