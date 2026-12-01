import pytest

from backend.app.telemetry.remediation_approval_auth import (
    APPROVAL_PERMISSION,
    ApprovalAuthorizationError,
    ApprovalPrincipal,
    authorize_approval_decision,
)


def test_authorized_approver_is_accepted():
    principal = ApprovalPrincipal(
        subject="user-123",
        permissions=frozenset({APPROVAL_PERMISSION}),
    )

    assert authorize_approval_decision(principal) == "user-123"


def test_missing_principal_is_rejected():
    with pytest.raises(ApprovalAuthorizationError, match="identity is required"):
        authorize_approval_decision(None)


def test_untrusted_identity_object_is_rejected():
    with pytest.raises(ApprovalAuthorizationError, match="Untrusted"):
        authorize_approval_decision({"subject": "user-123"})


def test_empty_subject_is_rejected():
    principal = ApprovalPrincipal(
        subject=" ",
        permissions=frozenset({APPROVAL_PERMISSION}),
    )

    with pytest.raises(ApprovalAuthorizationError, match="cannot be empty"):
        authorize_approval_decision(principal)


def test_missing_approval_permission_is_rejected():
    principal = ApprovalPrincipal(
        subject="user-123",
        permissions=frozenset({"dashboard:read"}),
    )

    with pytest.raises(ApprovalAuthorizationError, match="lacks"):
        authorize_approval_decision(principal)


def test_unrelated_permissions_do_not_grant_approval():
    principal = ApprovalPrincipal(
        subject="user-123",
        permissions=frozenset({
            "dashboard:read",
            "remediation:read",
        }),
    )

    with pytest.raises(ApprovalAuthorizationError):
        authorize_approval_decision(principal)


def test_subject_is_normalized():
    principal = ApprovalPrincipal(
        subject="  user-123  ",
        permissions=frozenset({APPROVAL_PERMISSION}),
    )

    assert authorize_approval_decision(principal) == "user-123"
