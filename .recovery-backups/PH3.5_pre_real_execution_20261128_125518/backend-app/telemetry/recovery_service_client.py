from __future__ import annotations

import ipaddress
import math
from typing import Protocol
import re
from collections.abc import Mapping
from types import MappingProxyType
from urllib.parse import unquote, urlsplit

import httpx


class RecoveryServiceClientError(RuntimeError):
    """Base error for safe recovery-service communication."""


class RecoveryServiceConfigurationError(RecoveryServiceClientError):
    """Raised when service configuration or an operation is unsafe."""


class RecoveryServiceTimeoutError(RecoveryServiceClientError):
    """A request timed out; the external operation may have completed."""

    outcome_unknown = True


class RecoveryServiceUnavailableError(RecoveryServiceClientError):
    """The service could not be reached; the external outcome may be unknown."""

    outcome_unknown = True


class RecoveryServiceHTTPError(RecoveryServiceClientError):
    """The service returned a non-success HTTP status."""

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"Recovery service returned HTTP {status_code}.")


class RecoveryServiceResponseError(RecoveryServiceClientError):
    """The service returned an invalid or unexpected response."""


class RecoveryServiceClient:
    """Bounded HTTP transport restricted to explicitly configured operations.

    This class performs transport only. It does not authorize operations,
    decide which recovery action to execute, or retry failed requests.
    """

    _ALLOWED_METHODS = frozenset({"GET", "POST"})
    _OPERATION_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]{0,127}")

    def __init__(
        self,
        base_url: str,
        *,
        operations: Mapping[str, tuple[str, str]],
        connect_timeout_seconds: float = 3.0,
        read_timeout_seconds: float = 10.0,
        write_timeout_seconds: float = 10.0,
        pool_timeout_seconds: float = 3.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._validate_base_url(base_url)

        if not isinstance(operations, Mapping) or not operations:
            raise RecoveryServiceConfigurationError(
                "At least one explicitly configured operation is required."
            )

        validated_operations: dict[str, tuple[str, str]] = {}

        for name, definition in operations.items():
            if (
                not isinstance(name, str)
                or self._OPERATION_PATTERN.fullmatch(name) is None
            ):
                raise RecoveryServiceConfigurationError(
                    "A configured recovery operation name is invalid."
                )

            if (
                not isinstance(definition, tuple)
                or len(definition) != 2
            ):
                raise RecoveryServiceConfigurationError(
                    "Each operation must define an HTTP method and relative path."
                )

            method, path = definition

            if not isinstance(method, str):
                raise RecoveryServiceConfigurationError(
                    "A configured operation HTTP method is invalid."
                )

            method = method.upper()

            if method not in self._ALLOWED_METHODS:
                raise RecoveryServiceConfigurationError(
                    "The configured operation HTTP method is not permitted."
                )

            safe_path = self._validate_path(path)

            validated_operations[name] = (method, safe_path)

        timeout_values = (
            connect_timeout_seconds,
            read_timeout_seconds,
            write_timeout_seconds,
            pool_timeout_seconds,
        )

        if any(
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            or value <= 0
            for value in timeout_values
        ):
            raise RecoveryServiceConfigurationError(
                "All recovery-service timeouts must be positive."
            )

        self._operations = MappingProxyType(validated_operations)

        timeout = httpx.Timeout(
            connect=connect_timeout_seconds,
            read=read_timeout_seconds,
            write=write_timeout_seconds,
            pool=pool_timeout_seconds,
        )

        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/") + "/",
            timeout=timeout,
            transport=transport,
            follow_redirects=False,
            trust_env=False,
        )
        self._closed = False

    @staticmethod
    def _validate_base_url(base_url: str) -> None:
        if (
            not isinstance(base_url, str)
            or not base_url.strip()
            or base_url != base_url.strip()
        ):
            raise RecoveryServiceConfigurationError(
                "A recovery-service base URL must be explicitly configured."
            )

        try:
            parsed = urlsplit(base_url)
            hostname = parsed.hostname
            port = parsed.port
        except ValueError:
            raise RecoveryServiceConfigurationError(
                "The recovery-service base URL is invalid."
            ) from None

        if (
            parsed.scheme not in {"http", "https"}
            or not hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/"}
        ):
            raise RecoveryServiceConfigurationError(
                "The recovery-service base URL is not permitted."
            )

        if parsed.scheme == "http":
            is_loopback = hostname.lower() == "localhost"

            try:
                is_loopback = is_loopback or ipaddress.ip_address(
                    hostname
                ).is_loopback
            except ValueError:
                pass

            if not is_loopback:
                raise RecoveryServiceConfigurationError(
                    "Non-loopback recovery services must use HTTPS."
                )

        if port is not None and not 1 <= port <= 65535:
            raise RecoveryServiceConfigurationError(
                "The recovery-service URL port is invalid."
            )

    @staticmethod
    def _validate_path(path: str) -> str:
        if not isinstance(path, str) or not path:
            raise RecoveryServiceConfigurationError(
                "A relative recovery-service path is required."
            )

        parsed = urlsplit(path)
        decoded_path = parsed.path

        for _ in range(8):
            decoded_again = unquote(decoded_path)
            if decoded_again == decoded_path:
                break
            decoded_path = decoded_again
        else:
            raise RecoveryServiceConfigurationError(
                "The recovery-service operation path is excessively encoded."
            )

        if (
            parsed.scheme
            or parsed.netloc
            or parsed.query
            or parsed.fragment
            or path.startswith("//")
            or "\\" in path
            or any(part in {".", ".."} for part in decoded_path.split("/"))
        ):
            raise RecoveryServiceConfigurationError(
                "The recovery-service operation path is not permitted."
            )

        return path.lstrip("/")

    async def request_json(
        self,
        operation: str,
        *,
        json_body: Mapping[str, object] | None = None,
    ) -> dict:
        """Execute one configured operation and require a JSON object response.

        No caller-supplied URL, path, HTTP method, or headers are accepted.
        No automatic retries are performed.
        """
        if self._closed:
            raise RecoveryServiceConfigurationError(
                "The recovery-service client is closed."
            )

        if not isinstance(operation, str) or operation not in self._operations:
            raise RecoveryServiceConfigurationError(
                "The requested recovery operation is not configured."
            )

        method, path = self._operations[operation]

        if json_body is not None and method != "POST":
            raise RecoveryServiceConfigurationError(
                "A JSON request body is permitted only for POST operations."
            )

        try:
            response = await self._client.request(
                method,
                path,
                json=dict(json_body) if json_body is not None else None,
            )
        except httpx.TimeoutException:
            raise RecoveryServiceTimeoutError(
                "Recovery-service request timed out; external outcome is unknown."
            ) from None
        except httpx.RequestError:
            raise RecoveryServiceUnavailableError(
                "Recovery service could not complete the network request; "
                "external outcome may be unknown."
            ) from None

        if not 200 <= response.status_code < 300:
            raise RecoveryServiceHTTPError(response.status_code)

        try:
            payload = response.json()
        except ValueError:
            raise RecoveryServiceResponseError(
                "Recovery service returned invalid JSON."
            ) from None

        if not isinstance(payload, dict):
            raise RecoveryServiceResponseError(
                "Recovery service response must be a JSON object."
            )

        return payload

    async def aclose(self) -> None:
        if not self._closed:
            await self._client.aclose()
            self._closed = True

    async def __aenter__(self) -> RecoveryServiceClient:
        if self._closed:
            raise RecoveryServiceConfigurationError(
                "The recovery-service client is closed."
            )
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        await self.aclose()
from typing import Protocol


