from uuid import uuid4

import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.api.routes.remediation_approvals import ApprovalRequestCreate
from backend.app.telemetry.remediation_approval_schemas import RemediationApprovalDecision
from backend.app.telemetry.remediation_execution_schemas import RemediationExecutionRequest
from backend.app.telemetry.health_verification_schemas import HealthVerificationRequest
from backend.app.telemetry.remediation_rollback_schemas import RemediationRollbackRequest


client = TestClient(app)
TEST_UUID = str(uuid4())


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("POST", "/remediation/approvals", {
            "incident": {
                "service_name": "order-service",
                "start_time": "2026-11-26T10:00:00Z",
                "end_time": "2026-11-26T10:15:00Z",
            },
            "expires_in_minutes": 30,
        }),
        ("GET", f"/remediation/approvals/{TEST_UUID}", None),
        ("POST", f"/remediation/approvals/{TEST_UUID}/decision",
         {"decision": "APPROVED", "reason": "Test approval"}),
        ("POST", "/remediation/executions", {
            "approval_id": TEST_UUID,
            "idempotency_key": "test-execution-key-001",
        }),
        ("POST", f"/remediation/executions/{TEST_UUID}/authorize", None),
        ("POST", f"/remediation/executions/{TEST_UUID}/execute", None),
        ("GET", f"/remediation/executions/{TEST_UUID}", None),
        ("POST", "/remediation/health-verifications",
         {"execution_id": TEST_UUID}),
        ("GET", f"/remediation/health-verifications/{TEST_UUID}", None),
        ("POST", "/remediation/rollbacks", {
            "execution_id": TEST_UUID,
            "idempotency_key": "test-rollback-key-001",
        }),
        ("POST", f"/remediation/rollbacks/{TEST_UUID}/authorize", None),
        ("POST", f"/remediation/rollbacks/{TEST_UUID}/execute", None),
        ("GET", f"/remediation/rollbacks/{TEST_UUID}", None),
    ],
)
def test_remediation_endpoints_require_bearer_auth(
    method, path, payload
):
    response = client.request(method, path, json=payload)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert "bearer" in response.json()["detail"].lower()


@pytest.mark.parametrize(
    ("schema", "payload"),
    [
        (
            RemediationExecutionRequest,
            {
                "approval_id": "not-a-uuid",
                "idempotency_key": "test-execution-key-001",
            },
        ),
        (
            RemediationExecutionRequest,
            {
                "approval_id": TEST_UUID,
                "idempotency_key": "short",
            },
        ),
        (
            HealthVerificationRequest,
            {"execution_id": "not-a-uuid"},
        ),
        (
            RemediationRollbackRequest,
            {
                "execution_id": TEST_UUID,
                "idempotency_key": "short",
            },
        ),
        (
            RemediationApprovalDecision,
            {"decision": "INVALID"},
        ),
        (
            ApprovalRequestCreate,
            {
                "incident": {
                    "service_name": "order-service",
                    "start_time": "2026-11-26T10:15:00Z",
                    "end_time": "2026-11-26T10:00:00Z",
                }
            },
        ),
    ],
)
def test_remediation_request_schemas_reject_invalid_payloads(schema, payload):
    with pytest.raises(ValidationError):
        schema.model_validate(payload)


def test_remediation_routes_are_registered_in_openapi():
    paths = app.openapi()["paths"]

    expected_paths = [
        "/remediation/approvals",
        "/remediation/approvals/{approval_id}",
        "/remediation/approvals/{approval_id}/decision",
        "/remediation/executions",
        "/remediation/executions/{execution_id}",
        "/remediation/executions/{execution_id}/authorize",
        "/remediation/executions/{execution_id}/execute",
        "/remediation/health-verifications",
        "/remediation/health-verifications/{verification_id}",
        "/remediation/rollbacks",
        "/remediation/rollbacks/{rollback_id}",
        "/remediation/rollbacks/{rollback_id}/authorize",
        "/remediation/rollbacks/{rollback_id}/execute",
    ]

    for path in expected_paths:
        assert path in paths, f"Missing API route: {path}"

    assert len(expected_paths) == 13


