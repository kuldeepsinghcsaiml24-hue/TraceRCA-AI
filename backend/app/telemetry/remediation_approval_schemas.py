from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


ApprovalStatus = Literal[
    "PENDING",
    "APPROVED",
    "REJECTED",
    "EXPIRED",
    "CANCELLED",
]


class RemediationApprovalCreate(BaseModel):
    """Contract for requesting human approval of a policy-eligible action."""

    incident_id: UUID
    recommendation_id: UUID
    validation_id: UUID

    policy_version: str = Field(
        min_length=1,
        max_length=50,
    )

    expires_in_minutes: int = Field(
        default=30,
        ge=1,
        le=10080,
    )


class RemediationApprovalDecision(BaseModel):
    """Contract for an approver's decision.

    Approver identity must come from trusted authentication context,
    never from this request body.
    """

    decision: Literal["APPROVED", "REJECTED"]

    reason: str | None = Field(
        default=None,
        max_length=2000,
    )


class RemediationApprovalResponse(BaseModel):
    """Public representation of a persisted approval request."""

    model_config = ConfigDict(from_attributes=True)

    approval_id: UUID
    incident_id: UUID
    recommendation_id: UUID
    validation_id: UUID

    policy_version: str
    status: ApprovalStatus

    requested_at: datetime
    expires_at: datetime
    decided_at: datetime | None = None

    approver_subject: str | None = None
    decision_reason: str | None = None

    execution_authorized: Literal[False] = False
    execution_status: Literal["NOT_EXECUTED"] = "NOT_EXECUTED"

    @model_validator(mode="after")
    def validate_approval_safety(self):
        if self.status in {"APPROVED", "REJECTED"}:
            if self.decided_at is None:
                raise ValueError(
                    "A completed decision must include decided_at"
                )

            if not self.approver_subject:
                raise ValueError(
                    "A completed decision must identify the trusted approver"
                )

        if self.execution_authorized:
            raise ValueError(
                "Human approval must never authorize remediation execution"
            )

        return self
