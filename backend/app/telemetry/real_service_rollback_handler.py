"""Approval-gated real service rollback compensation handler."""

import hashlib
from typing import Any, Mapping

from .remediation_rollback_execution_service import (
    RollbackHandlerContext,
)
from .service_compensation_adapters import (
    OrderServiceCompensationAdapter,
    PaymentServiceCompensationAdapter,
)


class RealServiceRollbackError(RuntimeError):
    """Raised when real service rollback cannot be safely completed."""


def create_real_service_rollback_handler(
    *,
    order_adapter: OrderServiceCompensationAdapter,
    payment_adapter: PaymentServiceCompensationAdapter,
):
    """Create a fixed-service handler using persisted original execution evidence."""

    async def execute(context: RollbackHandlerContext) -> dict[str, Any]:
        original = context.execution_result

        if (
            not isinstance(original, Mapping)
            or original.get("mode") != "real"
            or original.get("handler_id") != "real_service_recovery"
        ):
            raise RealServiceRollbackError(
                "Original execution is not a verified real service recovery."
            )

        service_name = original.get("service_name")
        result_data = original.get("result_data")

        if not isinstance(result_data, Mapping):
            raise RealServiceRollbackError(
                "Original execution has no persisted recovery result data."
            )

        operation_id = result_data.get("operation_id")
        previous_state = result_data.get("previous_state")

        if (
            not isinstance(operation_id, str)
            or not isinstance(previous_state, Mapping)
        ):
            raise RealServiceRollbackError(
                "Original recovery operation or previous state is missing."
            )

        key_material = (
            f"tracerca-rollback:{context.rollback_id}:"
            f"{context.idempotency_key}:{service_name}"
        )
        idempotency_key = "rollback:" + hashlib.sha256(
            key_material.encode("utf-8")
        ).hexdigest()

        if service_name == "order-service":
            adapter = order_adapter
        elif service_name == "payment-service":
            adapter = payment_adapter
        else:
            raise RealServiceRollbackError(
                "No real compensation adapter is registered for this service."
            )

        try:
            compensation = await adapter.compensate(
                original_operation_id=operation_id,
                expected_restored_state=previous_state,
                idempotency_key=idempotency_key,
            )
        except Exception as exc:
            raise RealServiceRollbackError(
                "The service compensation operation failed validation or execution."
            ) from exc

        if (
            not isinstance(compensation, dict)
            or compensation.get("status") != "succeeded"
            or compensation.get("compensation_of") != operation_id
            or compensation.get("verified") is not True
        ):
            raise RealServiceRollbackError(
                "Compensation did not return a verified successful result."
            )

        return {
            "mode": "real",
            "handler_id": "real_service_recovery",
            "operation": "rollback_compensation",
            "service_name": service_name,
            "outcome": "success",
            "infrastructure_modified": True,
            "compensation": compensation,
        }

    return execute
