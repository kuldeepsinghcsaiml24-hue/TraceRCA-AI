"""Generic recovery domain contracts.

These contracts describe recovery requests only. They do not authorize
or execute infrastructure operations.
"""

import json
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RecoveryRequest(BaseModel):
    """Common, service-independent recovery request."""

    model_config = ConfigDict(extra="forbid")

    request_id: UUID = Field(default_factory=uuid4)

    service_name: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )

    capability_id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )

    incident_id: UUID
    recommendation_id: UUID

    parameters: dict[str, Any] = Field(default_factory=dict)

    idempotency_key: str = Field(
        min_length=16,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )

    requested_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @field_validator("parameters")
    @classmethod
    def validate_json_parameters(cls, value: dict[str, Any]):
        """Reject values that cannot be represented as strict JSON."""

        try:
            json.dumps(value, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Recovery parameters must contain only valid JSON values"
            ) from exc

        return value

    @model_validator(mode="after")
    def validate_request(self):
        """Enforce request timestamp safety."""

        if self.requested_at.utcoffset() is None:
            raise ValueError(
                "Recovery request timestamp must be timezone-aware"
            )

        return self


class RecoveryExecutionContext(BaseModel):
    """Trusted, immutable context for an authorized recovery execution.

    Construct internally after the existing approval, policy, and
    execution authorization checks succeed. This model does not
    independently grant authorization.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    execution_id: UUID
    request_id: UUID
    approval_id: UUID

    incident_id: UUID
    recommendation_id: UUID

    service_name: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )

    capability_id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )

    idempotency_key: str = Field(
        min_length=16,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )

    authorized_by: str = Field(
        min_length=1,
        max_length=255,
    )

    authorized_at: datetime

    policy_version: str = Field(
        min_length=1,
        max_length=50,
    )

    @model_validator(mode="after")
    def validate_authorization_context(self):
        """Enforce authorization timestamp safety."""

        if self.authorized_at.utcoffset() is None:
            raise ValueError(
                "Authorization timestamp must be timezone-aware"
            )

        return self


class RecoveryCapability(BaseModel):
    """Immutable declaration of a supported recovery capability."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    capability_id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )

    operation: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )

    description: str = Field(
        min_length=1,
        max_length=1000,
    )

    required_parameters: tuple[str, ...] = Field(default_factory=tuple)

    optional_parameters: tuple[str, ...] = Field(default_factory=tuple)

    @model_validator(mode="after")
    def validate_parameter_definitions(self):
        """Ensure parameter names are valid and unambiguous."""

        all_parameters = (
            self.required_parameters + self.optional_parameters
        )

        if any(
            not parameter
            or len(parameter) > 128
            or not parameter.replace("_", "").replace("-", "").isalnum()
            for parameter in all_parameters
        ):
            raise ValueError("Capability parameter names are invalid")

        if len(all_parameters) != len(set(all_parameters)):
            raise ValueError(
                "Capability parameters must be unique and cannot "
                "appear in both required and optional lists"
            )

        return self



class RecoveryStatus(StrEnum):
    """Lifecycle states for generic recovery orchestration."""

    PENDING = "PENDING"
    READY = "READY"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    TIMED_OUT = "TIMED_OUT"


class RecoveryOutcome(StrEnum):
    """Outcome reported by a recovery adapter."""

    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    PARTIAL = "PARTIAL"


class RecoveryErrorCategory(StrEnum):
    """Standardized categories for recovery operation failures."""

    VALIDATION = "VALIDATION"
    CAPABILITY = "CAPABILITY"
    ADAPTER = "ADAPTER"
    TIMEOUT = "TIMEOUT"
    DEPENDENCY = "DEPENDENCY"
    AUTHORIZATION = "AUTHORIZATION"
    EXECUTION = "EXECUTION"
    INTERNAL = "INTERNAL"


