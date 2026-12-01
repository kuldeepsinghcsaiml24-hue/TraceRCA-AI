from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


RollbackStatus = Literal[
    "PENDING",
    "AUTHORIZED",
    "RUNNING",
    "SUCCEEDED",
    "FAILED",
    "CANCELLED",
]


class RemediationRollbackRequest(BaseModel):
    """Request to create a rollback for an eligible remediation execution."""

    model_config = ConfigDict(extra="forbid")

    execution_id: UUID

    idempotency_key: str = Field(
        min_length=16,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )


class RemediationRollbackRecord(BaseModel):
    """Internal rollback lifecycle and authorization audit contract."""

    model_config = ConfigDict(extra="forbid")

    rollback_id: UUID
    execution_id: UUID
    verification_id: UUID
    incident_id: UUID

    strategy_id: str = Field(min_length=1, max_length=100)
    handler_id: str = Field(min_length=1, max_length=100)

    status: RollbackStatus = "PENDING"

    idempotency_key: str = Field(
        min_length=16,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )

    requested_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None

    requested_by: str = Field(min_length=1, max_length=255)

    authorized_by: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
    )
    authorized_at: datetime | None = None

    result: dict[str, Any] | None = None
    error_code: str | None = Field(default=None, max_length=100)
    error_message: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_rollback_lifecycle(self):
        """Enforce timestamp, authorization, and outcome consistency."""

        timestamps = [
            self.requested_at,
            self.authorized_at,
            self.started_at,
            self.completed_at,
        ]

        for timestamp in timestamps:
            if timestamp is not None and timestamp.utcoffset() is None:
                raise ValueError(
                    "Rollback timestamps must be timezone-aware"
                )

        if self.authorized_at and self.authorized_at < self.requested_at:
            raise ValueError(
                "Rollback cannot be authorized before it was requested"
            )

        if self.started_at:
            reference_time = self.authorized_at or self.requested_at

            if self.started_at < reference_time:
                raise ValueError(
                    "Rollback cannot start before authorization"
                )

        if self.completed_at:
            reference_time = self.started_at or self.requested_at

            if self.completed_at < reference_time:
                raise ValueError(
                    "Rollback cannot complete before it starts"
                )

        if self.status in {
            "AUTHORIZED",
            "RUNNING",
            "SUCCEEDED",
            "FAILED",
        }:
            if self.authorized_by is None or self.authorized_at is None:
                raise ValueError(
                    "Authorized rollback states require authorization audit fields"
                )

        if self.status in {"RUNNING", "SUCCEEDED", "FAILED"}:
            if self.started_at is None:
                raise ValueError(
                    "Running and completed rollback states require started_at"
                )

        if self.status in {"SUCCEEDED", "FAILED", "CANCELLED"}:
            if self.completed_at is None:
                raise ValueError(
                    "Terminal rollback states require completed_at"
                )

        if self.status == "RUNNING" and self.completed_at is not None:
            raise ValueError(
                "Running rollback cannot have completed_at"
            )

        if self.status == "SUCCEEDED":
            if self.result is None:
                raise ValueError(
                    "Successful rollback requires a result"
                )

            if self.error_code or self.error_message:
                raise ValueError(
                    "Successful rollback cannot contain failure details"
                )

        if self.status == "FAILED":
            if not self.error_code:
                raise ValueError(
                    "Failed rollback requires an error_code"
                )

        if self.status != "FAILED":
            if self.error_code or self.error_message:
                raise ValueError(
                    "Failure details are only valid for failed rollbacks"
                )

        if self.status != "SUCCEEDED" and self.result is not None:
            raise ValueError(
                "Only successful rollbacks may contain a result"
            )

        return self


class RemediationRollbackResponse(BaseModel):
    """Rollback status returned to authorized API consumers."""

    model_config = ConfigDict(from_attributes=True)

    rollback_id: UUID
    execution_id: UUID
    verification_id: UUID
    incident_id: UUID

    strategy_id: str
    handler_id: str
    status: RollbackStatus

    requested_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None

    requested_by: str

    result: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
