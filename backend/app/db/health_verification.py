import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from backend.app.db.base import Base


class HealthVerificationRecord(Base):
    __tablename__ = "health_verification_records"

    verification_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    execution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "remediation_execution_records.execution_id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
    service_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )
    evidence_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    baseline: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    post_remediation: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    primary_comparisons: Mapped[list] = mapped_column(JSON, nullable=False)
    metric_comparisons: Mapped[list] = mapped_column(JSON, nullable=False)
    findings: Mapped[list] = mapped_column(JSON, nullable=False)

    evaluated_at: Mapped[object] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "execution_id",
            name="uq_health_verification_execution",
        ),
        CheckConstraint(
            "status IN ('HEALTHY', 'DEGRADED', 'UNHEALTHY', 'INSUFFICIENT_DATA')",
            name="ck_health_verification_status",
        ),
        CheckConstraint(
            "evidence_status IN ('AVAILABLE', 'PARTIAL', 'INSUFFICIENT')",
            name="ck_health_verification_evidence_status",
        ),
        Index("ix_health_verification_incident_id", "incident_id"),
        Index("ix_health_verification_status", "status"),
        Index("ix_health_verification_evaluated_at", "evaluated_at"),
    )
