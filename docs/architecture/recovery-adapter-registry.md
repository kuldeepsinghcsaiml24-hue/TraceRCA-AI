# Recovery Adapter Registry

## Purpose

The adapter registry resolves a registered recovery adapter using a service
identity and a recovery capability identifier.

Implementation:

`backend/app/telemetry/recovery_adapter_registry.py`

## Registration

An adapter is registered against a service identity.

Registration validates:

- The object implements the `RecoveryAdapter` interface.
- Its adapter declaration is valid.
- Its adapter identifier is unique across the registry.
- Every declared capability exists for the target service.
- Each declared capability exactly matches the service capability contract.

An adapter cannot register a capability that the service capability registry
does not declare.

## Resolution

Resolution uses both:

- `service_name`
- `capability_id`

The service capability registry first confirms that the requested service and
capability are valid.

The adapter registry then requires exactly one matching adapter.

- No match raises `RecoveryAdapterNotFoundError`.
- Multiple matches raise `AmbiguousRecoveryAdapterError`.
- Registration order is never used as a selection strategy.

## Duplicate and conflicting registrations

Adapter identifiers are unique across the registry.

The registry also snapshots adapter identity and capability declarations.
If an adapter changes its declaration after registration, resolution fails
with `AdapterRegistrationConflictError`.

Multiple distinct adapters may declare the same service capability. This
allows the registry to detect ambiguity explicitly and fail closed rather
than silently selecting an implementation.

## Security boundary

The adapter registry performs technical resolution only.

It does not:

- Approve a remediation recommendation.
- Grant trusted execution authorization.
- Replace the existing strategy-to-handler allowlist.
- Execute recovery operations.
- Bypass policy validation or human approval.

The registry is an application-level component and introduces no database
migration or infrastructure-changing operation.

## Verification

Focused tests are maintained in:

`tests/test_recovery_adapter_registry.py`
