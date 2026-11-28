import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from backend.app.telemetry.recovery_domain_schemas import (
    RecoveryCapability,
    RecoveryExecutionContext,
    RecoveryOutcome,
    RecoveryRequest,
    RecoveryResult,
    RecoveryTimeoutConfig,
)
from backend.app.telemetry.recovery_adapter_interface import (
    RecoveryAdapter,
    RecoveryPreconditionFailedError,
    RecoveryDependencyUnavailableError,
)
from backend.app.telemetry.recovery_adapter_registry import RecoveryAdapterRegistry
from backend.app.telemetry.recovery_capability_registry import (
    RecoveryCapabilityRegistry,
    ServiceCapabilityRegistration,
)
from backend.app.telemetry.recovery_orchestration_service import (
    RecoveryOrchestrationService,
    RecoveryOrchestrationValidationError,
)


SERVICE = "payment-service"
CAPABILITY_ID = "service.restart"
CAPABILITY = RecoveryCapability(
    capability_id=CAPABILITY_ID,
    operation="restart",
    description="Simulated restart capability",
    required_parameters=(),
    optional_parameters=(),
)


def make_request_and_context():
    request_id = uuid4()
    execution_id = uuid4()
    approval_id = uuid4()
    incident_id = uuid4()
    recommendation_id = uuid4()
    idempotency_key = f"test-{uuid4()}"

    request = RecoveryRequest(
        request_id=request_id,
        service_name=SERVICE,
        capability_id=CAPABILITY_ID,
        incident_id=incident_id,
        recommendation_id=recommendation_id,
        parameters={},
        idempotency_key=idempotency_key,
    )
    context = RecoveryExecutionContext(
        execution_id=execution_id,
        request_id=request_id,
        approval_id=approval_id,
        incident_id=incident_id,
        recommendation_id=recommendation_id,
        service_name=SERVICE,
        capability_id=CAPABILITY_ID,
        idempotency_key=idempotency_key,
        authorized_by="trusted-test-executor",
        authorized_at=datetime.now(timezone.utc),
        policy_version="test-policy-v1",
    )
    return request, context


class FakeAdapter(RecoveryAdapter):
    def __init__(self):
        self.calls = 0
        self.fail = False
        self.slow = False
        self.invalid_execution_id = False
        self.precondition_fail = False
        self.dependency_unavailable = False

    @property
    def adapter_id(self):
        return "fake-payment-adapter"

    @property
    def supported_capabilities(self):
        return (CAPABILITY,)

    def validate_request(self, request, capability):
        assert request.service_name == SERVICE
        assert capability.capability_id == CAPABILITY_ID

    async def validate_preconditions(self, request, context):
        if self.precondition_fail:
            raise RecoveryPreconditionFailedError(
                "Sensitive precondition details"
            )
        if self.dependency_unavailable:
            raise RecoveryDependencyUnavailableError(
                "Sensitive dependency details"
            )

    async def execute(self, request, context):
        self.calls += 1
        if self.slow:
            await asyncio.sleep(1.2)
        if self.fail:
            raise RuntimeError("sensitive internal exception")

        now = datetime.now(timezone.utc)
        return RecoveryResult(
            execution_id=uuid4() if self.invalid_execution_id else context.execution_id,
            request_id=request.request_id,
            service_name=request.service_name,
            capability_id=request.capability_id,
            adapter_id=self.adapter_id,
            outcome=RecoveryOutcome.SUCCEEDED,
            started_at=now,
            completed_at=now,
            result_data={"mode": "simulation"},
        )


def make_service(adapter=None, timeout=2):
    capability_registry = RecoveryCapabilityRegistry()
    capability_registry.register_service(
        ServiceCapabilityRegistration(
            service_name=SERVICE,
            capabilities=(CAPABILITY,),
        )
    )
    adapter_registry = RecoveryAdapterRegistry(capability_registry)
    if adapter is not None:
        adapter_registry.register_adapter(SERVICE, adapter)

    service = RecoveryOrchestrationService(
        capability_registry,
        adapter_registry,
        RecoveryTimeoutConfig(
                timeout_seconds=timeout,
                connection_timeout_seconds=min(10, timeout),
                max_execution_seconds=min(300, timeout),
            ),
    )
    return service


@pytest.mark.asyncio
async def test_successful_recovery_resolves_and_invokes_adapter():
    adapter = FakeAdapter()
    service = make_service(adapter)
    request, context = make_request_and_context()

    result = await service.execute(request, context)

    assert result.outcome == RecoveryOutcome.SUCCEEDED
    assert result.adapter_id == adapter.adapter_id
    assert result.execution_id == context.execution_id
    assert adapter.calls == 1


