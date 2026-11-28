import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.telemetry.recovery_domain_schemas import (
    RecoveryCapability,
    RecoveryError,
    RecoveryErrorCategory,
    RecoveryExecutionContext,
    RecoveryExecutionMetadata,
    RecoveryOutcome,
    RecoveryRequest,
    RecoveryResult,
    RecoveryStatus,
    RecoveryTimeoutConfig,
)


NOW = datetime.now(timezone.utc)


def make_request(**overrides):
    data = {
        "service_name": "order-service",
        "capability_id": "service.restart",
        "incident_id": uuid4(),
        "recommendation_id": uuid4(),
        "parameters": {"reason": "availability"},
        "idempotency_key": "recovery-request-key-001",
    }
    data.update(overrides)
    return RecoveryRequest(**data)


def make_context(**overrides):
    data = {
        "execution_id": uuid4(),
        "request_id": uuid4(),
        "approval_id": uuid4(),
        "incident_id": uuid4(),
        "recommendation_id": uuid4(),
        "service_name": "order-service",
        "capability_id": "service.restart",
        "idempotency_key": "recovery-context-key-001",
        "authorized_by": "trusted-operator",
        "authorized_at": NOW,
        "policy_version": "v1",
    }
    data.update(overrides)
    return RecoveryExecutionContext(**data)


def make_capability(**overrides):
    data = {
        "capability_id": "service.restart",
        "operation": "restart",
        "description": "Restart a service through an approved adapter",
        "required_parameters": ("service_name",),
        "optional_parameters": ("reason",),
    }
    data.update(overrides)
    return RecoveryCapability(**data)


def make_result(**overrides):
    data = {
        "execution_id": uuid4(),
        "request_id": uuid4(),
        "service_name": "order-service",
        "capability_id": "service.restart",
        "outcome": RecoveryOutcome.SUCCEEDED,
        "started_at": NOW,
        "completed_at": NOW + timedelta(seconds=5),
        "result_data": {"mode": "simulation", "message": "completed"},
    }
    data.update(overrides)
    return RecoveryResult(**data)


def make_error(**overrides):
    data = {
        "error_code": "ADAPTER_FAILURE",
        "category": RecoveryErrorCategory.ADAPTER,
        "message": "Recovery adapter failed",
        "retryable": False,
        "details": {"adapter": "test-adapter"},
        "occurred_at": NOW,
    }
    data.update(overrides)
    return RecoveryError(**data)


def make_metadata(**overrides):
    data = {
        "execution_id": uuid4(),
        "request_id": uuid4(),
        "service_name": "order-service",
        "capability_id": "service.restart",
        "attempt_number": 1,
        "started_at": NOW,
        "timeout_seconds": 60,
        "correlation_id": uuid4(),
    }
    data.update(overrides)
    return RecoveryExecutionMetadata(**data)


# RecoveryRequest tests

def test_recovery_request_accepts_valid_data():
    request = make_request()
    assert request.service_name == "order-service"
    assert request.request_id is not None


def test_recovery_request_generates_unique_request_ids():
    assert make_request().request_id != make_request().request_id


def test_recovery_request_rejects_short_idempotency_key():
    with pytest.raises(ValidationError):
        make_request(idempotency_key="short")


def test_recovery_request_rejects_invalid_service_name():
    with pytest.raises(ValidationError):
        make_request(service_name="invalid service name")


def test_recovery_request_rejects_extra_fields():
    with pytest.raises(ValidationError):
        make_request(unapproved_command="restart")


def test_recovery_request_rejects_naive_timestamp():
    with pytest.raises(ValidationError):
        make_request(requested_at=datetime.now())


def test_recovery_request_rejects_non_json_parameters():
    with pytest.raises(ValidationError):
        make_request(parameters={"unsupported": object()})


def test_recovery_request_rejects_nan_parameters():
    with pytest.raises(ValidationError):
        make_request(parameters={"value": float("nan")})


# RecoveryExecutionContext tests

def test_execution_context_accepts_valid_data():
    context = make_context()
    assert context.authorized_by == "trusted-operator"


def test_execution_context_rejects_naive_authorization_timestamp():
    with pytest.raises(ValidationError):
        make_context(authorized_at=datetime.now())


def test_execution_context_rejects_extra_fields():
    with pytest.raises(ValidationError):
        make_context(command="restart")


