# ADR-001: Trusted Authentication and Authorization

- **Project:** TraceRCA AI
- **Date:** 27 November 2026
- **Status:** Accepted — implemented and verified through P1.1–P1.5
- **Phase:** Part 3 — Production Security
- **Milestone:** P1.1 — Authentication Architecture and Threat Model

## 1. Context

TraceRCA AI exposes security-sensitive remediation operations, including:

- Approval decisions
- Remediation execution
- Post-remediation health verification
- Rollback authorization and execution

These operations require a trusted identity and explicit authorization.

The backend already contains an immutable `ApprovalPrincipal` with a subject and a set of permissions. Authorization logic also distinguishes approval, execution, and rollback permissions.

However, the current API authentication dependencies fail closed with HTTP 503. No trusted authentication provider or token-verification integration is currently configured in the backend.

The authentication integration must preserve the existing remediation lifecycle, state transitions, persistence contracts, safety checks, and fail-closed behavior.

## 2. Decision

Supabase Auth is selected as the external identity provider.

Supabase Auth will authenticate dashboard users and issue access tokens. TraceRCA's FastAPI backend will independently verify those tokens and construct its own internal authorization principal.

Supabase Auth will not replace TraceRCA's existing PostgreSQL database.

Authentication and remediation authorization will remain separate responsibilities:

- Authentication establishes the verified identity.
- TraceRCA authorization determines whether that identity may perform a particular operation.
- Resource-level authorization determines whether the identity may access the specific remediation resource.

A successful login alone must never authorize remediation.

## 3. Target Architecture

1. A user authenticates through Supabase Auth.
2. The dashboard obtains a Supabase access token.
3. The dashboard sends the access token to the FastAPI backend using the Authorization Bearer header.
4. FastAPI verifies the token using the trusted Supabase signing configuration.
5. Verification checks include signature, permitted signing algorithm, issuer, audience, expiration, and required identity claims.
6. Trusted authorization claims are mapped using a server-controlled policy.
7. FastAPI constructs an internal immutable `ApprovalPrincipal`.
8. TraceRCA authorization checks the required permission and resource-level access.
9. Only after successful authorization may the existing remediation operation proceed.

Exact issuer, audience, signing algorithm, key configuration, and claim names must be taken from the configured Supabase project. They must not be guessed or hardcoded from assumptions.

## 4. Trusted Identity and Claim Rules

- Never accept a subject, role, permission, or principal from a request body.
- Never trust user-editable profile metadata as an authorization source.
- Authorization claims must originate from a trusted server-controlled configuration or mechanism.
- The backend must validate tokens independently; dashboard-side validation is insufficient.
- Reject expired, malformed, incorrectly signed, wrong-issuer, wrong-audience, or otherwise invalid tokens.
- Reject tokens with missing or invalid required identity claims.
- Do not accept arbitrary signing algorithms or disable signature verification.
- Do not log access tokens, refresh tokens, signing keys, or other credentials.
- Token verification must support the signing-key rotation behavior configured for the Supabase project.

## 5. Permission Model

The following permissions remain distinct:

| Permission | Purpose |
|---|---|
| `remediation:approve` | Make an authorized approval decision |
| `remediation:execute` | Authorize or execute remediation |
| `remediation:rollback` | Authorize or execute rollback |

Possessing one permission must not implicitly grant another.

Read access is evaluated separately from mutation permissions through the remediation:read permission. The relevant GET endpoints enforce this permission.

Permission mapping must be controlled by the backend or trusted server-side identity configuration, not by client-submitted values.

## 6. Resource-Level Authorization

Permission checks alone are not sufficient for resource access.

The backend must evaluate whether a verified principal is permitted to access the requested approval, execution, health-verification, or rollback record.

The current models do not consistently contain explicit ownership or tenant information. In particular, approval and health-verification records do not expose an explicit owner field in the inspected models.

Before implementing resource-level authorization, the project must decide whether the deployment is:

- A single-operator system with a strict server-managed operator allowlist; or
- A multi-user or multi-tenant system requiring explicit ownership or tenant relationships.

No broad resource access should be assumed merely because a principal has an operation permission.

Any required schema changes must be reviewed separately. No database migration is authorized by this ADR.

## 7. Threat Model

| Threat | Required protection |
|---|---|
| Request-body identity spoofing | Derive identity exclusively from verified token claims |
| Forged or modified JWT | Verify signature against trusted signing configuration |
| Expired token | Validate expiration and reject |
| Wrong token issuer or audience | Validate issuer and audience |
| Algorithm confusion | Restrict verification to configured permitted algorithms |
| Privilege escalation | Use server-controlled permission mapping |
| User-editable metadata abuse | Never derive permissions from user-editable metadata |
| Cross-resource access | Enforce resource-level authorization |
| Missing authentication configuration | Fail closed |
| Signing-key rotation | Follow trusted provider key-rotation configuration |
| Credential leakage | Redact credentials from logs and errors |
| Permission confusion | Keep approval, execution, and rollback permissions separate |

