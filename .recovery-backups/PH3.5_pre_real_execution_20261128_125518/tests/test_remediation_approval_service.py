from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.telemetry.remediation_approval_auth import (
    APPROVAL_PERMISSION,
    ApprovalAuthorizationError,
    ApprovalPrincipal,
)
from backend.app.telemetry.remediation_approval_service import (
    apply_approval_transition,
)
from backend.app.telemetry.remediation_approval_state_machine import (
    ApprovalTransitionError,
)


@pytest.fixture
def current_time():
    return datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def approval_request(current_time):
    return RemediationApprovalRequest(
        approval_id=uuid4(),
        incident_id=uuid4(),
        recommendation_id=uuid4(),
        validation_id=uuid4(),
        policy_version="1.0",
        status="PENDING",
        requested_at=current_time,
        expires_at=current_time + timedelta(minutes=30),
        execution_authorized=False,
        execution_status="NOT_EXECUTED",
    )


@pytest.fixture
def authorized_principal():
    return ApprovalPrincipal(
        subject="user-123",
        permissions=frozenset({APPROVAL_PERMISSION}),
    )


@pytest.mark.parametrize(
    ("action", "expected_status"),
    [
        ("APPROVE", "APPROVED"),
        ("REJECT", "REJECTED"),
        ("CANCEL", "CANCELLED"),
    ],
)
def test_apply_valid_transition(
    approval_request,
    current_time,
    authorized_principal,
    action,
    expected_status,
):
    result = apply_approval_transition(
        approval=approval_request,
        action=action,
        principal=authorized_principal,
        reason="Reviewed the remediation recommendation",
        now=current_time,
    )

    assert result.status == expected_status
    assert result.approver_subject == "user-123"
    assert result.decided_at == current_time
    assert result.decision_reason == "Reviewed the remediation recommendation"


def test_approval_never_authorizes_execution(
    approval_request,
    current_time,
    authorized_principal,
):
    result = apply_approval_transition(
        approval=approval_request,
        action="APPROVE",
        principal=authorized_principal,
        now=current_time,
    )

    assert result.execution_authorized is False
    assert result.execution_status == "NOT_EXECUTED"


def test_expired_request_is_not_approved(
    approval_request,
    current_time,
    authorized_principal,
):
    approval_request.expires_at = current_time

    result = apply_approval_transition(
        approval=approval_request,
        action="APPROVE",
        principal=authorized_principal,
        now=current_time,
    )

    assert result.status == "EXPIRED"
    assert result.approver_subject is None
    assert result.execution_authorized is False
    assert result.execution_status == "NOT_EXECUTED"


def test_missing_principal_is_rejected(
    approval_request,
    current_time,
):
    with pytest.raises(ApprovalAuthorizationError):
        apply_approval_transition(
            approval=approval_request,
            action="APPROVE",
            principal=None,
            now=current_time,
        )


def test_principal_without_permission_is_rejected(
    approval_request,
    current_time,
):
    principal = ApprovalPrincipal(
        subject="user-123",
        permissions=frozenset({"dashboard:read"}),
    )

    with pytest.raises(ApprovalAuthorizationError, match="lacks"):
        apply_approval_transition(
            approval=approval_request,
            action="APPROVE",
            principal=principal,
            now=current_time,
        )


def test_oversized_reason_is_rejected(
    approval_request,
    current_time,
    authorized_principal,
):
    with pytest.raises(ValueError, match="2000 characters"):
        apply_approval_transition(
            approval=approval_request,
            action="APPROVE",
            principal=authorized_principal,
            reason="x" * 2001,
            now=current_time,
        )


def test_terminal_request_cannot_be_decided_twice(
    approval_request,
    current_time,
    authorized_principal,
):
    apply_approval_transition(
        approval=approval_request,
        action="APPROVE",
        principal=authorized_principal,
        now=current_time,
    )

    with pytest.raises(ApprovalTransitionError, match="terminal state"):
        apply_approval_transition(
            approval=approval_request,
            action="REJECT",
            principal=authorized_principal,
            now=current_time,
        )


def test_invalid_action_is_rejected(
    approval_request,
    current_time,
    authorized_principal,
):
    with pytest.raises(ApprovalTransitionError, match="Unsupported approval action"):
        apply_approval_transition(
            approval=approval_request,
            action="DELETE",
            principal=authorized_principal,
            now=current_time,
        )