def test_execution_context_is_immutable():
    context = make_context()
    with pytest.raises(ValidationError):
        context.authorized_by = "different-operator"


# RecoveryCapability tests

def test_recovery_capability_accepts_valid_data():
    capability = make_capability()
    assert capability.required_parameters == ("service_name",)


def test_recovery_capability_rejects_duplicate_parameters():
    with pytest.raises(ValidationError):
        make_capability(
            required_parameters=("service_name",),
            optional_parameters=("service_name",),
        )


def test_recovery_capability_rejects_invalid_parameter_names():
    with pytest.raises(ValidationError):
        make_capability(required_parameters=("invalid parameter",))


def test_recovery_capability_is_immutable():
    capability = make_capability()
    with pytest.raises(ValidationError):
        capability.operation = "delete"


# RecoveryStatus and RecoveryOutcome tests

def test_recovery_status_contains_expected_lifecycle_states():
    assert {item.value for item in RecoveryStatus} == {
        "PENDING",
        "READY",
        "RUNNING",
        "SUCCEEDED",
        "FAILED",
        "CANCELLED",
        "TIMED_OUT",
    }


def test_recovery_outcome_contains_expected_values():
    assert {item.value for item in RecoveryOutcome} == {
        "SUCCEEDED",
        "FAILED",
        "PARTIAL",
    }


def test_recovery_status_rejects_unknown_value():
    with pytest.raises(ValueError):
        RecoveryStatus("UNKNOWN")


def test_recovery_outcome_rejects_unknown_value():
    with pytest.raises(ValueError):
        RecoveryOutcome("UNKNOWN")


# RecoveryResult tests

def test_recovery_result_accepts_success():
    result = make_result()
    assert result.outcome == RecoveryOutcome.SUCCEEDED


def test_recovery_result_requires_data_for_success():
    with pytest.raises(ValidationError):
        make_result(result_data=None)


def test_recovery_result_accepts_failure_with_error_code():
    result = make_result(
        outcome=RecoveryOutcome.FAILED,
        result_data=None,
        error_code="ADAPTER_FAILURE",
        error_message="Adapter failed",
    )
    assert result.error_code == "ADAPTER_FAILURE"


def test_recovery_result_requires_error_code_for_failure():
    with pytest.raises(ValidationError):
        make_result(
            outcome=RecoveryOutcome.FAILED,
            result_data=None,
        )


def test_recovery_result_accepts_partial_outcome():
    result = make_result(
        outcome=RecoveryOutcome.PARTIAL,
        error_code="PARTIAL_RECOVERY",
    )
    assert result.outcome == RecoveryOutcome.PARTIAL


def test_recovery_result_partial_requires_result_data():
    with pytest.raises(ValidationError):
        make_result(
            outcome=RecoveryOutcome.PARTIAL,
            result_data=None,
            error_code="PARTIAL_RECOVERY",
        )


def test_recovery_result_partial_requires_error_code():
    with pytest.raises(ValidationError):
        make_result(
            outcome=RecoveryOutcome.PARTIAL,
            error_code=None,
        )


def test_recovery_result_rejects_naive_timestamps():
    with pytest.raises(ValidationError):
        make_result(started_at=datetime.now())


def test_recovery_result_rejects_reversed_timestamps():
    with pytest.raises(ValidationError):
        make_result(
            started_at=NOW + timedelta(seconds=10),
            completed_at=NOW,
        )


def test_recovery_result_rejects_extra_fields():
    with pytest.raises(ValidationError):
        make_result(unexpected="value")


def test_recovery_result_rejects_nan_result_data():
    with pytest.raises(ValidationError):
        make_result(result_data={"value": float("nan")})


# RecoveryError tests

@pytest.mark.parametrize("category", list(RecoveryErrorCategory))
def test_recovery_error_accepts_all_categories(category):
    error = make_error(category=category)
    assert error.category == category


def test_recovery_error_rejects_invalid_error_code():
    with pytest.raises(ValidationError):
        make_error(error_code="lowercase-code")


def test_recovery_error_rejects_empty_message():
    with pytest.raises(ValidationError):
        make_error(message="")


def test_recovery_error_rejects_naive_timestamp():
    with pytest.raises(ValidationError):
        make_error(occurred_at=datetime.now())


