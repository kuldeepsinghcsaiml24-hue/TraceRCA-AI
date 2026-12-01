import pytest

from backend.app.telemetry.remediation_approval_auth import (
    ApprovalPrincipal,
)
from backend.app.telemetry.remediation_rollback_authorization import (
    ROLLBACK_PERMISSION,
    RollbackAuthorizationError,
    authorize_rollback_principal,
)


def test_authorized_rollback_principal_is_accepted():
    principal = ApprovalPrincipal(
        subject="rollback-authorizer-123",
        permissions=frozenset({ROLLBACK_PERMISSION}),
    )

    assert authorize_rollback_principal(principal) == (
        "rollback-authorizer-123"
    )


def test_missing_principal_is_rejected():
    with pytest.raises(
        RollbackAuthorizationError,
        match="identity is required",
    ):
        authorize_rollback_principal(None)


def test_untrusted_identity_object_is_rejected():
    with pytest.raises(
        RollbackAuthorizationError,
        match="Untrusted",
    ):
        authorize_rollback_principal(
            {"subject": "rollback-authorizer-123"}
        )


def test_empty_subject_is_rejected():
    principal = ApprovalPrincipal(
        subject=" ",
        permissions=frozenset({ROLLBACK_PERMISSION}),
    )

    with pytest.raises(
        RollbackAuthorizationError,
        match="cannot be empty",
    ):
        authorize_rollback_principal(principal)


def test_missing_rollback_permission_is_rejected():
    principal = ApprovalPrincipal(
        subject="rollback-authorizer-123",
        permissions=frozenset({"dashboard:read"}),
    )

    with pytest.raises(
        RollbackAuthorizationError,
        match="lacks",
    ):
        authorize_rollback_principal(principal)


def test_execution_permission_does_not_grant_rollback_permission():
    principal = ApprovalPrincipal(
        subject="execution-only-user",
        permissions=frozenset({"remediation:execute"}),
    )

    with pytest.raises(RollbackAuthorizationError):
        authorize_rollback_principal(principal)


def test_approval_permission_does_not_grant_rollback_permission():
    principal = ApprovalPrincipal(
        subject="approval-only-user",
        permissions=frozenset({"remediation:approve"}),
    )

    with pytest.raises(RollbackAuthorizationError):
        authorize_rollback_principal(principal)


def test_subject_is_normalized():
    principal = ApprovalPrincipal(
        subject="  rollback-authorizer-123  ",
        permissions=frozenset({ROLLBACK_PERMISSION}),
    )

    assert authorize_rollback_principal(principal) == (
        "rollback-authorizer-123"
    )