@pytest.mark.asyncio
async def test_context_mismatch_fails_closed_before_adapter_invocation():
    adapter = FakeAdapter()
    service = make_service(adapter)
    request, context = make_request_and_context()
    altered = context.model_copy(update={"service_name": "other-service"})

    with pytest.raises(RecoveryOrchestrationValidationError):
        await service.execute(request, altered)

    assert adapter.calls == 0


@pytest.mark.asyncio
async def test_missing_adapter_returns_structured_failure():
    service = make_service()
    request, context = make_request_and_context()

    result = await service.execute(request, context)

    assert result.outcome == RecoveryOutcome.FAILED
    assert result.error_code == "ADAPTER_UNAVAILABLE"


@pytest.mark.asyncio
async def test_adapter_exception_returns_sanitized_failure():
    adapter = FakeAdapter()
    adapter.fail = True
    service = make_service(adapter)
    request, context = make_request_and_context()

    result = await service.execute(request, context)

    assert result.outcome == RecoveryOutcome.FAILED
    assert result.error_code == "RECOVERY_ADAPTER_FAILED"
    assert "sensitive" not in result.error_message


@pytest.mark.asyncio
async def test_timeout_returns_failure_and_does_not_retry():
    adapter = FakeAdapter()
    adapter.slow = True
    service = make_service(adapter, timeout=1)
    request, context = make_request_and_context()


    result = await service.execute(request, context)

    assert result.outcome == RecoveryOutcome.FAILED
    assert result.error_code == "RECOVERY_TIMEOUT"
    assert adapter.calls == 1


@pytest.mark.asyncio
async def test_invalid_result_execution_id_is_rejected():
    adapter = FakeAdapter()
    adapter.invalid_execution_id = True
    service = make_service(adapter)
    request, context = make_request_and_context()

    result = await service.execute(request, context)

    assert result.outcome == RecoveryOutcome.FAILED
    assert result.error_code == "RECOVERY_RESULT_INVALID"


@pytest.mark.asyncio
async def test_cancellation_is_propagated():
    adapter = FakeAdapter()
    adapter.slow = True
    service = make_service(adapter)
    request, context = make_request_and_context()

    task = asyncio.create_task(service.execute(request, context))
    await asyncio.sleep(0.01)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert adapter.calls == 1


@pytest.mark.asyncio
async def test_unknown_capability_returns_structured_failure():
    service = make_service()
    request, context = make_request_and_context()
    altered_request = request.model_copy(update={"capability_id": "unknown.operation"})
    altered_context = context.model_copy(update={"capability_id": "unknown.operation"})

    result = await service.execute(altered_request, altered_context)

    assert result.outcome == RecoveryOutcome.FAILED
    assert result.error_code == "CAPABILITY_UNAVAILABLE"

@pytest.mark.asyncio
async def test_unexpected_result_validator_exception_is_sanitized():
    adapter = FakeAdapter()
    service = make_service(adapter)
    request, context = make_request_and_context()

    def broken_validator(result, recovery_request):
        raise ValueError("sensitive internal validation details")

    adapter.validate_result = broken_validator

    result = await service.execute(request, context)

    assert result.outcome == RecoveryOutcome.FAILED
    assert result.error_code == "RECOVERY_RESULT_INVALID"
    assert result.error_message == (
        "The recovery adapter returned an invalid result."
    )
    assert "sensitive" not in result.error_message

@pytest.mark.asyncio
async def test_precondition_failure_prevents_adapter_execution():
    adapter = FakeAdapter()
    adapter.precondition_fail = True
    service = make_service(adapter)
    request, context = make_request_and_context()

    result = await service.execute(request, context)

    assert result.outcome == RecoveryOutcome.FAILED
    assert result.error_code == "RECOVERY_PRECONDITION_FAILED"
    assert "Sensitive" not in result.error_message
    assert adapter.calls == 0


@pytest.mark.asyncio
async def test_unavailable_dependency_returns_structured_failure():
    adapter = FakeAdapter()
    adapter.dependency_unavailable = True
    service = make_service(adapter)
    request, context = make_request_and_context()

    result = await service.execute(request, context)

    assert result.outcome == RecoveryOutcome.FAILED
    assert result.error_code == "RECOVERY_DEPENDENCY_UNAVAILABLE"
    assert "Sensitive" not in result.error_message
    assert adapter.calls == 0
