# Recovery Capability Registry

## Purpose

The Recovery Capability Registry maps service identities to the recovery
capabilities those services declare as technically supported.

It is part of Phase 2's generic recovery domain architecture.

## Responsibilities

- Register validated service capability declarations.
- Resolve a capability for a specific service.
- List capabilities exposed by a service.
- Check service and capability support.
- Reject unknown services and unsupported capabilities.
- Reject duplicate service registrations.
- Return deterministic service listings.

The registry does not execute operations, validate remediation policy,
approve recommendations, or grant execution authorization.

Existing policy validation, human approval, trusted authorization, and
remediation execution safeguards remain authoritative.

## Capability and operation identifiers

A capability reuses the `RecoveryCapability` domain contract.

Each declaration includes:

- `capability_id`: stable identifier used for lookup.
- `operation`: extensible operation identifier describing the technical action.
- `description`: human-readable explanation.
- `required_parameters`: required structured input names.
- `optional_parameters`: optional structured input names.

Operation identifiers are intentionally extensible strings rather than a
closed enum. Adding a new operation does not require changing a central enum.

Identifiers should be stable, namespaced where useful, and should not contain
executable commands or arbitrary shell instructions.

## Registering a service

Example:

```python
from backend.app.telemetry.recovery_domain_schemas import RecoveryCapability
from backend.app.telemetry.recovery_capability_registry import (
    RecoveryCapabilityRegistry,
    ServiceCapabilityRegistration,
)

registry = RecoveryCapabilityRegistry()

registration = ServiceCapabilityRegistration(
    service_name="example-service",
    capabilities=(
        RecoveryCapability(
            capability_id="service.restart",
            operation="service.restart",
            description="Request a controlled service restart.",
            required_parameters=(),
            optional_parameters=("reason",),
        ),
        RecoveryCapability(
            capability_id="service.health-check",
            operation="service.health-check",
            description="Request a service health assessment.",
            required_parameters=(),
            optional_parameters=(),
        ),
    ),
)

registry.register_service(registration)
```

The example declares capabilities only. It does not connect to or modify
a real service.

## Lookup

```python
capability = registry.get_capability(
    "example-service",
    "service.restart",
)

all_capabilities = registry.get_service_capabilities("example-service")
```

Unknown services raise `UnsupportedRecoveryServiceError`.
Unsupported capabilities raise `UnsupportedRecoveryCapabilityError`.
Repeated service registration raises `DuplicateServiceRegistrationError`.

A registration is atomic: validation occurs before the registry is mutated.
Existing registrations cannot be silently replaced.

## Extension guidance

A future service integration should:

1. Define stable service and capability identifiers.
2. Declare its supported operations using `RecoveryCapability`.
3. Create a `ServiceCapabilityRegistration`.
4. Register it with the application-owned registry.
5. Implement the corresponding recovery adapter in the adapter layer.
6. Add tests for registration, lookup, and unsupported operations.

Capability registration alone does not make an operation executable.
Adapter resolution and the existing trusted authorization boundary remain
separate requirements.

## Implementation boundary

This registry is in-memory and application-scoped. It performs no database
writes, network calls, infrastructure changes, or recovery execution.
Real service integrations are deferred to Phase 3.
