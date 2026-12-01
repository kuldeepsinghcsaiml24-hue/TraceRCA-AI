from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from backend.app.core import supabase_auth as auth


@pytest.fixture
def config():
    return SimpleNamespace(
        supabase_jwt_issuer="https://example.supabase.co/auth/v1",
        supabase_jwt_audience="authenticated",
        supabase_jwks_url="https://example.supabase.co/auth/v1/.well-known/jwks.json",
    )


@pytest.fixture
def signing_pair():
    private_key = ec.generate_private_key(ec.SECP256R1())
    return private_key, private_key.public_key()


@pytest.fixture
def make_token(signing_pair):
    private_key, _ = signing_pair

    def create(
        *,
        algorithm="ES256",
        issuer="https://example.supabase.co/auth/v1",
        audience="authenticated",
        subject=None,
        expires_delta=timedelta(minutes=10),
        include_exp=True,
        include_kid=True,
    ):
        now = datetime.now(timezone.utc)
        claims = {
            "iss": issuer,
            "aud": audience,
            "sub": subject or str(uuid4()),
            "iat": int(now.timestamp()),
        }
        if include_exp:
            claims["exp"] = int((now + expires_delta).timestamp())

        headers = {"kid": "test-key"} if include_kid else {}
        key = private_key if algorithm == "ES256" else "x" * 32

        return jwt.encode(
            claims,
            key,
            algorithm=algorithm,
            headers=headers,
        )

    return create


@pytest.fixture
def jwks_client(signing_pair):
    _, public_key = signing_pair
    client = MagicMock()
    client.get_signing_key_from_jwt.return_value = SimpleNamespace(
        key=public_key
    )
    return client


def test_valid_es256_token_returns_verified_identity(
    config, make_token, jwks_client
):
    subject = str(uuid4())
    token = make_token(subject=subject)

    result = auth.verify_supabase_access_token(
        token, config=config, jwks_client=jwks_client
    )

    assert result.subject == subject
    assert result.issuer == config.supabase_jwt_issuer
    assert result.audience == config.supabase_jwt_audience
    assert result.expires_at > int(datetime.now(timezone.utc).timestamp())


def test_rejects_unsupported_algorithm(config, make_token):
    token = make_token(algorithm="HS256")

    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token(
            token, config=config, jwks_client=MagicMock()
        )


def test_rejects_missing_kid(config, make_token):
    token = make_token(include_kid=False)

    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token(
            token, config=config, jwks_client=MagicMock()
        )


def test_rejects_expired_token(config, make_token, jwks_client):
    token = make_token(expires_delta=timedelta(seconds=-60))

    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token(
            token, config=config, jwks_client=jwks_client
        )


def test_rejects_wrong_issuer(config, make_token, jwks_client):
    token = make_token(issuer="https://attacker.example/auth/v1")

    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token(
            token, config=config, jwks_client=jwks_client
        )


def test_rejects_wrong_audience(config, make_token, jwks_client):
    token = make_token(audience="other-audience")

    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token(
            token, config=config, jwks_client=jwks_client
        )


def test_rejects_invalid_subject_uuid(config, make_token, jwks_client):
    token = make_token(subject="not-a-uuid")

    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token(
            token, config=config, jwks_client=jwks_client
        )


def test_requires_exp_claim(config, make_token, jwks_client):
    token = make_token(include_exp=False)

    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token(
            token, config=config, jwks_client=jwks_client
        )


def test_rejects_empty_token(config):
    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token("", config=config)


def test_rejects_malformed_token(config):
    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token("not.a.jwt", config=config)


def test_missing_configuration_fails_closed(make_token):
    config = SimpleNamespace(
        supabase_jwt_issuer=None,
        supabase_jwt_audience="authenticated",
        supabase_jwks_url=None,
    )

    with pytest.raises(auth.AuthConfigurationError):
        auth.verify_supabase_access_token(
            make_token(), config=config, jwks_client=MagicMock()
        )


def test_jwks_failure_reports_verification_unavailable(
    config, make_token
):
    client = MagicMock()
    client.get_signing_key_from_jwt.side_effect = jwt.PyJWKClientConnectionError(
        "JWKS unavailable"
    )

    with pytest.raises(auth.AuthVerificationUnavailableError):
        auth.verify_supabase_access_token(
            make_token(), config=config, jwks_client=client
        )


def test_wrong_signature_is_rejected(config, make_token):
    token = make_token()
    wrong_private_key = ec.generate_private_key(ec.SECP256R1())
    wrong_public_key = wrong_private_key.public_key()

    client = MagicMock()
    client.get_signing_key_from_jwt.return_value = SimpleNamespace(
        key=wrong_public_key
    )

    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token(
            token, config=config, jwks_client=client
        )


def test_missing_token_rejected_without_jwks_call(config):
    client = MagicMock()

    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token(
            " ", config=config, jwks_client=client
        )

    client.get_signing_key_from_jwt.assert_not_called()


def test_unknown_signing_key_is_rejected_as_invalid_token(
    config, make_token
):
    client = MagicMock()
    client.get_signing_key_from_jwt.side_effect = jwt.PyJWKClientError(
        "Signing key not found"
    )

    with pytest.raises(auth.InvalidAccessTokenError):
        auth.verify_supabase_access_token(
            make_token(), config=config, jwks_client=client
        )
