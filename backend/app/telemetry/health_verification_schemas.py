from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


HealthStatus = Literal[
    "HEALTHY",
    "DEGRADED",
    "UNHEALTHY",
    "INSUFFICIENT_DATA",
]

HealthEvidenceStatus = Literal[
    "AVAILABLE",
    "PARTIAL",
    "INSUFFICIENT",
]


class HealthVerificationRequest(BaseModel):
    """Request to verify the health of a remediated service."""

    model_config = ConfigDict(extra="forbid")

    execution_id: UUID


class HealthMetricMeasurement(BaseModel):
    """Aggregated observation for one telemetry metric."""

    model_config = ConfigDict(extra="forbid")

    metric_name: str = Field(min_length=1, max_length=255)
    sample_count: int = Field(ge=1)
    average_value: float
    latest_value: float


class HealthWindowMeasurement(BaseModel):
    """Health evidence collected for a specific service and time window."""

    model_config = ConfigDict(extra="forbid")

    service_name: str = Field(min_length=1, max_length=255)

    window_start: datetime
    window_end: datetime

    classified_span_count: int = Field(ge=0)
    error_span_count: int = Field(ge=0)

    average_latency_ms: float | None = Field(default=None, ge=0)
    p95_latency_ms: float | None = Field(default=None, ge=0)

    error_rate_pct: float | None = Field(default=None, ge=0, le=100)

    metrics: list[HealthMetricMeasurement] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_measurement(self):
        if self.window_start.tzinfo is None or self.window_start.utcoffset() is None:
            raise ValueError("window_start must be timezone-aware")

        if self.window_end.tzinfo is None or self.window_end.utcoffset() is None:
            raise ValueError("window_end must be timezone-aware")

        if self.window_end <= self.window_start:
            raise ValueError("window_end must be later than window_start")

        if self.error_span_count > self.classified_span_count:
            raise ValueError(
                "error_span_count cannot exceed classified_span_count"
            )

        if self.classified_span_count == 0 and self.error_span_count > 0:
            raise ValueError("Error spans require classified span samples")

        return self


class HealthVerificationResult(BaseModel):
    """Final health verification result linked to a remediation execution."""

    model_config = ConfigDict(extra="forbid")

    verification_id: UUID
    execution_id: UUID
    incident_id: UUID

    service_name: str = Field(min_length=1, max_length=255)

    status: HealthStatus
    evidence_status: HealthEvidenceStatus

    baseline: HealthWindowMeasurement | None = None
    post_remediation: HealthWindowMeasurement | None = None

    findings: list[str] = Field(default_factory=list)
    evaluated_at: datetime

    @model_validator(mode="after")
    def validate_result(self):
        if self.evaluated_at.tzinfo is None or self.evaluated_at.utcoffset() is None:
            raise ValueError("evaluated_at must be timezone-aware")

        for measurement in (self.baseline, self.post_remediation):
            if measurement is not None and measurement.service_name != self.service_name:
                raise ValueError(
                    "Measurement service_name must match verification service_name"
                )

        if self.status == "HEALTHY":
            if self.evidence_status != "AVAILABLE":
                raise ValueError(
                    "A HEALTHY result requires available evidence"
                )
            if self.baseline is None or self.post_remediation is None:
                raise ValueError(
                    "A HEALTHY result requires baseline and post-remediation measurements"
                )

        if self.status == "DEGRADED":
            if self.baseline is None or self.post_remediation is None:
                raise ValueError(
                    "A DEGRADED result requires baseline and post-remediation measurements"
                )

        if self.status == "INSUFFICIENT_DATA":
            if self.evidence_status == "AVAILABLE":
                raise ValueError(
                    "INSUFFICIENT_DATA cannot have fully available evidence"
                )

        return self

