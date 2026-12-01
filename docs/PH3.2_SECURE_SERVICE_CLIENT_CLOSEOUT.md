# PH3.2 — Secure Service Client Architecture

## Scope

Build a bounded asynchronous HTTP transport layer for future Order
Service and Payment Service recovery adapters.

## Implementation

- HTTPX asynchronous client.
- Explicit Order and Payment base URL configuration.
- Configurable connection, read, write and pool timeouts.
- Explicit operation registry.
- GET and POST methods only.
- Base URL and relative path validation.
- Loopback-only HTTP; HTTPS required for remote services.
- Redirects disabled.
- Automatic retries disabled.
- JSON object response validation.
- Safe HTTP and network error handling.
- Ambiguous external outcomes marked on timeout and connection errors.
- Settings-backed client factory.
- No caller-supplied arbitrary URL, path, method or headers.

## Verification

| Check | Result |
|---|---|
| Python compilation | PASS |
| Secure client tests | PASS |
| Recovery architecture tests | PASS |
| Full project regression | FAIL |
| Git diff check | Exit code 2 |

## External integration limitations

The Order and Payment recovery-control API contracts have not yet
been confirmed.

The following remain prerequisites for real service adapters:

- Recovery-control endpoints.
- Authentication contract.
- Request and response schemas.
- Idempotency guarantees.
- Safe execution semantics.

No actual service recovery is claimed by this client.

## Security boundary

This client is transport only. It does not authorize an operator,
approve a recommendation, select a remediation action, or establish
that infrastructure is healthy.

Real recovery must remain behind the existing trusted approval,
policy, authorization and execution lifecycle.

## Scope exclusions

- Order Service adapter: PH3.3.
- Payment Service adapter: PH3.4.
- Real execution integration: PH3.5.
- Rollback and post-recovery verification: later milestones.

## Closeout decision

Implementation and verification results are recorded above.
Formal PH3.2 completion requires review of the test results and
confirmation that all required external contracts are available.

---

## Final Closure — PH3.2 Secure Service Client Architecture

**Status: COMPLETED**

**Closure date:** 28 November 2026

### 1. Implementation completed

The secure service-client foundation has been implemented with the following capabilities:

- Asynchronous HTTP communication using HTTPX.
- Explicit operation registry restricting permitted HTTP methods and paths.
- Separate configuration for Order Service and Payment Service base URLs.
- URL and path validation, including traversal and repeated URL-decoding protection.
- HTTPS enforcement for remote service endpoints.
- HTTP-only communication restricted to loopback addresses.
- Redirects disabled.
- Environment proxy inheritance disabled.
- Bounded connect, read, write, and pool timeouts.
- Safe handling of connection failures and timeouts.
- Explicit indication of potentially unknown external execution outcomes.
- HTTP error handling that avoids exposing response bodies.
- JSON object response validation.
- A dedicated factory for creating Order and Payment service clients.
- No arbitrary caller-controlled HTTP methods, paths, or headers.

### 2. Configuration completed

The following settings were added:

- `order_service_base_url`
- `payment_service_base_url`
- `recovery_service_connect_timeout_seconds`
- `recovery_service_read_timeout_seconds`
- `recovery_service_write_timeout_seconds`
- `recovery_service_pool_timeout_seconds`

### 3. Verification evidence

| Verification | Result |
|---|---|
| Python compilation | PASS |
| Recovery service client tests | 43 passed |
| Existing recovery architecture tests | 185 passed |
| Complete tests directory regression | 844 passed |
| PH3.2 file whitespace checks | PASS |
| Full regression duration | 24.47 seconds |

**Full regression command:**

`python -m pytest .\tests -q`

**Result:** 844 passed, 17 warnings.

The warnings are deprecation warnings and did not cause test failures.

### 4. Regression collection note

A previous repository-root invocation using `python -m pytest . -q` attempted to collect `inspection/testbed-file-structure.txt`, which is UTF-16 LE encoded.

The project configuration specifies `testpaths = ["tests"]`. The explicit tests-directory regression completed successfully with all 844 tests passing.

### 5. Security and architectural boundaries

- The client provides secure transport; it does not independently authorize remediation.
- Existing approval, policy validation, execution authorization, and trusted execution-context requirements remain in force.
- No independent recovery endpoint bypassing the existing authorization lifecycle was introduced.
- No arbitrary shell commands, subprocess execution, or process manipulation were introduced.
- No automatic retry is performed after an outcome-unknown timeout.
- A successful client operation is not independent proof that a service has recovered.
- No unverified recovery-control endpoint or authentication contract has been assumed.

### 6. Known integration prerequisites

The Order Service and Payment Service recovery-control contracts have not yet been confirmed.

Their recovery endpoints, authentication requirements, request/response schemas, idempotency behavior, and safe recovery semantics must be established during the corresponding adapter milestones.

This milestone does not claim that real Order or Payment Service recovery has been implemented.

### 7. Final milestone decision

PH3.2 Secure Service Client Architecture is formally closed.

The secure transport foundation and its tests are complete. The project can proceed to PH3.3 — Order Service Recovery Adapter.

**Final status: COMPLETED — VERIFIED**
