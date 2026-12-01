from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    JSON,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class RemediationApprovalRequest(Base):
    """Persist a human approval request without authorizing execution."""

    __tablename__ = "remediation_approval_requests"

    __table_args__ = (
        UniqueConstraint(
            "recommendation_id",
            "validation_id",
            name="uq_approval_recommendation_validation",
        ),
        CheckConstraint(
            "status IN "
            "('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED', 'CANCELLED')",
            name="ck_approval_status",
        ),
        CheckConstraint(
            "execution_authorized = FALSE",
            name="ck_approval_execution_not_authorized",
        ),
        CheckConstraint(
            "execution_status = 'NOT_EXECUTED'",
            name="ck_approval_execution_not_executed",
        ),
    )

    approval_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    recommendation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    validation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    policy_version: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    
    authorization_evidence: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        index=True,
    )

    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )

    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    approver_subject: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    decision_reason: Mapped[str | None] = mapped_column(
        String(2000),
        nullable=True,
    )

    execution_authorized: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    execution_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="NOT_EXECUTED",
    )


