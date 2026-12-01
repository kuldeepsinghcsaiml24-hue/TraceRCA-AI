import asyncio

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from backend.app.api.dependencies import remediation_auth as auth
from backend.app.core.remediation_principal import (
    APPROVAL_PERMISSION,
    EXECUTION_PERMISSION,
    READ_PERMISSION,
    ROLLBACK_PERMISSION,
    OperatorAuthorizationError,
    OperatorConfigurationError,
)
from backend.app.core.supabase_auth import (
    AuthConfigurationError,
    AuthVerificationUnavailableError,
    InvalidAccessTokenError,
)
from backend.app.telemetry.remediation_approval_auth import ApprovalPrincipal


def run(coro):
    return asyncio.run(coro)


def credentials(token="test-token"):
    return HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=token,
    )


def test_missing_bearer_credentials_return_401():
    with pytest.raises(HTTPException) as exc:
        run(auth.get_remediation_principal(None))

    assert exc.value.status_code == 401
    assert exc.value.headers["WWW-Authenticate"] == "Bearer"


def test_invalid_token_returns_401(monkeypatch):
    async def reject_token(*args, **kwargs):
        raise InvalidAccessTokenError("invalid token")

    monkeypatch.setattr(auth, "run_in_threadpool", reject_token)

    with pytest.raises(HTTPException) as exc:
        run(auth.get_remediation_principal(credentials()))

    assert exc.value.status_code == 401
    assert exc.value.headers["WWW-Authenticate"] == "Bearer"


def test_non_operator_identity_returns_403(monkeypatch):
    async def verify_token(*args, **kwargs):
        return object()

    def reject_operator(identity):
        raise OperatorAuthorizationError("not allowlisted")

    monkeypatch.setattr(auth, "run_in_threadpool", verify_token)
    monkeypatch.setattr(auth, "build_remediation_principal", reject_operator)

    with pytest.raises(HTTPException) as exc:
        run(auth.get_remediation_principal(credentials()))

    assert exc.value.status_code == 403


@pytest.mark.parametrize(
    "error",
    [
        AuthConfigurationError("missing auth configuration"),
        AuthVerificationUnavailableError("JWKS unavailable"),
        OperatorConfigurationError("invalid operator configuration"),
    ],
)
def test_authentication_unavailability_returns_503(monkeypatch, error):
    async def unavailable(*args, **kwargs):
        if isinstance(error, (AuthConfigurationError, AuthVerificationUnavailableError)):
            raise error
        return object()

    def fail_principal(identity):
        raise error

    monkeypatch.setattr(auth, "run_in_threadpool", unavailable)
    monkeypatch.setattr(auth, "build_remediation_principal", fail_principal)

    with pytest.raises(HTTPException) as exc:
        run(auth.get_remediation_principal(credentials()))

    assert exc.value.status_code == 503


@pytest.mark.parametrize(
    ("required", "granted", "allowed"),
    [
        (APPROVAL_PERMISSION, APPROVAL_PERMISSION, True),
        (EXECUTION_PERMISSION, EXECUTION_PERMISSION, True),
        (ROLLBACK_PERMISSION, ROLLBACK_PERMISSION, True),
        (READ_PERMISSION, READ_PERMISSION, True),
        (APPROVAL_PERMISSION, EXECUTION_PERMISSION, False),
        (EXECUTION_PERMISSION, APPROVAL_PERMISSION, False),
        (ROLLBACK_PERMISSION, EXECUTION_PERMISSION, False),
        (EXECUTION_PERMISSION, READ_PERMISSION, False),
        (READ_PERMISSION, APPROVAL_PERMISSION, False),
    ],
)
def test_permission_boundary_rejects_unrelated_permissions(
    required, granted, allowed
):
    principal = ApprovalPrincipal(
        subject="trusted-test-operator",
        permissions=frozenset({granted}),
    )

    if allowed:
        assert auth._require_permission(principal, required) is principal
    else:
        with pytest.raises(HTTPException) as exc:
            auth._require_permission(principal, required)

        assert exc.value.status_code == 403


def test_client_supplied_identity_dictionary_is_not_a_trusted_principal():
    with pytest.raises(AttributeError):
        auth._require_permission(
            {"subject": "attacker", "permissions": [EXECUTION_PERMISSION]},
            EXECUTION_PERMISSION,
        )
