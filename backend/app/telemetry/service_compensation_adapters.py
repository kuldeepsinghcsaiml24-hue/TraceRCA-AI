"""Authenticated, fixed-operation compensation adapters for testbed services."""

from typing import Any, Mapping
from uuid import UUID

import httpx

from .order_service_recovery_adapter import AuthenticatedOrderRecoveryClient
from .payment_service_recovery_adapter import AuthenticatedPaymentRecoveryClient


ORDER_COMPENSATION_OPERATION = "compensate_restore_payment_dependency"
ORDER_COMPENSATION_PATH = "internal/recovery/compensate"

PAYMENT_COMPENSATION_OPERATION = "compensate_restore_normal_mode"
PAYMENT_COMPENSATION_PATH = "internal/recovery/compensate"


class CompensationAdapterError(RuntimeError):
    """Raised when a compensation request or response cannot be trusted."""


def _validate_operation_id(value: str) -> str:
    if not isinstance(value, str) or len(value) != 36:
        raise CompensationAdapterError("Original recovery operation ID is invalid.")
    try:
        parsed = UUID(value)
    except (ValueError, TypeError, AttributeError) as exc:
        raise CompensationAdapterError(
            "Original recovery operation ID is invalid."
        ) from exc
    if str(parsed) != value:
        raise CompensationAdapterError("Original recovery operation ID is invalid.")
    return value


def _validate_common_response(
    payload: Mapping[str, Any],
    *,
    service: str,
    expected_action: str,
    original_operation_id: str,
) -> None:
    operation_id = payload.get("operation_id")
    if (
        not isinstance(operation_id, str)
        or not operation_id.strip()
        or len(operation_id) > 128
        or payload.get("service") != service
        or payload.get("action") != expected_action
        or payload.get("status") != "succeeded"
        or payload.get("compensation_of") != original_operation_id
        or payload.get("verified") is not True
    ):
        raise CompensationAdapterError(
            f"{service} compensation response failed contract validation."
        )


class OrderServiceCompensationAdapter:
    """Compensate a previously applied Order Service dependency recovery."""

    def __init__(self, client: AuthenticatedOrderRecoveryClient) -> None:
        self._client = client

    async def aclose(self) -> None:
        await self._client.aclose()

    async def compensate(
        self,
        *,
        original_operation_id: str,
        expected_restored_state: Mapping[str, Any],
        idempotency_key: str,
    ) -> dict[str, Any]:
        operation_id = _validate_operation_id(original_operation_id)

        expected_url = expected_restored_state.get("payment_service_url")
        if not isinstance(expected_url, str) or not expected_url:
            raise CompensationAdapterError(
                "Recorded Order Service state is missing or invalid."
            )

        payload = await self._client.request_json(
            ORDER_COMPENSATION_OPERATION,
            json_body={"operation_id": operation_id},
            idempotency_key=idempotency_key,
        )

        if not isinstance(payload, dict):
            raise CompensationAdapterError(
                "Order Service compensation response must be an object."
            )

        expected_action = (
            f"compensate-restore-payment-dependency:{operation_id}"
        )
        _validate_common_response(
            payload,
            service="order-service",
            expected_action=expected_action,
            original_operation_id=operation_id,
        )

        before = payload.get("state_before_compensation")
        restored = payload.get("restored_state")
        if (
            not isinstance(before, dict)
            or not isinstance(restored, dict)
            or restored.get("payment_service_url") != expected_url
        ):
            raise CompensationAdapterError(
                "Order Service compensation did not restore the recorded state."
            )

        return {
            "service": "order-service",
            "operation_id": payload["operation_id"],
            "compensation_of": operation_id,
            "status": "succeeded",
            "state_before_compensation": before,
            "restored_state": restored,
            "verified": True,
        }


class PaymentServiceCompensationAdapter:
    """Compensate a previously applied Payment Service mode recovery."""

    def __init__(self, client: AuthenticatedPaymentRecoveryClient) -> None:
        self._client = client

    async def aclose(self) -> None:
        await self._client.aclose()

    async def compensate(
        self,
        *,
        original_operation_id: str,
        expected_restored_state: Mapping[str, Any],
        idempotency_key: str,
    ) -> dict[str, Any]:
        operation_id = _validate_operation_id(original_operation_id)

        expected_mode = expected_restored_state.get("payment_fail_mode")
        if not isinstance(expected_mode, bool):
            raise CompensationAdapterError(
                "Recorded Payment Service state is missing or invalid."
            )

        payload = await self._client.request_json(
            PAYMENT_COMPENSATION_OPERATION,
            json_body={"operation_id": operation_id},
            idempotency_key=idempotency_key,
        )

        if not isinstance(payload, dict):
            raise CompensationAdapterError(
                "Payment Service compensation response must be an object."
            )

        expected_action = f"compensate-restore-normal-mode:{operation_id}"
        _validate_common_response(
            payload,
            service="payment-service",
            expected_action=expected_action,
            original_operation_id=operation_id,
        )

        before = payload.get("state_before_compensation")
        restored = payload.get("restored_state")
        if (
            not isinstance(before, dict)
            or not isinstance(restored, dict)
            or not isinstance(before.get("payment_fail_mode"), bool)
            or restored.get("payment_fail_mode") is not expected_mode
        ):
            raise CompensationAdapterError(
                "Payment Service compensation did not restore the recorded state."
            )

        return {
            "service": "payment-service",
            "operation_id": payload["operation_id"],
            "compensation_of": operation_id,
            "status": "succeeded",
            "state_before_compensation": before,
            "restored_state": restored,
            "verified": True,
        }


def create_order_service_compensation_adapter(
    settings: Any,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> OrderServiceCompensationAdapter:
    if not settings.order_service_base_url or not settings.order_service_recovery_token:
        raise ValueError("Order Service compensation is not configured.")

    client = AuthenticatedOrderRecoveryClient(
        settings.order_service_base_url,
        bearer_token=settings.order_service_recovery_token,
        operations={
            ORDER_COMPENSATION_OPERATION: ("POST", ORDER_COMPENSATION_PATH),
        },
        connect_timeout_seconds=settings.recovery_service_connect_timeout_seconds,
        read_timeout_seconds=settings.recovery_service_read_timeout_seconds,
        write_timeout_seconds=settings.recovery_service_write_timeout_seconds,
        pool_timeout_seconds=settings.recovery_service_pool_timeout_seconds,
        transport=transport,
    )
    return OrderServiceCompensationAdapter(client)


def create_payment_service_compensation_adapter(
    settings: Any,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> PaymentServiceCompensationAdapter:
    if not settings.payment_service_base_url or not settings.payment_service_recovery_token:
        raise ValueError("Payment Service compensation is not configured.")

    client = AuthenticatedPaymentRecoveryClient(
        settings.payment_service_base_url,
        bearer_token=settings.payment_service_recovery_token,
        operations={
            PAYMENT_COMPENSATION_OPERATION: ("POST", PAYMENT_COMPENSATION_PATH),
        },
        connect_timeout_seconds=settings.recovery_service_connect_timeout_seconds,
        read_timeout_seconds=settings.recovery_service_read_timeout_seconds,
        write_timeout_seconds=settings.recovery_service_write_timeout_seconds,
        pool_timeout_seconds=settings.recovery_service_pool_timeout_seconds,
        transport=transport,
    )
    return PaymentServiceCompensationAdapter(client)
