
import hashlib
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from backend.app.api.dependencies import remediation_auth as auth
from backend.app.telemetry.remediation_approval_auth import ApprovalPrincipal


TOKEN = "a" * 64
OPERATOR_ID = "2b885bc5-5392-4b59-a658-fe5d808fc351"


@pytest.fixture
def config(monkeypatch):
    settings = SimpleNamespace(
        local_remediation_operator_id=OPERATOR_ID,
        local_remediation_token_sha256=hashlib.sha256(
            TOKEN.encode()
        ).hexdigest(),
    )

    monkeypatch.setattr(
        auth, "get_settings", lambda: settings
    )
    return settings


def credentials(token=TOKEN):
    return HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=token,
    )


@pytest.mark.asyncio
async def test_missing_token_returns_401(config):
    with pytest.raises(HTTPException) as exc:
        await auth.get_remediation_principal(None)

    assert exc.value.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("token", ["b" * 64, "invalid", ""])
async def test_invalid_token_returns_401(config, token):
    with pytest.raises(HTTPException) as exc:
        await auth.get_remediation_principal(credentials(token))

    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_valid_token_returns_operator(config):
    principal = await auth.get_remediation_principal(
        credentials()
    )

    assert principal.subject == OPERATOR_ID

    assert principal.permissions == frozenset({
        "remediation:approve",
        "remediation:execute",
        "remediation:rollback",
        "remediation:read",
    })


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [
    ("local_remediation_operator_id", ""),
    ("local_remediation_operator_id", "invalid"),
    ("local_remediation_token_sha256", ""),
    ("local_remediation_token_sha256", "invalid"),
])
async def test_invalid_configuration_returns_503(
    config, field, value
):
    setattr(config, field, value)

    with pytest.raises(HTTPException) as exc:
        await auth.get_remediation_principal(credentials())

    assert exc.value.status_code == 503


@pytest.mark.asyncio
@pytest.mark.parametrize("dependency,permission", [
    (auth.require_approval_principal, "remediation:approve"),
    (auth.require_execution_principal, "remediation:execute"),
    (auth.require_rollback_principal, "remediation:rollback"),
    (auth.require_read_principal, "remediation:read"),
])
async def test_permission_enforcement(dependency, permission):
    denied = ApprovalPrincipal(
        subject=OPERATOR_ID,
        permissions=frozenset(),
    )

    with pytest.raises(HTTPException) as exc:
        await dependency(denied)

    assert exc.value.status_code == 403

    allowed = ApprovalPrincipal(
        subject=OPERATOR_ID,
        permissions=frozenset({permission}),
    )

    assert await dependency(allowed) == allowed
