# Order Service Recovery Control Contract

**Contract ID:** TRACERCA-ORDER-RECOVERY-001
**Version:** 1.0 — PROPOSED
**Status:** Awaiting testbed-owner approval
**Milestone:** PH3.3 — Order Service Recovery Adapter

## 1. Purpose

Provide a narrowly scoped, authenticated control operation that restores
the Order Service Payment Service dependency URL to a trusted baseline.

This contract targets the known dependency-configuration failure in which
the Order Service points to an invalid Payment Service address.

It does not provide process restart, arbitrary configuration changes,
or general-purpose remote command execution.

## 2. Endpoint

- Method: POST
- Path: /internal/recovery/restore-payment-dependency
- Authentication: Authorization: Bearer <dedicated-secret>
- Idempotency: Idempotency-Key: <unique-key>
- Request body: Empty JSON object or no body, as agreed by the implementation.

## 3. Trusted configuration

The Order Service owner must configure:

- PAYMENT_SERVICE_URL: active dependency URL.
- PAYMENT_SERVICE_URL_BASELINE: trusted recovery destination.
- ORDER_SERVICE_RECOVERY_TOKEN: dedicated control-plane secret.

The baseline must be independently configured and validated at startup.

The recovery endpoint must never accept a caller-supplied destination URL.

The endpoint must be disabled when the baseline or recovery credential
is missing or invalid.

## 4. Recovery behavior

On an authenticated request, the service must:

1. Validate the recovery credential.
2. Validate the idempotency key.
3. Verify that the trusted baseline is configured.
4. Restore the active Payment Service URL to the trusted baseline.
5. Apply the update atomically.
6. Return a structured operation result.
7. Return the same logical result for a repeated idempotency key.

The operation must not execute shell commands, spawn processes, restart
the application, or modify arbitrary environment variables.

## 5. Successful response

The response must be a JSON object containing:

- operation_id
- service
- action
- status
- config_revision

Example response:

{
  "operation_id": "server-generated-operation-id",
  "service": "order-service",
  "action": "restore_payment_dependency",
  "status": "applied",
  "config_revision": 2
}

The response must not expose credentials or internal secrets.

## 6. Failure behavior

The endpoint must reject:

- Missing or invalid authentication.
- Missing or malformed idempotency keys.
- Missing or invalid trusted baseline configuration.
- Unsupported methods and unexpected request fields.

Failures must return safe error responses without exposing secrets.

## 7. Concurrency and idempotency

Concurrent recovery requests must not corrupt active configuration.

Idempotency records must be scoped to the recovery operation.
A repeated key must not cause repeated side effects.

The implementation owner must define the idempotency retention policy.

## 8. Operational boundaries

This operation restores dependency configuration only.

It does not:
- Restart a crashed Order Service process.
- Guarantee Payment Service availability.
- Prove that order creation succeeds.
- Replace post-recovery health verification.
- Bypass TraceRCA approval or authorization.

TraceRCA must verify service health and business functionality separately.

## 9. TraceRCA integration requirements

The adapter must:

- Implement the existing RecoveryAdapter interface.
- Declare an exact registered capability.
- Use the configured RecoveryServiceClient.
- Receive a trusted RecoveryExecutionContext.
- Never accept arbitrary endpoint paths or destination URLs.
- Propagate timeout and unknown-outcome conditions safely.
- Return a RecoveryResult tied to the trusted execution and request IDs.

## 10. Approval and implementation status

This document is a proposed contract, not confirmation that the endpoint
already exists.

The testbed owner must approve the contract and implement the control
endpoint before real end-to-end adapter execution can be verified.

**Current status: CONTRACT PROPOSED — NOT YET IMPLEMENTED**

## Additional implementation requirements

The current testbed reads `PAYMENT_SERVICE_URL` into a module-level
configuration value. Changing the process environment after import will
not reliably update the value used by the Order Service. The owner-side
implementation must introduce a guarded runtime configuration object
that the order creation path reads dynamically and that recovery updates
atomically.

Idempotency must be implemented by the testbed endpoint. An in-memory
deduplication cache only protects the lifetime of that process; durable
deduplication across restarts requires persistent idempotency records.
The adapter does not assume exactly-once execution.

The endpoint remains proposed until the testbed owner approves and
implements it. Adapter unit tests use an HTTP mock and do not establish
real testbed recovery.
