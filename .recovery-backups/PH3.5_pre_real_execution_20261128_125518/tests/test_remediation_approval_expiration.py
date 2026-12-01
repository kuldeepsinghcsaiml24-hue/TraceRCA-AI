from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from backend.app.telemetry.remediation_approval_expiration import (
    expire_approval_request,
)
from backend.app.telemetry.remediation_approval_state_machine import (
    ApprovalTransitionError,
)


@pytest.fixture
def pending_approval():
    now = datetime.now(timezone.utc)

    return SimpleNamespace(
        status="PENDING",
        expires_at=now + timedelta(minutes=30),
        decided_at=None,
        approver_subject=None,
        decision_reason=None,
        execution_authorized=False,
        execution_status="NOT_EXECUTED",
    )


def test_pending_request_does_not_expire_before_deadline(pending_approval):
    now = pending_approval.expires_at - timedelta(seconds=1)

    result = expire_approval_request(pending_approval, now)

    assert result.status == "PENDING"
    assert result.decided_at is None


def test_request_expires_at_exact_deadline(pending_approval):
    now = pending_approval.expires_at

    result = expire_approval_request(pending_approval, now)

    assert result.status == "EXPIRED"
    assert result.decided_at == now


def test_request_expires_after_deadline(pending_approval):
    now = pending_approval.expires_at + timedelta(seconds=10)

    result = expire_approval_request(pending_approval, now)

    assert result.status == "EXPIRED"
    assert result.decided_at == now


def test_expiration_clears_human_decision_fields(pending_approval):
    pending_approval.approver_subject = "unexpected-user"
    pending_approval.decision_reason = "unexpected reason"

    now = pending_approval.expires_at

    result = expire_approval_request(pending_approval, now)

    assert result.status == "EXPIRED"
    assert result.approver_subject is None
    assert result.decision_reason is None


def test_expiration_never_authorizes_execution(pending_approval):
    pending_approval.execution_authorized = False
    pending_approval.execution_status = "NOT_EXECUTED"

    result = expire_approval_request(
        pending_approval,
        pending_approval.expires_at,
    )

    assert result.execution_authorized is False
    assert result.execution_status == "NOT_EXECUTED"


@pytest.mark.parametrize(
    "status",
    ["APPROVED", "REJECTED", "EXPIRED", "CANCELLED"],
)
def test_terminal_request_is_not_modified(pending_approval, status):
    pending_approval.status = status
    original_decided_at = datetime.now(timezone.utc)
    pending_approval.decided_at = original_decided_at

    result = expire_approval_request(
        pending_approval,
        pending_approval.expires_at + timedelta(minutes=5),
    )

    assert result.status == status
    assert result.decided_at == original_decided_at


def test_naive_current_time_is_rejected(pending_approval):
    with pytest.raises(
        ApprovalTransitionError,
        match="timezone-aware",
    ):
        expire_approval_request(
            pending_approval,
            datetime.now(),
        )


def test_naive_expiration_time_is_rejected(pending_approval):
    pending_approval.expires_at = datetime.now()

    with pytest.raises(
        ApprovalTransitionError,
        match="timezone-aware",
    ):
        expire_approval_request(
            pending_approval,
            datetime.now(timezone.utc),
        )
