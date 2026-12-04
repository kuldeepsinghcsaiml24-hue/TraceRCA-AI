import hashlib
import hmac
import re
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from ...core.config import get_settings
from ...telemetry.remediation_approval_auth import ApprovalPrincipal


LOCAL_OPERATOR_PERMISSIONS = frozenset({
    "remediation:approve",
    "remediation:execute",
    "remediation:rollback",
    "remediation:read",
})

_bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="LocalBearerAuth",
)


def _unauthorized():
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="A valid local Bearer token is required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_remediation_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        _bearer_scheme
    ),
) -> ApprovalPrincipal:
    """Authenticate a locally configured remediation operator."""

    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
    ):
        raise _unauthorized()

    config = get_settings()
    expected_hash = config.local_remediation_token_sha256

    try:
        subject = str(
            UUID(config.local_remediation_operator_id)
        )
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(
            status_code=503,
            detail="Local operator authentication is not configured.",
        )

    if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
        raise HTTPException(
            status_code=503,
            detail="Local authentication token is not configured.",
        )

    token = credentials.credentials

    if not re.fullmatch(r"[0-9a-f]{64}", token):
        raise _unauthorized()

    supplied_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

    if not hmac.compare_digest(supplied_hash, expected_hash):
        raise _unauthorized()

    return ApprovalPrincipal(
        subject=subject,
        permissions=LOCAL_OPERATOR_PERMISSIONS,
    )


def _require_permission(
    principal: ApprovalPrincipal,
    permission: str,
) -> ApprovalPrincipal:

    if permission not in principal.permissions:
        raise HTTPException(
            status_code=403,
            detail="Required remediation permission is missing.",
        )

    return principal


async def require_approval_principal(
    principal: ApprovalPrincipal = Depends(get_remediation_principal),
) -> ApprovalPrincipal:
    return _require_permission(principal, "remediation:approve")


async def require_execution_principal(
    principal: ApprovalPrincipal = Depends(get_remediation_principal),
) -> ApprovalPrincipal:
    return _require_permission(principal, "remediation:execute")


async def require_rollback_principal(
    principal: ApprovalPrincipal = Depends(get_remediation_principal),
) -> ApprovalPrincipal:
    return _require_permission(principal, "remediation:rollback")


async def require_read_principal(
    principal: ApprovalPrincipal = Depends(get_remediation_principal),
) -> ApprovalPrincipal:
    return _require_permission(principal, "remediation:read")