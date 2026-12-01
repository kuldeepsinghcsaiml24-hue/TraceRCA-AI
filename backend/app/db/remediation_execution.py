from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class RemediationExecutionRecord(Base):
    """Persist one controlled remediation execution attempt per approval."""

    __tablename__ = "remediation_execution_records"

    __table_args__ = (
        UniqueConstraint(
            "approval_id",
            name="uq_execution_approval",
        ),
        UniqueConstraint(
            "idempotency_key",
            name="uq_execution_idempotency_key",
        ),
        CheckConstraint(
            "status IN "
            "('PENDING', 'AUTHORIZED', 'RUNNING', "
            "'SUCCEEDED', 'FAILED', 'CANCELLED')",
            name="ck_execution_status",
        ),
        Index("ix_execution_incident_id", "incident_id"),
        Index("ix_execution_recommendation_id", "recommendation_id"),
        Index("ix_execution_status", "status"),
        Index("ix_execution_requested_at", "requested_at"),
    )

    execution_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    approval_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "remediation_approval_requests.approval_id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    recommendation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    validation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    handler_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    requested_by: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    authorized_by: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    authorized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    authorization_policy_version: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    result: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        String(2000),
        nullable=True,
    )

