# Recovery Orchestration Service

## Purpose

The recovery orchestration service coordinates a generic recovery request
through the service capability registry and adapter registry. It is a
technical execution boundary, not an authorization or approval boundary.

## Flow

1. Receive a structured `RecoveryRequest` and internally trusted
   `RecoveryExecutionContext`.
2. Verify request identity fields against the trusted context.
3. Resolve the service capability.
4. Resolve exactly one compatible adapter.
5. Validate adapter request parameters.
6. Validate recovery preconditions.
7. Execute under the configured timeout.
8. Validate the standardized adapter result.
9. Return a structured `RecoveryResult`.

## Trust and safety boundaries

- The trusted context must be constructed internally after the existing
  approval, policy, and execution authorization checks.
- The service does not accept client-supplied authorization claims.
- The existing remediation execution service remains authoritative for
  approval, policy, allowlist, idempotency, persistence, and lifecycle.
- Missing capabilities and adapters fail closed.
- Adapter execution and result-validation exceptions are sanitized; raw exception text is not returned.
- Timeouts return a failure stating that the final infrastructure effect
  is unknown.
- Cancellation propagates to the caller. Cancellation does not prove that
  an external side effect did not occur.
- No automatic retries are performed.
- No real infrastructure integration is introduced by this service.
- A successful adapter result does not prove target service health.
  Post-recovery health verification remains separate.

## Dependency injection

The capability registry, adapter registry, and timeout configuration are
provided to the service constructor. The service does not silently create
registrations or global mutable registry state.

## Result semantics

The service returns `RecoveryResult` for adapter success and structured
operational failures. Invalid trusted-context relationships raise
`RecoveryOrchestrationValidationError` before adapter invocation.

## Phase boundary

This implementation is generic orchestration only. The existing simulated
handler remains simulation-only. No database migration or real service
recovery is part of this milestone.

## P2.7 — Reliability and Safety Controls

The generic recovery orchestration boundary applies the following reliability and safety rules:

- **Execution timeout:** The configured recovery timeout bounds the adapter precondition and execution sequence. Timeout produces `RECOVERY_TIMEOUT`. A timeout does not establish whether an external operation had an effect.
- **Precondition rejection:** An adapter raising `RecoveryPreconditionFailedError` produces `RECOVERY_PRECONDITION_FAILED`. Adapter execution is not continued after a failed precondition.
- **Unavailable dependency:** An adapter raising `RecoveryDependencyUnavailableError` produces `RECOVERY_DEPENDENCY_UNAVAILABLE`.
- **Adapter failure:** Unexpected adapter execution failures are returned as sanitized `RECOVERY_ADAPTER_FAILED` results.
- **Fail-closed behavior:** Unknown capabilities, unavailable adapters, invalid trusted context, and unsupported operations do not proceed to execution.
- **Retry policy:** The orchestration service does not automatically retry. `RecoveryError.retryable` is advisory only and does not authorize a retry. Non-idempotent operations must not be automatically retried unless repeat safety is explicitly established.
- **Duplicate execution:** The generic orchestration boundary does not replace the existing remediation execution service's persisted execution-state and idempotency protections. The existing authorization and execution lifecycle remains authoritative.
- **Cancellation:** Cancellation propagates to the caller. Cancellation does not prove that an external operation had no effect.
- **Result meaning:** A successful adapter result means the adapter reports completion. It does not prove that the target service is healthy or that infrastructure state has changed.
- **Simulation boundary:** The existing simulated remediation handler remains simulation-only. No real infrastructure recovery or service-specific recovery integration is introduced by P2.7.

These controls do not introduce automatic retries, real infrastructure operations, or a new authorization path.
