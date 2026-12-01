# PH3.3 — Order Service Recovery Adapter

## TraceRCA-side implementation

- Added a dedicated authenticated Order Service recovery client.
- Added fixed Bearer authentication and Idempotency-Key headers.
- Added the Order Service recovery adapter.
- Added strict request, trusted-context and response validation.
- Added explicit capability and adapter registration.
- Added mock-transport unit tests.
- Existing generic RecoveryServiceClient was preserved.

## Integration status

The endpoint `POST /internal/recovery/restore-payment-dependency`
is a proposed testbed-owner contract. It is not confirmed to exist in
the current testbed.

The adapter has not been verified against a real Order Service endpoint.
No real recovery or infrastructure health claim is made.

Timeouts are treated as ambiguous external outcomes. Automatic retries
are not performed.

## Configuration

Configure `ORDER_SERVICE_BASE_URL` and `ORDER_SERVICE_RECOVERY_TOKEN`
in the TraceRCA backend environment. Never commit the actual token.

## Next milestone

PH3.4 — Payment Service Recovery Adapter.
