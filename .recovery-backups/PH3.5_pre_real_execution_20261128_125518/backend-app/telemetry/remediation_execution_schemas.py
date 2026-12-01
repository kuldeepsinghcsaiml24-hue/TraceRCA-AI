from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


ExecutionStatus = Literal[
    "PENDING",
    "AUTHORIZED",
    "RUNNING",
    "SUCCEEDED",
    "FAILED",
    "CANCELLED",
]


class RemediationExecutionRequest(BaseModel):
    """Request to execute an existing human-approved remediation."""

    model_config = ConfigDict(extra="forbid")

    approval_id: UUID

    idempotency_key: str = Field(
        min_length=16,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )


class RemediationExecutionRecord(BaseModel):
    """Internal execution lifecycle contract.

    This model records execution state. It does not execute actions,
    grant authorization, or accept arbitrary infrastructure commands.
    """

    model_config = ConfigDict(extra="forbid")

    execution_id: UUID
    approval_id: UUID
    incident_id: UUID
    recommendation_id: UUID
    validation_id: UUID

    handler_id: str = Field(
        min_length=1,
        max_length=100,
    )

    status: ExecutionStatus = "PENDING"

    idempotency_key: str = Field(
        min_length=16,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )

    requested_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None

    requested_by: str = Field(
        min_length=1,
        max_length=255,
    )

    result: dict[str, Any] | None = None

    error_code: str | None = Field(
        default=None,
        max_length=100,
    )

    error_message: str | None = Field(
        default=None,
        max_length=2000,
    )

    @model_validator(mode="after")
    def validate_execution_lifecycle(self):
        """Enforce timestamp and outcome consistency."""

        timestamps = [
            self.requested_at,
            self.started_at,
            self.completed_at,
        ]

        for timestamp in timestamps:
            if timestamp is not None and timestamp.utcoffset() is None:
                raise ValueError(
                    "Execution timestamps must be timezone-aware"
                )

        if self.started_at and self.started_at < self.requested_at:
            raise ValueError(
                "Execution cannot start before it was requested"
            )

        if self.completed_at:
            reference_time = self.started_at or self.requested_at

            if self.completed_at < reference_time:
                raise ValueError(
                    "Execution cannot complete before it starts"
                )

        if self.status in {"RUNNING", "SUCCEEDED", "FAILED"}:
            if self.started_at is None:
                raise ValueError(
                    "Started execution states require started_at"
                )

        if self.status in {"SUCCEEDED", "FAILED", "CANCELLED"}:
            if self.completed_at is None:
                raise ValueError(
                    "Terminal execution states require completed_at"
                )

        if self.status == "RUNNING" and self.completed_at is not None:
            raise ValueError(
                "Running execution cannot have completed_at"
            )

        if self.status == "SUCCEEDED":
            if self.result is None:
                raise ValueError(
                    "Successful execution requires a result"
                )

            if self.error_code or self.error_message:
                raise ValueError(
                    "Successful execution cannot contain failure details"
                )

        if self.status == "FAILED":
            if not self.error_code:
                raise ValueError(
                    "Failed execution requires an error_code"
                )

        if self.status != "FAILED":
            if self.error_code or self.error_message:
                raise ValueError(
                    "Failure details are only valid for failed executions"
                )

        if self.status != "SUCCEEDED" and self.result is not None:
            raise ValueError(
                "Only successful executions may contain a result"
            )

        return self


class RemediationExecutionResponse(BaseModel):
    """Execution status returned to authorized API consumers."""

    model_config = ConfigDict(from_attributes=True)

    execution_id: UUID
    approval_id: UUID
    incident_id: UUID
    recommendation_id: UUID

    handler_id: str
    status: ExecutionStatus

    requested_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None

    requested_by: str

    result: dict[str, Any] | None = None

    error_code: str | None = None
    error_message: str | None = None
