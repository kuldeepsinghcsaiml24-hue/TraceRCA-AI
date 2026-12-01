from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

import jwt
from jwt import PyJWKClient
from jwt.exceptions import (
    PyJWKClientConnectionError,
    PyJWKClientError,
    PyJWKSetError,
    PyJWTError,
)

from backend.app.core.config import settings


class InvalidAccessTokenError(ValueError):
    """The supplied access token is invalid or untrusted."""


class AuthVerificationUnavailableError(RuntimeError):
    """Trusted authentication verification is unavailable."""


class AuthConfigurationError(RuntimeError):
    """Trusted authentication configuration is incomplete."""


@dataclass(frozen=True)
class VerifiedSupabaseIdentity:
    """Identity extracted only after successful JWT verification."""

    subject: str
    issuer: str
    audience: str
    expires_at: int


@lru_cache(maxsize=4)
def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(
        jwks_url,
        cache_jwk_set=True,
        lifespan=300,
        timeout=5,
        cooldown_duration=30,
    )


def verify_supabase_access_token(
    token: str,
    *,
    config=None,
    jwks_client=None,
) -> VerifiedSupabaseIdentity:
    """Verify a Supabase ES256 access token without granting permissions."""

    config = config or settings

    issuer = config.supabase_jwt_issuer
    audience = config.supabase_jwt_audience
    jwks_url = config.supabase_jwks_url

    if not issuer or not audience or not jwks_url:
        raise AuthConfigurationError(
            "Supabase JWT issuer, audience, and JWKS URL must be configured"
        )

    if not isinstance(token, str) or not token.strip():
        raise InvalidAccessTokenError("A bearer access token is required")

    try:
        header = jwt.get_unverified_header(token)

        if header.get("alg") != "ES256":
            raise InvalidAccessTokenError("Unsupported JWT signing algorithm")

        if not header.get("kid"):
            raise InvalidAccessTokenError("JWT signing key identifier is missing")

    except InvalidAccessTokenError:
        raise
    except PyJWTError as exc:
        raise InvalidAccessTokenError("Malformed access token") from exc

    try:
        client = jwks_client or _get_jwks_client(jwks_url)
        signing_key = client.get_signing_key_from_jwt(token)

    except PyJWKClientConnectionError as exc:
        raise AuthVerificationUnavailableError(
            "Supabase signing-key service is unavailable"
        ) from exc
    except PyJWKSetError as exc:
        raise AuthVerificationUnavailableError(
            "Supabase returned an unusable signing-key set"
        ) from exc
    except PyJWKClientError as exc:
        raise InvalidAccessTokenError(
            "No trusted signing key was found for this token"
        ) from exc
    except (OSError, TimeoutError) as exc:
        raise AuthVerificationUnavailableError(
            "Supabase signing-key service is unavailable"
        ) from exc

    try:
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256"],
            issuer=issuer,
            audience=audience,
            options={"require": ["exp", "sub"]},
        )

        subject = str(UUID(claims["sub"]))

        return VerifiedSupabaseIdentity(
            subject=subject,
            issuer=claims["iss"],
            audience=audience,
            expires_at=claims["exp"],
        )

    except (PyJWTError, KeyError, TypeError, ValueError) as exc:
        raise InvalidAccessTokenError(
            "Access token failed identity or claim validation"
        ) from exc
