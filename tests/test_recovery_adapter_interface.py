from datetime import datetime, timezone
from uuid import uuid4

import pytest

from backend.app.telemetry.recovery_domain_schemas import (
    RecoveryCapability,
    RecoveryExecutionContext,
    RecoveryOutcome,
    RecoveryRequest,
    RecoveryResult,
)
from backend.app.telemetry.recovery_adapter_interface import (
    RecoveryAdapter,
    RecoveryAdapterContractError,
    RecoveryAdapterValidationError,
    RecoveryPreconditionFailedError,
)


def make_capability(capability_id="service.restart"):
    return RecoveryCapability(
        capability_id=capability_id,
        operation=capability_id,
        description="Declared test recovery operation.",
        required_parameters=(),
        optional_parameters=(),
    )


def make_request(**overrides):
    data = {
        "service_name": "example-service",
        "capability_id": "service.restart",
        "incident_id": uuid4(),
        "recommendation_id": uuid4(),
        "idempotency_key": "adapter-test-key-001",
        "parameters": {},
    }
    data.update(overrides)
    return RecoveryRequest(**data)


def make_context(request):
    return RecoveryExecutionContext(
        execution_id=uuid4(),
        request_id=request.request_id,
        approval_id=uuid4(),
        incident_id=request.incident_id,
        recommendation_id=request.recommendation_id,
        service_name=request.service_name,
        capability_id=request.capability_id,
        idempotency_key=request.idempotency_key,
        authorized_by="test-operator",
        authorized_at=datetime.now(timezone.utc),
        policy_version="test-policy-v1",
    )


def make_result(request, adapter_id="example.adapter", **overrides):
    data = {
        "execution_id": uuid4(),
        "request_id": request.request_id,
        "service_name": request.service_name,
        "capability_id": request.capability_id,
        "adapter_id": adapter_id,
        "outcome": RecoveryOutcome.SUCCEEDED,
        "started_at": datetime.now(timezone.utc),
        "completed_at": datetime.now(timezone.utc),
        "result_data": {"mode": "test"},
    }
    data.update(overrides)
    return RecoveryResult(**data)


class ExampleAdapter(RecoveryAdapter):
    def __init__(
        self,
        adapter_id="example.adapter",
        capabilities=None,
    ):
        self._adapter_id = adapter_id
        self._capabilities = (
            (make_capability(),)
            if capabilities is None
            else capabilities
        )

    @property
    def adapter_id(self):
        return self._adapter_id

    @property
    def supported_capabilities(self):
        return self._capabilities

    def validate_request(self, request, capability):
        if request.capability_id != capability.capability_id:
            raise RecoveryAdapterValidationError("Capability mismatch.")

    async def validate_preconditions(self, request, context):
        if request.service_name != context.service_name:
            raise RecoveryPreconditionFailedError("Service context mismatch.")

    async def execute(self, request, context):
        return make_result(request, adapter_id=self.adapter_id)


def test_adapter_is_abstract():
    with pytest.raises(TypeError):
        RecoveryAdapter()


def test_concrete_adapter_declaration_is_valid():
    adapter = ExampleAdapter()

    adapter.validate_adapter_declaration()

    assert adapter.adapter_id == "example.adapter"
    assert adapter.supports_capability("service.restart")
    assert not adapter.supports_capability("service.stop")


def test_adapter_rejects_invalid_identifier():
    adapter = ExampleAdapter(adapter_id="invalid adapter id")

    with pytest.raises(RecoveryAdapterContractError):
        adapter.validate_adapter_declaration()


def test_adapter_rejects_empty_capability_declaration():
    adapter = ExampleAdapter(capabilities=())

    with pytest.raises(RecoveryAdapterContractError):
        adapter.validate_adapter_declaration()


def test_adapter_rejects_duplicate_capability_declarations():
    capability = make_capability()
    adapter = ExampleAdapter(capabilities=(capability, capability))

    with pytest.raises(RecoveryAdapterContractError):
        adapter.validate_adapter_declaration()


def test_adapter_rejects_invalid_capability_declaration():
    adapter = ExampleAdapter(capabilities=("service.restart",))

    with pytest.raises(RecoveryAdapterContractError):
        adapter.validate_adapter_declaration()


def test_adapter_validates_structured_request():
    adapter = ExampleAdapter()
    request = make_request()

    adapter.validate_request(request, make_capability())


def test_adapter_can_reject_invalid_request():
    adapter = ExampleAdapter()
    request = make_request(capability_id="service.stop")

    with pytest.raises(RecoveryAdapterValidationError):
        adapter.validate_request(request, make_capability())


@pytest.mark.asyncio
async def test_adapter_precondition_contract():
    adapter = ExampleAdapter()
    request = make_request()
    context = make_context(request)

    await adapter.validate_preconditions(request, context)


@pytest.mark.asyncio
async def test_adapter_precondition_failure_is_explicit():
    adapter = ExampleAdapter()
    request = make_request()
    context = make_context(request).model_copy(
        update={"service_name": "different-service"}
    )

    with pytest.raises(RecoveryPreconditionFailedError):
        await adapter.validate_preconditions(request, context)


@pytest.mark.asyncio
async def test_adapter_execution_returns_standardized_result():
    adapter = ExampleAdapter()
    request = make_request()
    context = make_context(request)

    result = await adapter.execute(request, context)

    assert isinstance(result, RecoveryResult)
    assert result.outcome == RecoveryOutcome.SUCCEEDED


def test_adapter_accepts_matching_result():
    adapter = ExampleAdapter()
    request = make_request()
    result = make_result(request)

    assert adapter.validate_result(result, request) == result


def test_adapter_rejects_result_with_wrong_adapter_identity():
    adapter = ExampleAdapter()
    request = make_request()
    result = make_result(request, adapter_id="different.adapter")

    with pytest.raises(RecoveryAdapterContractError):
        adapter.validate_result(result, request)


def test_adapter_rejects_result_for_different_request():
    adapter = ExampleAdapter()
    request = make_request()
    result = make_result(request, request_id=uuid4())

    with pytest.raises(RecoveryAdapterContractError):
        adapter.validate_result(result, request)


def test_adapter_rejects_result_without_adapter_identity():
    adapter = ExampleAdapter()
    request = make_request()
    result = make_result(request, adapter_id=None)

    with pytest.raises(RecoveryAdapterContractError):
        adapter.validate_result(result, request)
