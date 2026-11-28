# ADR-002: Generic Recovery Adapter Architecture

- **Project:** TraceRCA AI
- **Date:** 28 November 2026
- **Status:** Proposed — pending implementation and verification
- **Phase:** Phase 2 — Generic Recovery Adapter Architecture
- **Milestone:** P2.1 — Recovery Architecture Inspection

## 1. Context

TraceRCA AI already contains a remediation workflow that connects RCA recommendations to policy validation, human approval, trusted execution authorization, execution records, and controlled execution handlers.

The existing implementation includes:

- Remediation recommendation and strategy models.
- Policy evaluation and strategy allowlisting.
- Human approval workflow.
- Trusted authentication and authorization.
- Execution persistence and lifecycle state management.
- An execution handler registry.
- A simulation-only service recovery handler.
- Existing health verification and rollback components.

The current execution handler architecture is remediation-specific. It does not yet provide a generic service capability model or a reusable adapter architecture for multiple independently recoverable services.

The project requires a service-independent recovery architecture that can support different service types without requiring changes to the core recovery orchestration whenever a new service adapter is introduced.

Phase 2 establishes this architecture and its contracts. Real infrastructure recovery integrations are explicitly deferred to Phase 3.

## 2. Problem Statement

The existing handler registry resolves a handler identifier, but it does not provide a complete generic recovery abstraction.

The architecture needs to answer:

1. Which service is the recovery target?
2. Does the target service support recovery?
3. Which recovery capabilities does that service expose?
4. Which adapter implements the requested capability?
5. Are the requested recovery parameters valid?
6. Are the adapter's preconditions satisfied?
7. How is execution represented consistently across different adapters?
8. How are timeouts, failures, and unsafe retries handled?
9. How can future adapters be added without modifying the core orchestration service?

These responsibilities must be separated from policy validation, human approval, and trusted authorization.

## 3. Architectural Decision

TraceRCA will introduce a generic recovery adapter architecture consisting of the following components:

1. Recovery Domain Contracts
2. Service Capability Registry
3. Recovery Adapter Interface
4. Adapter Registry
5. Recovery Orchestration Service
6. Reliability and Safety Controls

The new architecture will be implemented as a separate recovery domain layer.

It will integrate with the existing remediation workflow through a controlled orchestration boundary.

The existing remediation authorization and execution safeguards remain authoritative.

## 4. Target Architecture

The intended execution flow is:

1. RCA produces a remediation recommendation.
2. Existing policy validation evaluates the recommendation.
3. An eligible recommendation proceeds through the existing human approval workflow.
4. A trusted principal authorizes execution.
5. The existing remediation execution boundary validates the authorized execution request.
6. The Recovery Orchestration Service receives a validated recovery request and execution context.
7. The Service Capability Registry determines whether the target service supports the requested capability.
8. The Adapter Registry resolves the appropriate registered adapter.
9. The adapter validates its inputs and recovery preconditions.
10. The adapter executes through the common recovery interface when a real integration is available.
11. The orchestration service returns a standardized recovery result.

The conceptual flow is:

RCA Recommendation
→ Policy Validation
→ Human Approval
→ Trusted Execution Authorization
→ Existing Remediation Execution Boundary
→ Recovery Orchestration Service
→ Service Capability Registry
→ Adapter Registry
→ Service-Specific Recovery Adapter
→ Standardized Recovery Result

The recovery adapter architecture must not bypass the existing authorization workflow.

## 5. Recovery Domain Contracts

The generic recovery layer will define separate domain contracts.

These contracts will be independent of the existing remediation database models.

### 5.1 Recovery Request

Represents a request to recover a target service.

It should identify:

- Recovery request identifier.
- Target service identifier.
- Requested capability identifier.
- Associated incident and execution context where available.
- Validated structured recovery parameters.
- Request metadata.

Natural-language recommendation text must never be interpreted as an executable command.

### 5.2 Recovery Execution Context

Provides the adapter with trusted execution context.

It may contain:

- Recovery request identifier.
- Execution identifier.
- Incident identifier.
- Recommendation identifier.
- Target service identity.
- Idempotency key.
- Execution metadata.

The context must be constructed by trusted backend orchestration, not accepted as an arbitrary client-supplied authorization object.

### 5.3 Service Capability

Describes a recovery capability supported by a service.

It should identify:

- Service identity.
- Capability identifier.
- Supported operation.
- Capability metadata.
- Availability or registration state where applicable.

Capabilities describe technical support. They do not grant authorization.

### 5.4 Recovery Result

All adapters must return a standardized result contract.

The result should communicate:

- Recovery request identifier.
- Target service.
- Adapter identifier.
- Capability identifier.
- Execution outcome.
- Start and completion metadata where available.
- Structured result data.
- Structured error information when applicable.

A result must distinguish successful execution from failure, rejection, timeout, or unsupported recovery.

A successful adapter response must not automatically be treated as proof of restored service health.

Independent health verification remains a separate responsibility.

## 6. Service Capability Registry