## 8. Fail-Closed Requirements

- Authentication must remain unavailable rather than silently bypassed when trusted verification is not configured.
- Invalid credentials must never produce an authorized principal.
- Missing permissions must result in authorization denial.
- Resource-access uncertainty must result in denial.
- No fallback to request-body identity is permitted.
- Trusted authentication failures remain fail-closed: invalid credentials return HTTP 401, unauthorized identities or permissions return HTTP 403, and unavailable trusted-authentication configuration or JWKS verification returns HTTP 503.
- Authentication failures must not modify remediation state.

## 9. Compatibility and Safety Constraints

The integration must preserve:

- Existing approval, execution, health-verification, and rollback state machines.
- Existing permission separation.
- Idempotency protections.
- Handler allowlisting.
- Authorization revalidation.
- Audit and persistence behavior.
- Existing simulation-only remediation and compensation boundaries.

No arbitrary shell execution or real infrastructure-changing remediation is introduced by this authentication work.

## 10. Verification Strategy

Verification will use isolated unit tests and mocked authentication dependencies.

Tests must cover:

- Valid token verification.
- Invalid signature.
- Expired token.
- Incorrect issuer and audience.
- Missing identity claims.
- Invalid or missing permissions.
- Request-body identity spoofing attempts.
- Permission separation.
- Resource-level access denial.
- Missing authentication configuration.
- Signing-key rotation behavior where practical.
- Regression of existing remediation authorization tests.

No live remediation or rollback execution is permitted as part of authentication testing.

## 11. Non-Goals

This decision does not:

- Implement authentication code.
- Install dependencies.
- Create or modify Supabase projects.
- Change database schemas.
- Run migrations.
- Change remediation handlers.
- Enable real infrastructure recovery.
- Grant permissions automatically to authenticated users.

## 12. Implementation Sequence

| Milestone | Scope |
|---|---|
| P1.1 | Architecture and threat model |
| P1.2 | Trusted token verification |
| P1.3 | Principal construction and permission authorization |
| P1.4 | Remediation API integration and resource-level authorization |
| P1.5 | Security regression and abuse testing |
| P1.6 | Documentation and security closeout |

## 13. Implementation Decisions and Security Closeout

1. Supabase Auth is the selected external identity provider.
2. FastAPI independently verifies ES256 access tokens using the configured issuer, audience, expiry, subject, and JWKS signing key.
3. Signing keys are resolved through the configured JWKS endpoint, supporting signing-key rotation without hardcoded key identifiers.
4. The verified subject is checked against the server-managed SUPABASE_REMEDIATION_OPERATOR_IDS allowlist.
5. The backend constructs the trusted principal and assigns remediation:approve, remediation:execute, remediation:rollback, and remediation:read permissions server-side.
6. The remediation API enforces operation-specific permissions and resource-level read authorization.
7. The initial deployment uses the single trusted operator model described in Section 14. Multi-user ownership, tenant isolation, and separation of duties remain future design decisions.
8. No database migration was required for the selected initial authorization model.

---

**Decision summary:** Supabase Auth provides external identity authentication. TraceRCA retains control of token verification, internal principal construction, permission enforcement, resource-level authorization, and remediation safety.

## 14. Initial Deployment Authorization Model

**Selected model: A — Single Trusted Operator**

The initial TraceRCA deployment will use a single trusted operator.

### Operator Identification

- Supabase Auth authenticates the user.
- FastAPI verifies the access token independently.
- The verified token subject (`sub`) identifies the authenticated user.
- The backend compares that subject against a server-managed operator allowlist.
- Authentication alone does not grant TraceRCA operator access.
- Users not present in the allowlist are denied access.

The operator identity must be configured through trusted backend configuration. It must never be supplied by a request body or user-editable profile metadata.

### Initial Permission Assignment

The configured operator may be granted the following permissions through server-controlled configuration:

- `remediation:approve`
- `remediation:execute`
- `remediation:rollback`
- `remediation:read`

These permissions remain distinct. Each operation must explicitly check its required permission.

### Resource-Level Access

For the initial single-operator deployment:

- Only the allowlisted operator may access remediation resources.
- Resource retrieval must still enforce the relevant read permission.
- Mutation operations must enforce their respective operation permissions.
- Resource identifiers supplied by clients do not establish authorization.
- No owner or tenant database columns are required solely for this initial single-operator model.

### Separation-of-Duties Limitation

The initial model allows one operator to approve, execute, and roll back remediation actions.

This does not provide separation of duties or independent approval. It is an acknowledged limitation of the initial deployment, not a property of the authorization system to assume is safe for every production environment.

Before multi-user deployment, the project must introduce an explicit role and resource ownership model and reassess separation of duties.

### Future Expansion

Multi-user and multi-tenant access are outside the initial implementation scope.

Any expansion must separately address:

- Per-user permission assignment.
- Resource ownership.
- Tenant isolation, if applicable.
- Approval and execution separation of duties.
- Database schema changes, if required.

No database migration is authorized by this decision.