@pytest.mark.parametrize(
    "details",
    [
        {"password": "hidden"},
        {"access_token": "hidden"},
        {"nested": {"private_key": "hidden"}},
        {"credentials": {"username": "operator"}},
    ],
)
def test_recovery_error_rejects_sensitive_metadata_keys(details):
    with pytest.raises(ValidationError):
        make_error(details=details)


def test_recovery_error_rejects_non_json_details():
    with pytest.raises(ValidationError):
        make_error(details={"unsupported": object()})


def test_recovery_error_rejects_nan_details():
    with pytest.raises(ValidationError):
        make_error(details={"value": float("nan")})


def test_recovery_error_is_immutable():
    error = make_error()
    with pytest.raises(ValidationError):
        error.message = "changed"


# RecoveryTimeoutConfig tests

def test_timeout_config_accepts_valid_values():
    config = RecoveryTimeoutConfig(
        timeout_seconds=120,
        connection_timeout_seconds=10,
        max_execution_seconds=300,
    )
    assert config.timeout_seconds == 120


def test_timeout_config_rejects_zero_timeout():
    with pytest.raises(ValidationError):
        RecoveryTimeoutConfig(timeout_seconds=0)


def test_timeout_config_rejects_connection_timeout_above_total():
    with pytest.raises(ValidationError):
        RecoveryTimeoutConfig(
            timeout_seconds=30,
            connection_timeout_seconds=60,
        )


def test_timeout_config_rejects_timeout_above_maximum():
    with pytest.raises(ValidationError):
        RecoveryTimeoutConfig(
            timeout_seconds=500,
            max_execution_seconds=300,
        )


def test_timeout_config_rejects_excessive_timeout():
    with pytest.raises(ValidationError):
        RecoveryTimeoutConfig(timeout_seconds=3601)


def test_timeout_config_is_immutable():
    config = RecoveryTimeoutConfig(timeout_seconds=60)
    with pytest.raises(ValidationError):
        config.timeout_seconds = 90


# RecoveryExecutionMetadata tests

def test_execution_metadata_accepts_completed_execution():
    metadata = make_metadata(
        completed_at=NOW + timedelta(seconds=20),
    )
    assert metadata.completed_at is not None


def test_execution_metadata_accepts_running_execution():
    metadata = make_metadata()
    assert metadata.completed_at is None


def test_execution_metadata_rejects_invalid_attempt_number():
    with pytest.raises(ValidationError):
        make_metadata(attempt_number=0)


def test_execution_metadata_rejects_naive_start_timestamp():
    with pytest.raises(ValidationError):
        make_metadata(started_at=datetime.now())


def test_execution_metadata_rejects_naive_completion_timestamp():
    with pytest.raises(ValidationError):
        make_metadata(completed_at=datetime.now())


def test_execution_metadata_rejects_reversed_timestamps():
    with pytest.raises(ValidationError):
        make_metadata(
            started_at=NOW + timedelta(seconds=20),
            completed_at=NOW,
        )


def test_execution_metadata_rejects_duration_above_timeout():
    with pytest.raises(ValidationError):
        make_metadata(
            completed_at=NOW + timedelta(seconds=90),
            timeout_seconds=60,
        )


def test_execution_metadata_is_immutable():
    metadata = make_metadata()
    with pytest.raises(ValidationError):
        metadata.attempt_number = 2


# Serialization tests

@pytest.mark.parametrize(
    "model",
    [
        make_request(),
        make_context(),
        make_capability(),
        make_result(),
        make_error(),
        RecoveryTimeoutConfig(timeout_seconds=60),
        make_metadata(),
    ],
)
def test_recovery_contracts_support_json_serialization(model):
    serialized = model.model_dump_json()
    parsed = json.loads(serialized)
    assert isinstance(parsed, dict)


def test_recovery_result_serializes_outcome_as_string():
    result = make_result()
    parsed = json.loads(result.model_dump_json())
    assert parsed["outcome"] == "SUCCEEDED"


def test_recovery_error_serializes_category_as_string():
    error = make_error()
    parsed = json.loads(error.model_dump_json())
    assert parsed["category"] == "ADAPTER"


def test_recovery_request_round_trips_through_json():
    request = make_request()
    restored = RecoveryRequest.model_validate_json(
        request.model_dump_json()
    )
    assert restored.request_id == request.request_id
    assert restored.service_name == request.service_name
