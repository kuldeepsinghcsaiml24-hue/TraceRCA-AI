from dataclasses import dataclass


APPROVAL_PERMISSION = "remediation:approve"
EXECUTION_PERMISSION = "remediation:execute"


class ApprovalAuthorizationError(PermissionError):
    """Raised when an identity cannot approve remediation."""


class ExecutionAuthorizationError(PermissionError):
    """Raised when an identity cannot authorize remediation execution."""


@dataclass(frozen=True)
class ApprovalPrincipal:
    """
    Authenticated identity supplied by a trusted authentication provider.

    This object must be constructed by the authentication integration,
    never from client-controlled request fields.
    """

    subject: str
    permissions: frozenset[str]


def _validate_principal(principal, permission: str, error_type, role: str) -> str:
    """Validate a trusted principal and return its verified subject."""

    if principal is None:
        raise error_type(
            f"Authenticated {role} identity is required"
        )

    if not isinstance(principal, ApprovalPrincipal):
        raise error_type(
            f"Untrusted {role} identity"
        )

    subject = principal.subject.strip()

    if not subject:
        raise error_type(
            f"Authenticated {role} subject cannot be empty"
        )

    if permission not in principal.permissions:
        raise error_type(
            f"{role.capitalize()} lacks required permission: {permission}"
        )

    return subject


def authorize_approval_decision(
    principal: ApprovalPrincipal | None,
) -> str:
    """
    Validate that a trusted authenticated principal can approve remediation.

    Returns the verified subject for audit and decision recording.
    """

    return _validate_principal(
        principal,
        APPROVAL_PERMISSION,
        ApprovalAuthorizationError,
        "approver",
    )


def authorize_execution(
    principal: ApprovalPrincipal | None,
) -> str:
    """
    Validate that a trusted authenticated principal can authorize execution.

    Approval permission alone is insufficient.
    Returns the verified subject for execution audit recording.
    """

    return _validate_principal(
        principal,
        EXECUTION_PERMISSION,
        ExecutionAuthorizationError,
        "execution authorizer",
    )