A Service Capability Registry will maintain the relationship between services and supported recovery capabilities.

Responsibilities:

- Register supported service capabilities.
- Resolve capabilities for a target service.
- Determine whether a requested operation is supported.
- Reject unknown services or unsupported capabilities.
- Prevent conflicting or duplicate registrations.
- Provide deterministic capability lookup.

The registry must not execute recovery operations.

The registry must not grant policy permission or execution authorization.

Adding a capability must not silently make that capability executable for an unapproved recommendation.

## 7. Recovery Adapter Interface

Every recovery adapter must implement a common interface.

The interface must support:

- A stable adapter identifier.
- Declared supported capabilities.
- Structured request validation.
- Recovery precondition validation.
- Asynchronous execution.
- Standardized recovery results.
- Structured failure reporting.

Adapters must not expose arbitrary shell commands or unrestricted infrastructure operations through generic request parameters.

Service-specific implementation details must remain inside their corresponding adapters.

A new adapter should be addable through registration without changing the core orchestration service.

## 8. Adapter Registry and Resolution

The Adapter Registry will manage registered recovery adapters.

Responsibilities:

- Register adapters.
- Resolve adapters using capability identifiers.
- Support deterministic service-specific adapter selection.
- Reject missing adapter registrations.
- Reject ambiguous adapter resolution.
- Prevent duplicate or conflicting registrations.
- Verify adapter capability compatibility.

An adapter being registered does not imply that it is authorized to execute.

Adapter resolution must remain separate from the existing strategy allowlist and trusted execution authorization.

## 9. Recovery Orchestration Boundary

The Recovery Orchestration Service will coordinate recovery requests.

Responsibilities:

1. Validate the recovery request and context.
2. Verify that the requested capability exists.
3. Resolve the appropriate adapter.
4. Validate adapter compatibility.
5. Enforce the configured execution timeout.
6. Invoke the adapter through its common interface.
7. Normalize successful results and structured failures.
8. Propagate cancellation and execution failures safely.
9. Return a standardized recovery result.

The orchestration service must not independently approve recommendations or authenticate users.

The existing remediation workflow remains responsible for those decisions.

## 10. Reliability and Safety Requirements

The recovery architecture must follow these requirements:

### 10.1 Fail-Closed Behavior

- Unknown services must be rejected.
- Unsupported capabilities must be rejected.
- Missing adapter registrations must be rejected.
- Ambiguous adapter resolution must be rejected.
- Invalid recovery parameters must be rejected.
- Failed preconditions must prevent execution.
- Missing or invalid trusted execution context must prevent execution.

### 10.2 Timeouts

Adapter execution must have a configurable timeout boundary.

Timeouts must produce a structured failure result.

A timeout must not be reported as successful recovery.

### 10.3 Retry Safety

Retries must not be automatic by default.

Retry eligibility must consider:

- Operation idempotency.
- Whether the previous operation may already have taken effect.
- Availability of an idempotency mechanism.
- Whether repeating the operation is safe.

Non-idempotent operations must not be retried automatically unless safety can be established.

### 10.4 Duplicate Protection

Existing execution idempotency protections must be preserved.

The generic recovery layer must not weaken or bypass existing duplicate-execution safeguards.

### 10.5 Error Handling

Failures must be represented through structured error codes and safe messages.

Sensitive credentials, internal secrets, and unnecessary infrastructure details must not be exposed in API responses or logs.

### 10.6 Cancellation

Cancellation must be handled explicitly.

A cancelled or timed-out operation must not automatically be assumed to have had no infrastructure effect.

## 11. Compatibility with Existing TraceRCA Architecture

The new recovery architecture must preserve the following existing components:

- Remediation recommendation models.
- Remediation catalog and strategy classification.
- Policy evaluator and policy configuration.
- Human approval workflow.
- Trusted Supabase authentication integration.
- ApprovalPrincipal and permission checks.
- ALLOWED_STRATEGY_HANDLERS mapping.
- Existing execution handler registry.
- Existing execution state machine.
- Existing execution persistence and idempotency.
- Existing rollback and health verification boundaries.

The existing strategy-to-handler allowlist remains authoritative for the current remediation execution path.

The generic capability registry and adapter registry are separate technical resolution mechanisms.

Neither registry may replace the existing authorization controls.

The existing simulation-only handler must not be described as real infrastructure recovery.

## 12. Implementation Boundaries

### Phase 2 — Architecture and Contracts

Phase 2 will implement:

- Generic recovery domain contracts.
- Service capability registry.
- Common recovery adapter interface.
- Adapter registry and resolution.
- Recovery orchestration boundary.
- Reliability and safety controls.
- Tests and documentation.

### Phase 3 — Real Recovery Integration

Phase 3 will integrate service-specific recovery adapters with the independently developed Order Service and Payment Service testbed.

Actual infrastructure interaction is outside the scope of this ADR's Phase 2 implementation.

The testbed's API contracts must be inspected before integration.

No assumptions about its final endpoints or failure-control interfaces should be made.

