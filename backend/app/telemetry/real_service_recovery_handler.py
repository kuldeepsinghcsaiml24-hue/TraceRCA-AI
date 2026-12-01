"""Real, approval-gated service recovery execution handler."""

from typing import Any

from .recovery_domain_schemas import (
    RecoveryExecutionContext,
    RecoveryOutcome,
    RecoveryRequest,
)
from .recovery_orchestration_service import RecoveryOrchestrationService


SERVICE_CAPABILITIES = {
    "order-service": "order_service.restore_payment_dependency",
    "payment-service": "payment_service.restore_normal_mode",
}


class RealRecoveryExecutionError(RuntimeError):
    """Raised when real recovery does not complete successfully."""


def create_real_service_recovery_handler(
    orchestration: RecoveryOrchestrationService,
):
    """Create a handler that only invokes fixed, registered capabilities."""

    async def execute(context) -> dict[str, Any]:
        capability_id = SERVICE_CAPABILITIES.get(context.service_name)

        if capability_id is None:
            raise RealRecoveryExecutionError(
                "No approved real recovery capability exists for this service."
            )

        if (
            context.approval_id is None
            or not context.authorized_by
            or context.authorized_at is None
            or not context.authorization_policy_version
        ):
            raise RealRecoveryExecutionError(
                "The trusted approval and authorization context is incomplete."
            )

        request = RecoveryRequest(
            request_id=context.execution_id,
            service_name=context.service_name,
            capability_id=capability_id,
            incident_id=context.incident_id,
            recommendation_id=context.recommendation_id,
            parameters={},
            idempotency_key=context.idempotency_key,
        )

        trusted_context = RecoveryExecutionContext(
            execution_id=context.execution_id,
            request_id=context.execution_id,
            approval_id=context.approval_id,
            incident_id=context.incident_id,
            recommendation_id=context.recommendation_id,
            service_name=context.service_name,
            capability_id=capability_id,
            idempotency_key=context.idempotency_key,
            authorized_by=context.authorized_by,
            authorized_at=context.authorized_at,
            policy_version=context.authorization_policy_version,
        )

        result = await orchestration.execute(request, trusted_context)

        if result.outcome != RecoveryOutcome.SUCCEEDED:
            raise RealRecoveryExecutionError(
                f"Recovery did not succeed: {result.error_code or 'UNKNOWN'}"
            )

        if result.result_data is None:
            raise RealRecoveryExecutionError(
                "Recovery returned no verifiable operation result."
            )

        return {
            "mode": "real",
            "handler_id": "real_service_recovery",
            "outcome": result.outcome.value,
            "execution_id": str(result.execution_id),
            "request_id": str(result.request_id),
            "service_name": result.service_name,
            "capability_id": result.capability_id,
            "adapter_id": result.adapter_id,
            "started_at": result.started_at.isoformat(),
            "completed_at": result.completed_at.isoformat(),
            "result_data": result.result_data,
        }

    return execute
