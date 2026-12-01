from datetime import datetime, timezone
from uuid import uuid4

import pytest

from backend.app.telemetry.recovery_domain_schemas import (
    RecoveryCapability,
    RecoveryExecutionContext,
    RecoveryRequest,
    RecoveryResult,
    RecoveryOutcome,
)
from backend.app.telemetry.recovery_adapter_interface import (
    RecoveryAdapter,
    RecoveryAdapterValidationError,
)
from backend.app.telemetry.recovery_capability_registry import (
    RecoveryCapabilityRegistry,
    ServiceCapabilityRegistration,
    UnsupportedRecoveryServiceError,
    UnsupportedRecoveryCapabilityError,
)
from backend.app.telemetry.recovery_adapter_registry import (
    RecoveryAdapterRegistry,
    DuplicateRecoveryAdapterError,
    RecoveryAdapterNotFoundError,
    AmbiguousRecoveryAdapterError,
    AdapterCapabilityMismatchError,
    AdapterRegistrationConflictError,
)


def make_capability(
    capability_id="service.restart",
    operation=None,
):
    return RecoveryCapability(
        capability_id=capability_id,
        operation=operation or capability_id,
        description="Test recovery capability.",
        required_parameters=(),
        optional_parameters=(),
    )


def make_request(service_name="example-service"):
    return RecoveryRequest(
        service_name=service_name,
        capability_id="service.restart",
        incident_id=uuid4(),
        recommendation_id=uuid4(),
        idempotency_key="adapter-registry-test-001",
        parameters={},
    )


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


class ExampleAdapter(RecoveryAdapter):
    def __init__(
        self,
        adapter_id="example.adapter",
        capabilities=None,
    ):
        self._adapter_id = adapter_id
        self._capabilities = capabilities or (
            make_capability(),
        )

    @property
    def adapter_id(self):
        return self._adapter_id

    @property
    def supported_capabilities(self):
        return self._capabilities

    def validate_request(self, request, capability):
        if request.capability_id != capability.capability_id:
            raise RecoveryAdapterValidationError(
                "Capability mismatch."
            )

    async def validate_preconditions(self, request, context):
        if request.service_name != context.service_name:
            raise ValueError("Service context mismatch.")

    async def execute(self, request, context):
        return RecoveryResult(
            execution_id=context.execution_id,
            request_id=request.request_id,
            service_name=request.service_name,
            capability_id=request.capability_id,
            adapter_id=self.adapter_id,
            outcome=RecoveryOutcome.SUCCEEDED,
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            result_data={"test": True},
        )


def make_registries(capabilities=None):
    if capabilities is None:
        capabilities = (make_capability(),)

    capability_registry = RecoveryCapabilityRegistry()
    capability_registry.register_service(
        ServiceCapabilityRegistration(
            service_name="example-service",
            capabilities=capabilities,
        )
    )

    adapter_registry = RecoveryAdapterRegistry(capability_registry)

    return capability_registry, adapter_registry


def test_registry_registers_and_resolves_adapter():
    _, registry = make_registries()
    adapter = ExampleAdapter()

    registry.register_adapter("example-service", adapter)

    resolved = registry.get_adapter(
        "example-service",
        "service.restart",
    )

    assert resolved is adapter


def test_registry_rejects_non_adapter_objects():
    _, registry = make_registries()

    with pytest.raises(TypeError):
        registry.register_adapter("example-service", object())


def test_registry_rejects_blank_service_identity():
    _, registry = make_registries()

    with pytest.raises(ValueError):
        registry.register_adapter(" ", ExampleAdapter())


def test_registry_rejects_unknown_service_registration():
    _, registry = make_registries()

    with pytest.raises(UnsupportedRecoveryServiceError):
        registry.register_adapter("unknown-service", ExampleAdapter())


def test_registry_rejects_duplicate_adapter_identifier():
    _, registry = make_registries()

    registry.register_adapter(
        "example-service",
        ExampleAdapter("shared.adapter"),
    )

    with pytest.raises(DuplicateRecoveryAdapterError):
        registry.register_adapter(
            "example-service",
            ExampleAdapter("shared.adapter"),
        )