class RecoveryError(BaseModel):
    """Structured, safe error information from recovery processing.

    This contract intentionally excludes stack traces, credentials,
    tokens, raw exception objects, and other sensitive internals.

    Callers must sanitize error messages and metadata before creating
    this model. Retryability is advisory and does not authorize retries.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    error_code: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[A-Z][A-Z0-9_]*$",
    )

    category: RecoveryErrorCategory

    message: str = Field(
        min_length=1,
        max_length=2000,
    )

    retryable: bool = False

    details: dict[str, Any] = Field(default_factory=dict)

    occurred_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @field_validator("details")
    @classmethod
    def validate_error_details(cls, value: dict[str, Any]):
        """Enforce strict JSON and reject sensitive metadata keys."""

        try:
            json.dumps(value, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Recovery error details must contain only valid JSON values"
            ) from exc

        sensitive_fragments = (
            "password",
            "passwd",
            "secret",
            "token",
            "credential",
            "authorization",
            "private_key",
            "access_key",
        )

        def inspect_keys(item):
            if isinstance(item, dict):
                for key, nested_value in item.items():
                    normalized_key = str(key).lower()

                    if any(
                        fragment in normalized_key
                        for fragment in sensitive_fragments
                    ):
                        raise ValueError(
                            "Recovery error details cannot contain sensitive metadata keys"
                        )

                    inspect_keys(nested_value)

            elif isinstance(item, list):
                for nested_value in item:
                    inspect_keys(nested_value)

        inspect_keys(value)
        return value

    @model_validator(mode="after")
    def validate_error_timestamp(self):
        """Require a timezone-aware error occurrence timestamp."""

        if self.occurred_at.utcoffset() is None:
            raise ValueError(
                "Recovery error timestamp must be timezone-aware"
            )

        return self



class RecoveryTimeoutConfig(BaseModel):
    """Validated timeout configuration for a recovery operation.

    This model defines execution limits. It does not implement timeout
    enforcement, cancellation, or automatic retry behavior.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    timeout_seconds: int = Field(
        gt=0,
        le=3600,
    )

    connection_timeout_seconds: int = Field(
        default=10,
        gt=0,
        le=300,
    )

    max_execution_seconds: int = Field(
        default=300,
        gt=0,
        le=3600,
    )

    @model_validator(mode="after")
    def validate_timeout_limits(self):
        """Ensure connection and operation limits are consistent."""

        if self.connection_timeout_seconds > self.timeout_seconds:
            raise ValueError(
                "Connection timeout cannot exceed total timeout"
            )

        if self.timeout_seconds > self.max_execution_seconds:
            raise ValueError(
                "Operation timeout cannot exceed maximum execution duration"
            )

        return self


class RecoveryExecutionMetadata(BaseModel):
    """Immutable metadata describing an individual recovery attempt."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    execution_id: UUID
    request_id: UUID

    service_name: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )

    capability_id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )

    attempt_number: int = Field(
        default=1,
        ge=1,
        le=100,
    )

    started_at: datetime

    completed_at: datetime | None = None

    timeout_seconds: int = Field(
        gt=0,
        le=3600,
    )

    correlation_id: UUID

    @model_validator(mode="after")
    def validate_execution_metadata(self):
        """Enforce timestamp and execution duration consistency."""

        if self.started_at.utcoffset() is None:
            raise ValueError(
                "Execution start timestamp must be timezone-aware"
            )

        if self.completed_at is not None:
            if self.completed_at.utcoffset() is None:
                raise ValueError(
                    "Execution completion timestamp must be timezone-aware"
                )

            if self.completed_at < self.started_at:
                raise ValueError(
                    "Execution cannot complete before it starts"
                )

            duration = (
                self.completed_at - self.started_at
            ).total_seconds()

            if duration > self.timeout_seconds:
                raise ValueError(
                    "Execution duration cannot exceed configured timeout"
                )

        return self


class RecoveryResult(BaseModel):
    """Standardized outcome returned by a recovery adapter.

    SUCCEEDED means the adapter operation completed successfully.
    It does not independently prove that the target service is healthy.
    """

    model_config = ConfigDict(extra="forbid")

    execution_id: UUID
    request_id: UUID

    service_name: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )

    capability_id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )

    adapter_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )

    outcome: RecoveryOutcome

    started_at: datetime
    completed_at: datetime

    result_data: dict[str, Any] | None = None

    error_code: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    error_message: str | None = Field(
        default=None,
        min_length=1,
        max_length=2000,
    )

    @field_validator("result_data")
    @classmethod
    def validate_json_result_data(cls, value: dict[str, Any] | None):
        """Reject result data that cannot be represented as strict JSON."""

        if value is not None:
            try:
                json.dumps(value, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    "Recovery result data must contain only valid JSON values"
                ) from exc

        return value

    @model_validator(mode="after")
    def validate_recovery_result(self):
        """Enforce timestamp and outcome consistency."""

        timestamps = (self.started_at, self.completed_at)

        for timestamp in timestamps:
            if timestamp.utcoffset() is None:
                raise ValueError(
                    "Recovery result timestamps must be timezone-aware"
                )

        if self.completed_at < self.started_at:
            raise ValueError(
                "Recovery completion cannot precede its start"
            )

        if self.outcome == "SUCCEEDED":
            if self.result_data is None:
                raise ValueError(
                    "Successful recovery requires result_data"
                )

            if self.error_code or self.error_message:
                raise ValueError(
                    "Successful recovery cannot contain failure details"
                )

        if self.outcome == "FAILED":
            if not self.error_code:
                raise ValueError(
                    "Failed recovery requires an error_code"
                )

            if self.result_data is not None:
                raise ValueError(
                    "Failed recovery cannot contain successful result_data"
                )

        if self.outcome == "PARTIAL":
            if self.result_data is None:
                raise ValueError(
                    "Partial recovery requires result_data"
                )

            if not self.error_code:
                raise ValueError(
                    "Partial recovery requires an error_code explaining incomplete work"
                )

        return self


