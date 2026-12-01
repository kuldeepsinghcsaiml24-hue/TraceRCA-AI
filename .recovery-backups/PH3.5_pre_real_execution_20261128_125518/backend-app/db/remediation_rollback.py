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


class RemediationRollbackRecord(Base):
    """Persist one controlled rollback attempt per remediation execution."""

    __tablename__ = "remediation_rollback_records"

    __table_args__ = (
        UniqueConstraint(
            "execution_id",
            name="uq_rollback_execution",
        ),
        UniqueConstraint(
            "idempotency_key",
            name="uq_rollback_idempotency_key",
        ),
        CheckConstraint(
            "status IN "
            "('PENDING', 'AUTHORIZED', 'RUNNING', "
            "'SUCCEEDED', 'FAILED', 'CANCELLED')",
            name="ck_rollback_status",
        ),
        Index("ix_rollback_incident_id", "incident_id"),
        Index("ix_rollback_verification_id", "verification_id"),
        Index("ix_rollback_status", "status"),
        Index("ix_rollback_requested_at", "requested_at"),
    )

    rollback_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    execution_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "remediation_execution_records.execution_id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    verification_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "health_verification_records.verification_id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    strategy_id: Mapped[str] = mapped_column(
        String(100),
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