def test_registry_rejects_duplicate_adapter_id_across_services():
    capability_registry, _ = make_registries()

    capability_registry.register_service(
        ServiceCapabilityRegistration(
            service_name="second-service",
            capabilities=(make_capability(),),
        )
    )

    registry = RecoveryAdapterRegistry(capability_registry)

    registry.register_adapter(
        "example-service",
        ExampleAdapter("shared.adapter"),
    )

    with pytest.raises(DuplicateRecoveryAdapterError):
        registry.register_adapter(
            "second-service",
            ExampleAdapter("shared.adapter"),
        )


def test_registry_rejects_incompatible_capability_declaration():
    _, registry = make_registries()

    incompatible = ExampleAdapter(
        capabilities=(
            make_capability(
                "service.restart",
                operation="service.stop",
            ),
        )
    )

    with pytest.raises(AdapterCapabilityMismatchError):
        registry.register_adapter("example-service", incompatible)


def test_registry_rejects_unregistered_capability():
    _, registry = make_registries()

    adapter = ExampleAdapter(
        capabilities=(make_capability("service.stop"),)
    )

    with pytest.raises(UnsupportedRecoveryCapabilityError):
        registry.register_adapter("example-service", adapter)


def test_registry_rejects_missing_adapter():
    _, registry = make_registries()

    with pytest.raises(RecoveryAdapterNotFoundError):
        registry.get_adapter(
            "example-service",
            "service.restart",
        )


def test_registry_rejects_ambiguous_resolution():
    _, registry = make_registries()

    registry.register_adapter(
        "example-service",
        ExampleAdapter("adapter.one"),
    )
    registry.register_adapter(
        "example-service",
        ExampleAdapter("adapter.two"),
    )

    with pytest.raises(AmbiguousRecoveryAdapterError):
        registry.get_adapter(
            "example-service",
            "service.restart",
        )


def test_registry_resolves_distinct_capabilities():
    capabilities = (
        make_capability("service.restart"),
        make_capability("service.stop"),
    )
    _, registry = make_registries(capabilities)

    restart_adapter = ExampleAdapter(
        "restart.adapter",
        (capabilities[0],),
    )
    stop_adapter = ExampleAdapter(
        "stop.adapter",
        (capabilities[1],),
    )

    registry.register_adapter("example-service", restart_adapter)
    registry.register_adapter("example-service", stop_adapter)

    assert registry.get_adapter(
        "example-service",
        "service.restart",
    ) is restart_adapter

    assert registry.get_adapter(
        "example-service",
        "service.stop",
    ) is stop_adapter


def test_registry_supports_adapter_lookup():
    _, registry = make_registries()
    adapter = ExampleAdapter()

    registry.register_adapter("example-service", adapter)

    assert registry.supports_adapter("example.adapter")
    assert not registry.supports_adapter("missing.adapter")
    assert not registry.supports_adapter(" ")


def test_registry_lists_adapters_deterministically():
    _, registry = make_registries()

    second = ExampleAdapter("zeta.adapter")
    first = ExampleAdapter("alpha.adapter")

    registry.register_adapter("example-service", second)
    registry.register_adapter("example-service", first)

    assert registry.list_adapters() == (first, second)


def test_registry_can_filter_adapters_by_service():
    capability_registry, _ = make_registries()

    capability_registry.register_service(
        ServiceCapabilityRegistration(
            service_name="second-service",
            capabilities=(make_capability(),),
        )
    )

    registry = RecoveryAdapterRegistry(capability_registry)

    first = ExampleAdapter("first.adapter")
    second = ExampleAdapter("second.adapter")

    registry.register_adapter("example-service", first)
    registry.register_adapter("second-service", second)

    assert registry.list_adapters("example-service") == (first,)


def test_registry_rejects_adapter_declaration_changes():
    _, registry = make_registries()
    adapter = ExampleAdapter()

    registry.register_adapter("example-service", adapter)

    adapter._adapter_id = "changed.adapter"

    with pytest.raises(AdapterRegistrationConflictError):
        registry.get_adapter(
            "example-service",
            "service.restart",
        )

