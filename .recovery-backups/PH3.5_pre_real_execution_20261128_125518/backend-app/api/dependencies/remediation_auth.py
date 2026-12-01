from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from starlette.concurrency import run_in_threadpool

from ...core.remediation_principal import (
    OperatorAuthorizationError,
    OperatorConfigurationError,
    build_remediation_principal,
)
from ...core.supabase_auth import (
    AuthConfigurationError,
    AuthVerificationUnavailableError,
    InvalidAccessTokenError,
    verify_supabase_access_token,
)
from ...telemetry.remediation_approval_auth import ApprovalPrincipal


_bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="SupabaseBearerAuth",
)


async def get_remediation_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> ApprovalPrincipal:
    """Authenticate a Supabase access token and build a trusted operator principal."""

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid Bearer access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        identity = await run_in_threadpool(
            verify_supabase_access_token,
            credentials.credentials,
        )
        return build_remediation_principal(identity)

    except InvalidAccessTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The access token is invalid or expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    except OperatorAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The authenticated identity is not authorized for remediation.",
        ) from exc

    except (
        AuthConfigurationError,
        AuthVerificationUnavailableError,
        OperatorConfigurationError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Trusted remediation authentication is currently unavailable.",
        ) from exc


def _require_permission(
    principal: ApprovalPrincipal,
    permission: str,
) -> ApprovalPrincipal:
    """Enforce a server-defined remediation permission."""
    if permission not in principal.permissions:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The authenticated principal lacks the required permission.",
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
