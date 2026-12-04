from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.telemetry.remediation_execution_schemas import (
    RemediationExecutionRecord,
    RemediationExecutionRequest,
)


def make_record(**overrides):
    now = datetime.now(timezone.utc)

    data = {
        "execution_id": uuid4(),
        "approval_id": uuid4(),
        "incident_id": uuid4(),
        "recommendation_id": uuid4(),
        "validation_id": uuid4(),
        "handler_id": "simulated_service_recovery",
        "status": "PENDING",
        "idempotency_key": "test-execution-key-001",
        "requested_at": now - timedelta(seconds=2),
        "requested_by": "test-operator",
    }

    data.update(overrides)
    return RemediationExecutionRecord(**data)


def test_pending_execution_record_is_valid():
    record = make_record()

    assert record.status == "PENDING"
    assert record.started_at is None
    assert record.completed_at is None


def test_running_execution_requires_started_at():
    with pytest.raises(ValidationError):
        make_record(status="RUNNING")


def test_running_execution_rejects_completed_at():
    now = datetime.now(timezone.utc)

    with pytest.raises(ValidationError):
        make_record(
            status="RUNNING",
            started_at=now,
            completed_at=now + timedelta(seconds=1),
        )


def test_successful_execution_requires_result():
    now = datetime.now(timezone.utc)

    with pytest.raises(ValidationError):
        make_record(
            status="SUCCEEDED",
            started_at=now,
            completed_at=now + timedelta(seconds=1),
        )


def test_successful_execution_accepts_result():
    now = datetime.now(timezone.utc)

    record = make_record(
        status="SUCCEEDED",
        started_at=now,
        completed_at=now + timedelta(seconds=1),
        result={"mode": "simulation", "outcome": "success"},
    )

    assert record.status == "SUCCEEDED"
    assert record.result["mode"] == "simulation"


def test_failed_execution_requires_error_code():
    now = datetime.now(timezone.utc)

    with pytest.raises(ValidationError):
        make_record(
            status="FAILED",
            started_at=now,
            completed_at=now + timedelta(seconds=1),
        )


def test_failed_execution_accepts_error_details():
    now = datetime.now(timezone.utc)

    record = make_record(
        status="FAILED",
        started_at=now,
        completed_at=now + timedelta(seconds=1),
        error_code="HANDLER_FAILURE",
        error_message="Simulated handler failure",
    )

    assert record.status == "FAILED"
    assert record.error_code == "HANDLER_FAILURE"


def test_cancelled_execution_requires_completed_at():
    with pytest.raises(ValidationError):
        make_record(status="CANCELLED")


def test_execution_rejects_naive_timestamps():
    with pytest.raises(ValidationError):
        make_record(
            requested_at=datetime.now(),
        )


def test_execution_rejects_start_before_request():
    now = datetime.now(timezone.utc)

    with pytest.raises(ValidationError):
        make_record(
            requested_at=now,
            started_at=now - timedelta(seconds=1),
        )


def test_execution_request_rejects_short_idempotency_key():
    with pytest.raises(ValidationError):
        RemediationExecutionRequest(
            approval_id=uuid4(),
            idempotency_key="short",
        )


def test_execution_request_rejects_extra_fields():
    with pytest.raises(ValidationError):
        RemediationExecutionRequest(
            approval_id=uuid4(),
            idempotency_key="test-execution-key-001",
            command="restart-service",
        )
