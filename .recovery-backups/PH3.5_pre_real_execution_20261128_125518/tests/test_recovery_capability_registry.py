import pytest
from pydantic import ValidationError

from backend.app.telemetry.recovery_domain_schemas import RecoveryCapability
from backend.app.telemetry.recovery_capability_registry import (
    DuplicateServiceRegistrationError,
    RecoveryCapabilityRegistry,
    ServiceCapabilityRegistration,
    UnsupportedRecoveryCapabilityError,
    UnsupportedRecoveryServiceError,
)


def make_capability(capability_id="service.restart", **overrides):
    data = {
        "capability_id": capability_id,
        "operation": "service.restart",
        "description": "Restart a service through an approved adapter.",
        "required_parameters": (),
        "optional_parameters": (),
    }
    data.update(overrides)
    return RecoveryCapability(**data)


def make_registration(service_name="example-service", capabilities=None):
    if capabilities is None:
        capabilities = (make_capability(),)
    return ServiceCapabilityRegistration(
        service_name=service_name,
        capabilities=capabilities,
    )


def test_registration_accepts_valid_service_and_capabilities():
    registration = make_registration()

    assert registration.service_name == "example-service"
    assert registration.capabilities[0].capability_id == "service.restart"


def test_registration_rejects_invalid_service_identity():
    with pytest.raises(ValidationError):
        make_registration(service_name="invalid service name")


def test_registration_requires_at_least_one_capability():
    with pytest.raises(ValidationError):
        make_registration(capabilities=())


def test_registration_rejects_duplicate_capability_ids():
    capability = make_capability()

    with pytest.raises(ValidationError):
        make_registration(capabilities=(capability, capability))


def test_registration_is_immutable():
    registration = make_registration()

    with pytest.raises(ValidationError):
        registration.service_name = "changed-service"


def test_registry_registers_and_resolves_capability():
    registry = RecoveryCapabilityRegistry()
    registration = make_registration()

    registry.register_service(registration)

    resolved = registry.get_capability(
        "example-service", "service.restart"
    )
    assert resolved == registration.capabilities[0]


def test_registry_returns_all_service_capabilities():
    registry = RecoveryCapabilityRegistry()
    capabilities = (
        make_capability("service.restart"),
        make_capability("service.health-check"),
    )
    registry.register_service(make_registration(capabilities=capabilities))

    assert registry.get_service_capabilities("example-service") == capabilities


def test_registry_rejects_unknown_service():
    registry = RecoveryCapabilityRegistry()

    with pytest.raises(UnsupportedRecoveryServiceError):
        registry.get_capability("unknown-service", "service.restart")


def test_registry_rejects_unsupported_capability():
    registry = RecoveryCapabilityRegistry()
    registry.register_service(make_registration())

    with pytest.raises(UnsupportedRecoveryCapabilityError):
        registry.get_capability("example-service", "service.scale")


def test_registry_rejects_duplicate_service_registration():
    registry = RecoveryCapabilityRegistry()
    registration = make_registration()
    registry.register_service(registration)

    with pytest.raises(DuplicateServiceRegistrationError):
        registry.register_service(registration)


def test_duplicate_registration_does_not_overwrite_existing_capabilities():
    registry = RecoveryCapabilityRegistry()
    original = make_registration()
    replacement = make_registration(
        capabilities=(make_capability("service.stop"),)
    )
    registry.register_service(original)

    with pytest.raises(DuplicateServiceRegistrationError):
        registry.register_service(replacement)

    assert registry.get_service_capabilities("example-service") == (
        make_capability(),
    )


def test_registry_supports_service_and_capability_checks():
    registry = RecoveryCapabilityRegistry()
    registry.register_service(make_registration())

    assert registry.supports_service("example-service")
    assert not registry.supports_service("unknown-service")
    assert registry.supports_capability(
        "example-service", "service.restart"
    )
    assert not registry.supports_capability(
        "example-service", "service.scale"
    )


def test_registry_lists_services_deterministically():
    registry = RecoveryCapabilityRegistry()
    registry.register_service(make_registration("zeta-service"))
    registry.register_service(make_registration("alpha-service"))

    assert registry.list_services() == (
        "alpha-service",
        "zeta-service",
    )


def test_registry_rejects_invalid_registration_object():
    registry = RecoveryCapabilityRegistry()

    with pytest.raises(TypeError):
        registry.register_service({"service_name": "example-service"})


def test_registry_does_not_share_capabilities_between_services():
    registry = RecoveryCapabilityRegistry()
    registry.register_service(make_registration("service-a"))
    registry.register_service(
        make_registration(
            "service-b",
            (make_capability("service.stop"),),
        )
    )

    assert registry.supports_capability("service-a", "service.restart")
    assert not registry.supports_capability("service-a", "service.stop")
    assert registry.supports_capability("service-b", "service.stop")


def test_registry_rejects_blank_service_lookup():
    registry = RecoveryCapabilityRegistry()

    with pytest.raises(UnsupportedRecoveryServiceError):
        registry.get_service_capabilities(" ")
