# Recovery Adapter Interface

## Purpose

The recovery adapter interface defines a common asynchronous contract for
service-specific recovery implementations.

It belongs to Phase 2's generic recovery architecture. It does not implement
real infrastructure recovery.

## Required adapter contract

Every adapter must provide:

- A stable `adapter_id`.
- A non-empty tuple of declared `RecoveryCapability` objects.
- Structured request validation.
- Asynchronous recovery precondition validation.
- Asynchronous execution returning `RecoveryResult`.

The abstract contract is defined in:

`backend/app/telemetry/recovery_adapter_interface.py`

## Lifecycle boundary

The intended adapter interaction is:

1. The trusted orchestration boundary receives a validated request and
   internally constructed execution context.
2. The capability registry confirms the service capability.
3. The adapter registry resolves the adapter.
4. The adapter validates structured request parameters.
5. The adapter checks recovery preconditions.
6. The adapter executes asynchronously.
7. The adapter returns a standardized `RecoveryResult`.
8. The result is checked against the adapter and request identity.

Policy approval and trusted authorization must already have succeeded before
the adapter receives an execution context.

## Failure contracts

- `RecoveryAdapterValidationError`: structured request is invalid.
- `RecoveryPreconditionFailedError`: execution preconditions are not met.
- `RecoveryAdapterContractError`: adapter declaration or returned result
  violates the interface contract.

Operation failures should be represented using the standardized
`RecoveryResult` and `RecoveryError` domain contracts where appropriate.

Exceptions and error messages must not expose secrets or credentials.

## Result identity

`RecoveryResult.adapter_id` is optional for backward compatibility with
existing domain-contract consumers. The adapter interface's `validate_result`
method requires it to match the executing adapter.

The result must also match the original request identifier, service, and
capability. A successful result does not prove restored service health.

## Extension guidance

A future adapter should subclass `RecoveryAdapter`, expose its stable
identifier and capability declarations, and implement all three required
validation/execution methods.

Adapters must not expose arbitrary shell commands or unrestricted
infrastructure operations through request parameters.

## Phase boundary

Phase 2 defines and tests the interface only. Real Order Service and Payment
Service adapters, infrastructure interaction, health verification, and
rollback integration remain outside this milestone.

## P2.7 — Typed Failure Contracts

Adapters can report expected operational failures through typed exceptions:

- `RecoveryPreconditionFailedError`: required safety or operational preconditions were not satisfied. The orchestration service returns `RECOVERY_PRECONDITION_FAILED` and does not proceed with adapter execution.
- `RecoveryDependencyUnavailableError`: the target service or a required dependency is unavailable. The orchestration service returns `RECOVERY_DEPENDENCY_UNAVAILABLE`.

These exceptions are converted into structured, sanitized recovery failures by the orchestration boundary. Adapter exception details and sensitive implementation data must not be exposed to callers.

Unexpected adapter failures remain subject to the generic sanitized adapter-failure handling. A typed failure does not authorize retries. The orchestration service does not automatically retry adapter operations.
