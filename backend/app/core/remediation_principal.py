from uuid import UUID

from backend.app.core.config import settings
from backend.app.core.supabase_auth import VerifiedSupabaseIdentity
from backend.app.telemetry.remediation_approval_auth import (
    APPROVAL_PERMISSION,
    EXECUTION_PERMISSION,
    ApprovalPrincipal,
)
from backend.app.telemetry.remediation_rollback_authorization import (
    ROLLBACK_PERMISSION,
)

READ_PERMISSION = "remediation:read"

REMEDIATION_OPERATOR_PERMISSIONS = frozenset({
    APPROVAL_PERMISSION,
    EXECUTION_PERMISSION,
    ROLLBACK_PERMISSION,
    READ_PERMISSION,
})


class OperatorConfigurationError(RuntimeError):
    """The trusted remediation operator allowlist is unavailable or invalid."""


class OperatorAuthorizationError(PermissionError):
    """The verified identity is not an authorized remediation operator."""


def build_remediation_principal(
    identity: VerifiedSupabaseIdentity,
    *,
    config=None,
) -> ApprovalPrincipal:
    """Build a trusted internal principal from a verified allowlisted identity."""

    config = config or settings
    configured_ids = config.supabase_remediation_operator_ids

    if not isinstance(configured_ids, str) or not configured_ids.strip():
        raise OperatorConfigurationError(
            "Remediation operator allowlist is not configured"
        )

    try:
        allowed_subjects = {
            str(UUID(item.strip()))
            for item in configured_ids.split(",")
            if item.strip()
        }
    except (ValueError, AttributeError) as exc:
        raise OperatorConfigurationError(
            "Remediation operator allowlist contains an invalid UUID"
        ) from exc

    if not allowed_subjects:
        raise OperatorConfigurationError(
            "Remediation operator allowlist contains no operator IDs"
        )

    if not isinstance(identity, VerifiedSupabaseIdentity):
        raise OperatorAuthorizationError(
            "A verified Supabase identity is required"
        )

    try:
        subject = str(UUID(identity.subject))
    except (ValueError, TypeError, AttributeError) as exc:
        raise OperatorAuthorizationError(
            "Verified identity has an invalid subject"
        ) from exc

    if subject not in allowed_subjects:
        raise OperatorAuthorizationError(
            "Authenticated identity is not an authorized remediation operator"
        )

    return ApprovalPrincipal(
        subject=subject,
        permissions=REMEDIATION_OPERATOR_PERMISSIONS,
    )
