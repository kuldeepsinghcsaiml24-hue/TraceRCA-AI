from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .health_verification_schemas import (
    HealthEvidenceStatus,
    HealthStatus,
    HealthWindowMeasurement,
)


ComparisonOutcome = Literal[
    "IMPROVED",
    "WORSENED",
    "UNCHANGED",
    "UNAVAILABLE",
    "NOT_CLASSIFIED",
]

ComparisonDirection = Literal[
    "LOWER_IS_BETTER",
    "HIGHER_IS_BETTER",
    "UNKNOWN",
]


class HealthSignalComparison(BaseModel):
    """Relative comparison of one primary health signal."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    signal_name: Literal[
        "error_rate_pct",
        "average_latency_ms",
        "p95_latency_ms",
    ]

    direction: Literal["LOWER_IS_BETTER"] = "LOWER_IS_BETTER"

    baseline_value: float | None = None
    post_remediation_value: float | None = None

    absolute_change: float | None = None
    percentage_change: float | None = None

    outcome: ComparisonOutcome

    @model_validator(mode="after")
    def validate_comparison(self):
        values_available = (
            self.baseline_value is not None
            and self.post_remediation_value is not None
        )

        if self.outcome == "UNAVAILABLE" and values_available:
            raise ValueError(
                "UNAVAILABLE comparisons cannot contain both values."
            )

        if self.outcome != "UNAVAILABLE" and not values_available:
            raise ValueError(
                "Classified comparisons require baseline and post values."
            )

        if self.outcome == "NOT_CLASSIFIED":
            raise ValueError(
                "Primary health signals must have a classified outcome."
            )

        return self


class HealthMetricComparison(BaseModel):
    """Comparison of a matching metric with an explicit direction."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    metric_name: str = Field(min_length=1, max_length=255)

    direction: ComparisonDirection = "UNKNOWN"

    baseline_value: float | None = None
    post_remediation_value: float | None = None

    baseline_sample_count: int = Field(default=0, ge=0)
    post_remediation_sample_count: int = Field(default=0, ge=0)

    absolute_change: float | None = None
    percentage_change: float | None = None

    outcome: ComparisonOutcome

    @model_validator(mode="after")
    def validate_comparison(self):
        values_available = (
            self.baseline_value is not None
            and self.post_remediation_value is not None
        )

        if self.outcome == "UNAVAILABLE":
            if values_available:
                raise ValueError(
                    "UNAVAILABLE metric comparisons cannot contain both values."
                )
            return self

        if not values_available:
            raise ValueError(
                "Metric comparisons require baseline and post values."
            )

        if self.direction == "UNKNOWN":
            if self.outcome != "NOT_CLASSIFIED":
                raise ValueError(
                    "Metrics with unknown direction must be NOT_CLASSIFIED."
                )
        elif self.outcome == "NOT_CLASSIFIED":
            raise ValueError(
                "Metrics with a known direction must have a classified outcome."
            )

        return self


class HealthComparisonResult(BaseModel):
    """Relative health assessment following remediation."""

    model_config = ConfigDict(extra="forbid")

    verification_id: UUID
    execution_id: UUID
    incident_id: UUID

    service_name: str = Field(min_length=1, max_length=255)

    status: HealthStatus
    evidence_status: HealthEvidenceStatus

    baseline: HealthWindowMeasurement | None = None
    post_remediation: HealthWindowMeasurement | None = None

    primary_comparisons: list[HealthSignalComparison] = Field(
        default_factory=list
    )
    metric_comparisons: list[HealthMetricComparison] = Field(
        default_factory=list
    )

    findings: list[str] = Field(default_factory=list)
    evaluated_at: datetime

    @model_validator(mode="after")
    def validate_result(self):
        if self.evaluated_at.tzinfo is None or self.evaluated_at.utcoffset() is None:
            raise ValueError("evaluated_at must be timezone-aware.")

        for measurement in (self.baseline, self.post_remediation):
            if measurement is not None:
                if measurement.service_name != self.service_name:
                    raise ValueError(
                        "Measurement service_name must match result service_name."
                    )

        if self.status == "HEALTHY":
            if self.evidence_status != "AVAILABLE":
                raise ValueError(
                    "HEALTHY requires AVAILABLE evidence."
                )

            if self.baseline is None or self.post_remediation is None:
                raise ValueError(
                    "HEALTHY requires both health measurements."
                )

            if not self.primary_comparisons:
                raise ValueError(
                    "HEALTHY requires at least one primary comparison."
                )

            if any(
                item.outcome in ("WORSENED", "UNAVAILABLE")
                for item in self.primary_comparisons
            ):
                raise ValueError(
                    "HEALTHY cannot contain worsened or unavailable primary signals."
                )

        if self.status == "INSUFFICIENT_DATA":
            if self.evidence_status == "AVAILABLE":
                raise ValueError(
                    "INSUFFICIENT_DATA cannot have AVAILABLE evidence."
                )

        return self