## 13. Database and Infrastructure Decisions

Phase 2 should avoid unnecessary database schema changes.

The new contracts and registries should initially be implemented using validated domain models and application-level registration mechanisms where practical.

A database migration must only be introduced if a concrete persistence requirement is identified and separately justified.

No additional external dependency should be introduced unless an identified requirement cannot be met using the existing stack.

No infrastructure-changing operation is authorized by this architecture decision.

## 14. Testing Strategy

The new architecture must be verified through isolated unit and integration tests.

Tests should cover:

- Recovery request validation.
- Execution context validation.
- Capability registration and lookup.
- Unsupported service handling.
- Unsupported capability handling.
- Duplicate registration prevention.
- Adapter interface compliance.
- Adapter registration and resolution.
- Missing adapter rejection.
- Ambiguous adapter rejection.
- Service-specific adapter selection.
- Recovery orchestration.
- Structured result validation.
- Adapter exception handling.
- Timeout behavior.
- Cancellation behavior.
- Idempotency and retry safety.
- Fail-closed behavior.
- Existing remediation authorization regression.

Phase 2 tests must not perform real infrastructure recovery.

## 15. Non-Goals

This ADR does not:

- Implement real Order Service recovery.
- Implement real Payment Service recovery.
- Modify the independently developed microservice testbed.
- Introduce arbitrary shell or command execution.
- Bypass existing trusted authentication.
- Bypass policy validation or human approval.
- Replace the existing remediation execution lifecycle.
- Claim that a recovery result proves service health.
- Implement independent health verification.
- Implement real rollback operations.
- Introduce automatic retries for unsafe operations.
- Authorize production infrastructure changes.

## 16. Implementation Sequence

| Milestone | Scope |
|---|---|
| P2.1 | Recovery Architecture Inspection |
| P2.2 | Recovery Domain Contracts |
| P2.3 | Service Capability Registry |
| P2.4 | Recovery Adapter Interface |
| P2.5 | Adapter Registry and Resolution |
| P2.6 | Recovery Execution Orchestration Boundary |
| P2.7 | Reliability and Safety Controls |
| P2.8 | Regression, Documentation and Closeout |

Each milestone requires implementation evidence, focused tests, and documentation before being marked complete.

## 17. Acceptance Criteria

The architecture is considered implemented only when:

1. Recovery requests and execution contexts have validated contracts.
2. Service capabilities can be registered and resolved.
3. Recovery adapters implement a common interface.
4. Adapter registration and resolution are deterministic.
5. The orchestration service coordinates the recovery lifecycle.
6. Unsupported or ambiguous operations fail safely.
7. Timeouts and structured errors are handled consistently.
8. Retry and duplicate-execution safeguards are preserved.
9. Existing trusted authorization remains authoritative.
10. Tests verify both successful and failure paths.
11. Documentation explains how new adapters can be added.
12. No real infrastructure recovery is claimed before Phase 3 integration.

---

**Decision summary:** TraceRCA will introduce a generic, capability-driven recovery adapter architecture behind its existing remediation authorization and execution boundaries. This creates a reusable foundation for multiple service-specific recovery integrations while preserving policy, approval, security, and execution safeguards.
## 18. Implementation and Closeout Status

The generic recovery architecture implementation has been completed through P2.8 and passed final regression verification.

| Milestone | Description | Implementation status |
|---|---|---|
| P2.1 | Recovery Architecture Inspection | Complete |
| P2.2 | Recovery Domain Contracts | Complete |
| P2.3 | Service Capability Registry | Complete |
| P2.4 | Recovery Adapter Interface | Complete |
| P2.5 | Adapter Registry and Resolution | Complete |
| P2.6 | Recovery Execution Orchestration Boundary | Complete |
| P2.7 | Reliability and Safety Controls | Complete |
| P2.8 | Regression, Documentation and Closeout | Complete - final regression passed |

### Implementation evidence

The implementation is represented by:

- `backend/app/telemetry/recovery_domain_schemas.py`
- `backend/app/telemetry/recovery_capability_registry.py`
- `backend/app/telemetry/recovery_adapter_interface.py`
- `backend/app/telemetry/recovery_adapter_registry.py`
- `backend/app/telemetry/recovery_orchestration_service.py`

Focused tests are maintained in the corresponding `tests/test_recovery_*.py` modules.

### Explicit implementation boundaries

1. The generic recovery orchestration service remains independently injectable.
2. No implicit strategy-to-capability mapping is assumed.
3. Existing remediation approval, authorization, execution persistence, and handler allowlisting remain authoritative.
4. The existing simulated handler remains simulation-only.
5. No real Order Service or Payment Service recovery adapter is claimed.
6. No automatic retry mechanism is introduced.
7. No database migration or infrastructure-changing operation is required by this architecture milestone.
8. Adapter success does not independently establish target-service health.

P2.8 completed final regression, documentation reconciliation, and formal closeout on 2026-11-28. Real service-specific recovery integrations remain outside this Phase 2 implementation.
