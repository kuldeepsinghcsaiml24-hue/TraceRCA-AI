"""Authenticated Order Service recovery adapter.

The endpoint is a proposed integration contract. It must be implemented
and approved by the testbed owner before real recovery is available.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

import httpx
from pydantic import SecretStr

from .recovery_domain_schemas import (
    RecoveryCapability,
    RecoveryExecutionContext,
    RecoveryOutcome,
    RecoveryRequest,
    RecoveryResult,
)
from .recovery_adapter_interface import (
    RecoveryAdapter,
    RecoveryAdapterContractError,
    RecoveryAdapterValidationError,
    RecoveryPreconditionFailedError,
    RecoveryDependencyUnavailableError,
)
from .recovery_capability_registry import (
    RecoveryCapabilityRegistry,
    ServiceCapabilityRegistration,
)
from .recovery_adapter_registry import RecoveryAdapterRegistry
from .recovery_service_client import (
    RecoveryServiceClient,
    RecoveryServiceConfigurationError,
    RecoveryServiceTimeoutError,
    RecoveryServiceUnavailableError,
    RecoveryServiceHTTPError,
    RecoveryServiceResponseError,
)

ORDER_SERVICE_NAME = "order-service"
ORDER_RECOVERY_CAPABILITY = "order_service.restore_payment_dependency"
ORDER_RECOVERY_OPERATION = "restore_payment_dependency"
ORDER_RECOVERY_PATH = "internal/recovery/restore-payment-dependency"

ORDER_RECOVERY_CAPABILITY_DECLARATION = RecoveryCapability(
    capability_id=ORDER_RECOVERY_CAPABILITY,
    operation=ORDER_RECOVERY_OPERATION,
    description=(
        "Restore the Order Service payment dependency URL to its "
        "trusted, preconfigured baseline."
    ),
    required_parameters=(),
    optional_parameters=(),
)


class AuthenticatedOrderRecoveryClient(RecoveryServiceClient):
    """Order-specific client with fixed authentication and idempotency headers."""

    _IDEMPOTENCY_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{16,128}$")

    def __init__(
        self,
        base_url: str,
        *,
        bearer_token: SecretStr | str,
        operations: Mapping[str, tuple[str, str]],
        connect_timeout_seconds: float = 3.0,
        read_timeout_seconds: float = 10.0,
        write_timeout_seconds: float = 10.0,
        pool_timeout_seconds: float = 3.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        token = (
            bearer_token.get_secret_value()
            if isinstance(bearer_token, SecretStr)
            else bearer_token
        )

        if (
            not isinstance(token, str)
            or not token
            or token != token.strip()
            or any(ord(char) < 33 or ord(char) > 126 for char in token)
        ):
            raise RecoveryServiceConfigurationError(
                "Order recovery authentication is not configured safely."
            )

        self._authorization_header = f"Bearer {token}"

        super().__init__(
            base_url,
            operations=operations,
            connect_timeout_seconds=connect_timeout_seconds,
            read_timeout_seconds=read_timeout_seconds,
            write_timeout_seconds=write_timeout_seconds,
            pool_timeout_seconds=pool_timeout_seconds,
            transport=transport,
        )

    async def request_json(
        self,
        operation: str,
        *,
        json_body: Mapping[str, object] | None = None,
        idempotency_key: str | None = None,
    ) -> dict:
        if self._closed:
            raise RecoveryServiceConfigurationError(
                "The recovery-service client is closed."
            )

        if not isinstance(operation, str) or operation not in self._operations:
            raise RecoveryServiceConfigurationError(
                "The requested recovery operation is not configured."
            )

        method, path = self._operations[operation]

        if method != "POST":
            raise RecoveryServiceConfigurationError(
                "Order recovery client permits POST operations only."
            )

        if (
            not isinstance(idempotency_key, str)
            or self._IDEMPOTENCY_PATTERN.fullmatch(idempotency_key) is None
        ):
            raise RecoveryServiceConfigurationError(
                "A valid recovery idempotency key is required."
            )

        headers = {
            "Authorization": self._authorization_header,
            "Idempotency-Key": idempotency_key,
        }

        try:
            response = await self._client.request(
                method,
                path,
                json=dict(json_body) if json_body is not None else {},
                headers=headers,
            )
        except httpx.TimeoutException:
            raise RecoveryServiceTimeoutError(
                "Order recovery timed out; external outcome is unknown."
            ) from None
        except httpx.RequestError:
            raise RecoveryServiceUnavailableError(
                "Order recovery service could not be reached; "
                "external outcome may be unknown."
            ) from None

        if not 200 <= response.status_code < 300:
            raise RecoveryServiceHTTPError(response.status_code)

        try:
            payload = response.json()
        except ValueError:
            raise RecoveryServiceResponseError(
                "Order recovery service returned invalid JSON."
            ) from None

        if not isinstance(payload, dict):
            raise RecoveryServiceResponseError(
                "Order recovery response must be a JSON object."
            )

        return payload


class OrderServiceRecoveryAdapter(RecoveryAdapter):
    """Adapter for restoring the Order Service payment dependency."""

    def __init__(self, client: AuthenticatedOrderRecoveryClient) -> None:
        if not isinstance(client, AuthenticatedOrderRecoveryClient):
            raise TypeError("A configured authenticated Order client is required.")
        self._client = client

    @property
    def adapter_id(self) -> str:
        return "order-service-recovery-adapter"

    @property
    def supported_capabilities(self) -> tuple[RecoveryCapability, ...]:
        return (ORDER_RECOVERY_CAPABILITY_DECLARATION,)

    async def aclose(self) -> None:
        await self._client.aclose()

    def validate_request(
        self,
        request: RecoveryRequest,
        capability: RecoveryCapability,
    ) -> None:
        if (
            request.service_name != ORDER_SERVICE_NAME
            or request.capability_id != ORDER_RECOVERY_CAPABILITY
            or capability != ORDER_RECOVERY_CAPABILITY_DECLARATION
        ):
            raise RecoveryAdapterValidationError(
                "The Order recovery request does not match this adapter."
            )

        if request.parameters:
            raise RecoveryAdapterValidationError(
                "Order dependency restoration accepts no caller parameters."
            )

    async def validate_preconditions(
        self,
        request: RecoveryRequest,
        context: RecoveryExecutionContext,
    ) -> None:
        if (
            context.request_id != request.request_id
            or context.incident_id != request.incident_id
            or context.recommendation_id != request.recommendation_id
            or context.service_name != request.service_name
            or context.capability_id != request.capability_id
            or context.idempotency_key != request.idempotency_key
        ):
            raise RecoveryPreconditionFailedError(
                "Trusted execution context does not match the recovery request."
            )

    async def execute(
        self,
        request: RecoveryRequest,
        context: RecoveryExecutionContext,
    ) -> RecoveryResult:
        started_at = datetime.now(timezone.utc)

        try:
            payload = await self._client.request_json(
                ORDER_RECOVERY_OPERATION,
                json_body={},
                idempotency_key=context.idempotency_key,
            )
        except RecoveryServiceTimeoutError:
            # The orchestration layer maps this to RECOVERY_TIMEOUT.
            # The external effect must be treated as unknown.
            raise asyncio.TimeoutError(
                "Order recovery timed out; external outcome is unknown."
            ) from None
        except RecoveryServiceUnavailableError:
            raise RecoveryDependencyUnavailableError(
                "Order recovery service is unavailable; outcome may be unknown."
            ) from None
        except RecoveryServiceHTTPError as exc:
            if exc.status_code >= 500:
                raise RecoveryDependencyUnavailableError(
                    "Order recovery service returned a server error."
                ) from None
            raise RecoveryPreconditionFailedError(
                "Order recovery service rejected the request."
            ) from None
        except RecoveryServiceResponseError:
            raise RecoveryAdapterContractError(
                "Order recovery service returned an invalid response."
            ) from None

        operation_id = payload.get("operation_id")
        service = payload.get("service")
        action = payload.get("action")
        status = payload.get("status")
        revision = payload.get("config_revision")
        previous_state = payload.get("previous_state")
        current_state = payload.get("current_state")
        changed = payload.get("changed")
        verified = payload.get("verified")

        previous_url = (
            previous_state.get("payment_service_url")
            if isinstance(previous_state, dict)
            else None
        )
        current_url = (
            current_state.get("payment_service_url")
            if isinstance(current_state, dict)
            else None
        )

        if (
            not isinstance(operation_id, str)
            or not operation_id.strip()
            or len(operation_id) > 128
            or service != ORDER_SERVICE_NAME
            or action != ORDER_RECOVERY_OPERATION
            or status != "applied"
            or not isinstance(revision, int)
            or isinstance(revision, bool)
            or revision < 0
            or not isinstance(previous_url, str)
            or not previous_url.strip()
            or not isinstance(current_url, str)
            or not current_url.strip()
            or not isinstance(changed, bool)
            or verified is not True
        ):
            raise RecoveryAdapterContractError(
                "Order recovery response does not match the agreed contract."
            )

        completed_at = datetime.now(timezone.utc)

        return RecoveryResult(
            execution_id=context.execution_id,
            request_id=request.request_id,
            service_name=request.service_name,
            capability_id=request.capability_id,
            adapter_id=self.adapter_id,
            outcome=RecoveryOutcome.SUCCEEDED,
            started_at=started_at,
            completed_at=completed_at,
            result_data={
                "operation_id": operation_id,
                "action": action,
                "status": status,
                "config_revision": revision,
                "previous_state": previous_state,
                "current_state": current_state,
                "changed": changed,
                "verified": verified,
            },
        )


def create_order_service_recovery_adapter(
    settings: Any,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> OrderServiceRecoveryAdapter:
    """Build the adapter from trusted application configuration."""

    token = getattr(settings, "order_service_recovery_token", None)
    base_url = getattr(settings, "order_service_base_url", None)

    if token is None:
        raise RecoveryServiceConfigurationError(
            "ORDER_SERVICE_RECOVERY_TOKEN is not configured."
        )

    client = AuthenticatedOrderRecoveryClient(
        base_url,
        bearer_token=token,
        operations={
            ORDER_RECOVERY_OPERATION: ("POST", ORDER_RECOVERY_PATH),
        },
        connect_timeout_seconds=settings.recovery_service_connect_timeout_seconds,
        read_timeout_seconds=settings.recovery_service_read_timeout_seconds,
        write_timeout_seconds=settings.recovery_service_write_timeout_seconds,
        pool_timeout_seconds=settings.recovery_service_pool_timeout_seconds,
        transport=transport,
    )

    return OrderServiceRecoveryAdapter(client)


def register_order_service_recovery_adapter(
    capability_registry: RecoveryCapabilityRegistry,
    adapter_registry: RecoveryAdapterRegistry,
    adapter: OrderServiceRecoveryAdapter,
) -> None:
    """Explicitly register the capability and its matching adapter.

    Call only from trusted application composition after authorization
    and execution services have been configured.
    """

    if not isinstance(adapter, OrderServiceRecoveryAdapter):
        raise TypeError("A valid OrderServiceRecoveryAdapter is required.")

    capability_registry.register_service(
        ServiceCapabilityRegistration(
            service_name=ORDER_SERVICE_NAME,
            capabilities=(ORDER_RECOVERY_CAPABILITY_DECLARATION,),
        )
    )

    adapter_registry.register_adapter(ORDER_SERVICE_NAME, adapter)
