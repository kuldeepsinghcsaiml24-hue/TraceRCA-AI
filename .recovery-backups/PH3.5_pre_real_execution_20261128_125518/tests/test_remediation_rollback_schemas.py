from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.telemetry.remediation_rollback_schemas import (
    RemediationRollbackRecord,
    RemediationRollbackRequest,
)


NOW = datetime.now(timezone.utc)


def build_record(**overrides):
    data = {
        "rollback_id": uuid4(),
        "execution_id": uuid4(),
        "verification_id": uuid4(),
        "incident_id": uuid4(),
        "strategy_id": "SERVICE_AVAILABILITY_RECOVERY",
        "handler_id": "simulated_service_recovery",
        "status": "PENDING",
        "idempotency_key": "rollback-key-123456",
        "requested_at": NOW,
        "requested_by": "test-operator",
    }
    data.update(overrides)
    return data


def test_rollback_request_accepts_valid_data():
    request = RemediationRollbackRequest(
        execution_id=uuid4(),
        idempotency_key="rollback-key-123456",
    )

    assert request.execution_id is not None


def test_rollback_request_rejects_short_idempotency_key():
    with pytest.raises(ValidationError):
        RemediationRollbackRequest(
            execution_id=uuid4(),
            idempotency_key="short",
        )


def test_rollback_request_rejects_extra_fields():
    with pytest.raises(ValidationError):
        RemediationRollbackRequest(
            execution_id=uuid4(),
            idempotency_key="rollback-key-123456",
            status="SUCCEEDED",
        )


def test_pending_rollback_is_valid():
    record = RemediationRollbackRecord.model_validate(build_record())

    assert record.status == "PENDING"
    assert record.authorized_by is None
    assert record.started_at is None


def test_authorized_rollback_requires_authorization_audit():
    data = build_record(status="AUTHORIZED")

    with pytest.raises(ValidationError):
        RemediationRollbackRecord.model_validate(data)


def test_authorized_rollback_accepts_authorization_audit():
    data = build_record(
        status="AUTHORIZED",
        authorized_by="operator-1",
        authorized_at=NOW + timedelta(seconds=1),
    )

    record = RemediationRollbackRecord.model_validate(data)

    assert record.authorized_by == "operator-1"


def test_running_rollback_requires_started_at():
    data = build_record(
        status="RUNNING",
        authorized_by="operator-1",
        authorized_at=NOW,
    )

    with pytest.raises(ValidationError):
        RemediationRollbackRecord.model_validate(data)


def test_successful_rollback_requires_result():
    data = build_record(
        status="SUCCEEDED",
        authorized_by="operator-1",
        authorized_at=NOW,
        started_at=NOW + timedelta(seconds=1),
        completed_at=NOW + timedelta(seconds=2),
    )

    with pytest.raises(ValidationError):
        RemediationRollbackRecord.model_validate(data)


def test_successful_rollback_accepts_result():
    data = build_record(
        status="SUCCEEDED",
        authorized_by="operator-1",
        authorized_at=NOW,
        started_at=NOW + timedelta(seconds=1),
        completed_at=NOW + timedelta(seconds=2),
        result={"simulation": "completed"},
    )

    record = RemediationRollbackRecord.model_validate(data)

    assert record.status == "SUCCEEDED"
    assert record.result["simulation"] == "completed"


def test_failed_rollback_requires_error_code():
    data = build_record(
        status="FAILED",
        authorized_by="operator-1",
        authorized_at=NOW,
        started_at=NOW + timedelta(seconds=1),
        completed_at=NOW + timedelta(seconds=2),
    )

    with pytest.raises(ValidationError):
        RemediationRollbackRecord.model_validate(data)


def test_failed_rollback_accepts_error_details():
    data = build_record(
        status="FAILED",
        authorized_by="operator-1",
        authorized_at=NOW,
        started_at=NOW + timedelta(seconds=1),
        completed_at=NOW + timedelta(seconds=2),
        error_code="SIMULATED_FAILURE",
        error_message="Simulated rollback failed",
    )

    record = RemediationRollbackRecord.model_validate(data)

    assert record.status == "FAILED"
    assert record.error_code == "SIMULATED_FAILURE"


def test_cancelled_pending_rollback_is_valid():
    data = build_record(
        status="CANCELLED",
        completed_at=NOW + timedelta(seconds=1),
    )

    record = RemediationRollbackRecord.model_validate(data)

    assert record.status == "CANCELLED"


def test_naive_timestamp_is_rejected():
    data = build_record(
        requested_at=datetime.now(),
    )

    with pytest.raises(ValidationError):
        RemediationRollbackRecord.model_validate(data)


def test_rollback_cannot_start_before_authorization():
    data = build_record(
        status="RUNNING",
        authorized_by="operator-1",
        authorized_at=NOW + timedelta(seconds=2),
        started_at=NOW + timedelta(seconds=1),
    )

    with pytest.raises(ValidationError):
        RemediationRollbackRecord.model_validate(data)


def test_rollback_response_fields_are_not_part_of_internal_request():
    request = RemediationRollbackRequest(
        execution_id=uuid4(),
        idempotency_key="rollback-key-123456",
    )

    assert not hasattr(request, "status")
    assert not hasattr(request, "authorized_by")
