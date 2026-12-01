from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.core.supabase_auth import VerifiedSupabaseIdentity
from backend.app.core.remediation_principal import (
    APPROVAL_PERMISSION,
    EXECUTION_PERMISSION,
    READ_PERMISSION,
    ROLLBACK_PERMISSION,
    OperatorAuthorizationError,
    OperatorConfigurationError,
    build_remediation_principal,
)


def make_identity(subject):
    return VerifiedSupabaseIdentity(
        subject=subject,
        issuer="https://example.supabase.co/auth/v1",
        audience="authenticated",
        expires_at=2000000000,
    )


def make_config(operator_ids):
    return SimpleNamespace(
        supabase_remediation_operator_ids=operator_ids
    )


def test_allowlisted_identity_receives_server_defined_permissions():
    operator_id = str(uuid4())

    principal = build_remediation_principal(
        make_identity(operator_id),
        config=make_config(operator_id),
    )

    assert principal.subject == operator_id
    assert principal.permissions == frozenset({
        APPROVAL_PERMISSION,
        EXECUTION_PERMISSION,
        ROLLBACK_PERMISSION,
        READ_PERMISSION,
    })


def test_non_allowlisted_identity_is_rejected():
    allowed_id = str(uuid4())
    other_id = str(uuid4())

    with pytest.raises(OperatorAuthorizationError, match="not an authorized"):
        build_remediation_principal(
            make_identity(other_id),
            config=make_config(allowed_id),
        )


@pytest.mark.parametrize("operator_ids", [None, "", "   "])
def test_missing_or_empty_allowlist_fails_closed(operator_ids):
    with pytest.raises(OperatorConfigurationError):
        build_remediation_principal(
            make_identity(str(uuid4())),
            config=make_config(operator_ids),
        )


def test_malformed_allowlist_fails_closed():
    with pytest.raises(OperatorConfigurationError, match="invalid UUID"):
        build_remediation_principal(
            make_identity(str(uuid4())),
            config=make_config("not-a-valid-uuid"),
        )


def test_empty_entries_in_allowlist_are_ignored():
    operator_id = str(uuid4())

    principal = build_remediation_principal(
        make_identity(operator_id),
        config=make_config(f" , {operator_id}, "),
    )

    assert principal.subject == operator_id


def test_multiple_allowlisted_operators_are_supported():
    first_id = str(uuid4())
    second_id = str(uuid4())

    principal = build_remediation_principal(
        make_identity(second_id),
        config=make_config(f"{first_id},{second_id}"),
    )

    assert principal.subject == second_id


def test_unverified_identity_object_is_rejected():
    with pytest.raises(OperatorAuthorizationError):
        build_remediation_principal(
            {"subject": str(uuid4())},
            config=make_config(str(uuid4())),
        )


def test_invalid_verified_subject_is_rejected():
    with pytest.raises(OperatorAuthorizationError, match="invalid subject"):
        build_remediation_principal(
            make_identity("not-a-uuid"),
            config=make_config(str(uuid4())),
        )


def test_permissions_are_immutable():
    operator_id = str(uuid4())

    principal = build_remediation_principal(
        make_identity(operator_id),
        config=make_config(operator_id),
    )

    assert isinstance(principal.permissions, frozenset)
    with pytest.raises(AttributeError):
        principal.permissions.add("admin")