class RecoveryServiceSettings(Protocol):
    order_service_base_url: str | None
    payment_service_base_url: str | None
    recovery_service_connect_timeout_seconds: float
    recovery_service_read_timeout_seconds: float
    recovery_service_write_timeout_seconds: float
    recovery_service_pool_timeout_seconds: float


def create_recovery_service_client(
    settings: RecoveryServiceSettings,
    service: str,
    *,
    operations: Mapping[str, tuple[str, str]],
    transport: httpx.AsyncBaseTransport | None = None,
) -> RecoveryServiceClient:
    """Build a client for one explicitly configured external service.

    Service operation paths must be supplied by trusted integration code.
    This factory does not define or infer any external API contract.
    """
    service_url_fields = {
        "order": "order_service_base_url",
        "payment": "payment_service_base_url",
    }

    if not isinstance(service, str) or service not in service_url_fields:
        raise RecoveryServiceConfigurationError(
            "The requested recovery service is not supported."
        )

    base_url = getattr(settings, service_url_fields[service], None)

    if (
            not isinstance(base_url, str)
            or not base_url.strip()
            or base_url != base_url.strip()
        ):
        raise RecoveryServiceConfigurationError(
            f"The {service} service base URL is not configured."
        )

    timeout_fields = (
        "recovery_service_connect_timeout_seconds",
        "recovery_service_read_timeout_seconds",
        "recovery_service_write_timeout_seconds",
        "recovery_service_pool_timeout_seconds",
    )

    try:
        timeout_values = {
            field: getattr(settings, field)
            for field in timeout_fields
        }
    except AttributeError:
        raise RecoveryServiceConfigurationError(
            "Recovery-service timeout configuration is incomplete."
        ) from None

    return RecoveryServiceClient(
        base_url,
        operations=operations,
        connect_timeout_seconds=timeout_values[
            "recovery_service_connect_timeout_seconds"
        ],
        read_timeout_seconds=timeout_values[
            "recovery_service_read_timeout_seconds"
        ],
        write_timeout_seconds=timeout_values[
            "recovery_service_write_timeout_seconds"
        ],
        pool_timeout_seconds=timeout_values[
            "recovery_service_pool_timeout_seconds"
        ],
        transport=transport,
    )
