"""Generic, fail-closed recovery orchestration boundary."""

import asyncio
from datetime import datetime, timezone

from .recovery_domain_schemas import (
    RecoveryExecutionContext,
    RecoveryOutcome,
    RecoveryRequest,
    RecoveryResult,
    RecoveryTimeoutConfig,
)
from .recovery_adapter_interface import (
    RecoveryAdapter,
    RecoveryAdapterContractError,
    RecoveryPreconditionFailedError,
    RecoveryDependencyUnavailableError,
)
from .recovery_adapter_registry import (
    RecoveryAdapterRegistry,
    RecoveryAdapterRegistryError,
)
from .recovery_capability_registry import (
    RecoveryCapabilityRegistry,
    RecoveryCapabilityRegistryError,
)


class RecoveryOrchestrationError(RuntimeError):
    """Base error for recovery orchestration contract violations."""


class RecoveryOrchestrationValidationError(RecoveryOrchestrationError):
    """Raised when request and trusted execution context do not match."""


class _RecoveryPreconditionRejected(Exception):
    """Internal signal for a failed adapter precondition."""


class _RecoveryDependencyUnavailable(Exception):
    """Internal signal for an unavailable recovery dependency."""


class RecoveryOrchestrationService:
    """Resolve and invoke one adapter using an internally trusted context.

    This service does not authorize users, approve recommendations, persist
    execution state, or independently establish infrastructure health.
    """

    def __init__(
        self,
        capability_registry: RecoveryCapabilityRegistry,
        adapter_registry: RecoveryAdapterRegistry,
        timeout_config: RecoveryTimeoutConfig,
    ) -> None:
        if not isinstance(capability_registry, RecoveryCapabilityRegistry):
            raise TypeError("A valid capability registry is required.")
        if not isinstance(adapter_registry, RecoveryAdapterRegistry):
            raise TypeError("A valid adapter registry is required.")
        if not isinstance(timeout_config, RecoveryTimeoutConfig):
            raise TypeError("A valid recovery timeout configuration is required.")

        self._capability_registry = capability_registry
        self._adapter_registry = adapter_registry
        self._timeout_config = timeout_config

    @staticmethod
    def _validate_trusted_context(
        request: RecoveryRequest,
        context: RecoveryExecutionContext,
    ) -> None:
        if not isinstance(request, RecoveryRequest):
            raise RecoveryOrchestrationValidationError(
                "A valid recovery request is required."
            )
        if not isinstance(context, RecoveryExecutionContext):
            raise RecoveryOrchestrationValidationError(
                "A trusted recovery execution context is required."
            )

        matching_fields = (
            ("request_id", request.request_id, context.request_id),
            ("incident_id", request.incident_id, context.incident_id),
            ("recommendation_id", request.recommendation_id, context.recommendation_id),
            ("service_name", request.service_name, context.service_name),
            ("capability_id", request.capability_id, context.capability_id),
            ("idempotency_key", request.idempotency_key, context.idempotency_key),
        )

        for field_name, request_value, context_value in matching_fields:
            if request_value != context_value:
                raise RecoveryOrchestrationValidationError(
                    f"Recovery request and trusted context mismatch: {field_name}."
                )

        if not context.authorized_by.strip():
            raise RecoveryOrchestrationValidationError(
                "Trusted execution authorization identity is missing."
            )

        if not context.policy_version.strip():
            raise RecoveryOrchestrationValidationError(
                "Trusted execution policy version is missing."
            )

    @staticmethod
    def _failure_result(
        request: RecoveryRequest,
        context: RecoveryExecutionContext,
        *,
        adapter_id: str | None,
        error_code: str,
        error_message: str,
        started_at: datetime,
    ) -> RecoveryResult:
        completed_at = datetime.now(timezone.utc)
        return RecoveryResult(
            execution_id=context.execution_id,
            request_id=request.request_id,
            service_name=request.service_name,
            capability_id=request.capability_id,
            adapter_id=adapter_id,
            outcome=RecoveryOutcome.FAILED,
            started_at=started_at,
            completed_at=max(started_at, completed_at),
            result_data=None,
            error_code=error_code,
            error_message=error_message,
        )

    async def execute(
        self,
        request: RecoveryRequest,
        context: RecoveryExecutionContext,
    ) -> RecoveryResult:
        """Execute one recovery request through its uniquely resolved adapter.

        Cancellation is deliberately propagated. A timeout or cancellation
        does not prove that an adapter caused no external side effect.
        """

        self._validate_trusted_context(request, context)
        started_at = datetime.now(timezone.utc)

        try:
            capability = self._capability_registry.get_capability(
                request.service_name,
                request.capability_id,
            )
        except RecoveryCapabilityRegistryError:
            return self._failure_result(
                request,
                context,
                adapter_id=None,
                error_code="CAPABILITY_UNAVAILABLE",
                error_message="The requested service capability is unavailable.",
                started_at=started_at,
            )

        try:
            adapter = self._adapter_registry.get_adapter(
                request.service_name,
                request.capability_id,
            )
        except RecoveryAdapterRegistryError:
            return self._failure_result(
                request,
                context,
                adapter_id=None,
                error_code="ADAPTER_UNAVAILABLE",
                error_message="No unique compatible recovery adapter is available.",
                started_at=started_at,
            )

        adapter_id = adapter.adapter_id

        try:
            adapter.validate_request(request, capability)
        except Exception:
            return self._failure_result(
                request,
                context,
                adapter_id=adapter_id,
                error_code="REQUEST_VALIDATION_FAILED",
                error_message="The recovery adapter rejected the request.",
                started_at=started_at,
            )

        required = set(capability.required_parameters)
        optional = set(capability.optional_parameters)
        supplied = set(request.parameters)

        if required - supplied or supplied - required - optional:
            return self._failure_result(
                request,
                context,
                adapter_id=adapter_id,
                error_code="CAPABILITY_PARAMETERS_INVALID",
                error_message="Recovery parameters do not match the capability contract.",
                started_at=started_at,
            )

        try:
            result = await asyncio.wait_for(
                self._execute_adapter(adapter, request, context),
                timeout=self._timeout_config.timeout_seconds,
            )
        except asyncio.TimeoutError:
            return self._failure_result(
                request,
                context,
                adapter_id=adapter_id,
                error_code="RECOVERY_TIMEOUT",
                error_message=(
                    "Recovery execution exceeded its configured timeout. "
                    "The final infrastructure effect is unknown."
                ),
                started_at=started_at,
            )
        except _RecoveryPreconditionRejected:
            return self._failure_result(
                request,
                context,
                adapter_id=adapter_id,
                error_code="RECOVERY_PRECONDITION_FAILED",
                error_message="Recovery safety preconditions were not satisfied.",
                started_at=started_at,
            )
        except _RecoveryDependencyUnavailable:
            return self._failure_result(
                request,
                context,
                adapter_id=adapter_id,
                error_code="RECOVERY_DEPENDENCY_UNAVAILABLE",
                error_message="The target service or a required dependency is unavailable.",
                started_at=started_at,
            )
        except Exception:
            return self._failure_result(
                request,
                context,
                adapter_id=adapter_id,
                error_code="RECOVERY_ADAPTER_FAILED",
                error_message="The recovery adapter execution failed.",
                started_at=started_at,
            )

        try:
            validated = adapter.validate_result(result, request)
            if validated.execution_id != context.execution_id:
                raise RecoveryAdapterContractError(
                    "Recovery result execution identifier does not match."
                )
            return validated
        except Exception:
            return self._failure_result(
                request,
                context,
                adapter_id=adapter_id,
                error_code="RECOVERY_RESULT_INVALID",
                error_message="The recovery adapter returned an invalid result.",
                started_at=started_at,
            )

    async def _execute_adapter(
        self,
        adapter: RecoveryAdapter,
        request: RecoveryRequest,
        context: RecoveryExecutionContext,
    ) -> RecoveryResult:
        try:
            await adapter.validate_preconditions(request, context)
        except RecoveryPreconditionFailedError:
            raise _RecoveryPreconditionRejected() from None
        except RecoveryDependencyUnavailableError:
            raise _RecoveryDependencyUnavailable() from None

        try:
            return await adapter.execute(request, context)
        except RecoveryDependencyUnavailableError:
            raise _RecoveryDependencyUnavailable() from None

