from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, model_validator

from .rca_models import (
    EvidenceConfidenceAssessment,
    VerificationStatus,
)


RemediationCategory = Literal[
    "SERVICE_UNAVAILABLE",
    "HIGH_CPU",
    "DATABASE_CONNECTION_EXHAUSTION",
    "HIGH_LATENCY",
    "MEMORY_PRESSURE",
    "UNKNOWN",
]

ClassificationStatus = Literal[
    "SUPPORTED",
    "AMBIGUOUS",
    "UNSUPPORTED",
]

RecommendationType = Literal[
    "REMEDIATION",
    "INVESTIGATION",
]

RecommendationPriority = Literal[
    "CRITICAL",
    "HIGH",
    "MEDIUM",
    "LOW",
    "UNASSIGNED",
]

RiskLevel = Literal[
    "LOW",
    "MODERATE",
    "HIGH",
]

ImpactLevel = Literal[
    "LOW",
    "MODERATE",
    "HIGH",
]


class RemediationRecommendation(BaseModel):
    """An evidence-linked recommendation derived from an RCA candidate.

    This model describes a proposed action only. It does not execute
    remediation or authorize infrastructure changes.
    """

    recommendation_id: UUID = Field(default_factory=uuid4)

    candidate_id: UUID
    service_name: str = Field(min_length=1, max_length=255)

    category: RemediationCategory = "UNKNOWN"
    classification_status: ClassificationStatus = "UNSUPPORTED"

    strategy_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    recommendation_type: RecommendationType = "INVESTIGATION"

    recommended_action: str = Field(
        min_length=1,
        max_length=2000,
    )

    rationale: str = Field(
        min_length=1,
        max_length=3000,
    )

    priority: RecommendationPriority = "UNASSIGNED"

    risk_level: RiskLevel | None = None
    impact_level: ImpactLevel | None = None
    expected_impact: str | None = Field(
        default=None,
        max_length=2000,
    )

    source_ranking_score: float = Field(ge=0, le=100)

    source_confidence_assessment: (
        EvidenceConfidenceAssessment | None
    ) = None

    source_verification_status: VerificationStatus = "HYPOTHESIS"

    supporting_evidence_ids: list[int | UUID] = Field(
        default_factory=list
    )

    contradictory_evidence_ids: list[int | UUID] = Field(
        default_factory=list
    )

    limitations: list[str] = Field(default_factory=list)

    execution_status: Literal["NOT_EXECUTED"] = "NOT_EXECUTED"

    @model_validator(mode="after")
    def validate_recommendation(self):
        """Enforce conservative classification and execution boundaries."""

        if self.classification_status == "UNSUPPORTED":
            if self.category != "UNKNOWN":
                raise ValueError(
                    "Unsupported classifications must use UNKNOWN category"
                )

            if self.strategy_id is not None:
                raise ValueError(
                    "Unsupported classifications cannot reference a strategy"
                )

            if self.recommendation_type != "INVESTIGATION":
                raise ValueError(
                    "Unsupported classifications must remain investigation-only"
                )

        if self.classification_status == "SUPPORTED":
            if self.category == "UNKNOWN":
                raise ValueError(
                    "Supported classifications must have a known category"
                )

            if self.strategy_id is None:
                raise ValueError(
                    "Supported classifications must reference a strategy"
                )

        if self.recommendation_type == "REMEDIATION":
            if self.classification_status != "SUPPORTED":
                raise ValueError(
                    "Remediation recommendations require SUPPORTED classification"
                )

        if self.source_verification_status == "REJECTED":
            if self.recommendation_type != "INVESTIGATION":
                raise ValueError(
                    "Rejected RCA candidates must remain investigation-only"
                )

        if self.classification_status == "AMBIGUOUS":
            if self.recommendation_type != "INVESTIGATION":
                raise ValueError(
                    "Ambiguous classifications must remain investigation-only"
                )

        if self.recommendation_type == "INVESTIGATION":
            if self.priority == "CRITICAL":
                raise ValueError(
                    "Investigation-only recommendations cannot have CRITICAL priority"
                )

        if any(not item.strip() for item in self.limitations):
            raise ValueError("Limitations cannot contain empty strings")

        return self


class RemediationPlan(BaseModel):
    """Structured recommendation plan generated from an RCA investigation.

    A plan is advisory. Policy validation, human approval and execution
    belong to later Part 3 milestones.
    """

    incident_id: UUID

    evidence_status: Literal[
        "AVAILABLE",
        "PARTIAL",
        "NONE",
    ]

    investigation_status: Literal[
        "CANDIDATES_FOUND",
        "INSUFFICIENT_EVIDENCE",
        "NO_CANDIDATES",
    ]

    plan_status: Literal[
        "RECOMMENDATIONS_AVAILABLE",
        "INVESTIGATION_REQUIRED",
        "NO_RECOMMENDATIONS",
    ]

    recommendations: list[RemediationRecommendation] = Field(
        default_factory=list
    )

    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_plan(self):
        """Keep plan status consistent with its recommendations."""

        if not self.recommendations:
            if self.plan_status != "NO_RECOMMENDATIONS":
                raise ValueError(
                    "An empty plan must have NO_RECOMMENDATIONS status"
                )

        elif all(
            item.recommendation_type == "INVESTIGATION"
            for item in self.recommendations
        ):
            if self.plan_status != "INVESTIGATION_REQUIRED":
                raise ValueError(
                    "Investigation-only plans must have "
                    "INVESTIGATION_REQUIRED status"
                )

        elif self.plan_status != "RECOMMENDATIONS_AVAILABLE":
            raise ValueError(
                "Plans containing remediation recommendations must "
                "have RECOMMENDATIONS_AVAILABLE status"
            )

        if any(not item.strip() for item in self.limitations):
            raise ValueError("Plan limitations cannot contain empty strings")

        return self

