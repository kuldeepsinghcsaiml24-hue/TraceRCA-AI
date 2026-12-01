"""Policy validation contracts for advisory remediation recommendations.

Policy validation determines whether a recommendation may proceed to
human approval. It does not approve or execute remediation.
"""

from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, model_validator


PolicyDecision = Literal[
    "ELIGIBLE_FOR_APPROVAL",
    "INVESTIGATION_ONLY",
    "BLOCKED",
]

PolicyPlanStatus = Literal[
    "VALIDATED",
    "PARTIALLY_BLOCKED",
    "BLOCKED",
    "NO_RECOMMENDATIONS",
]


class PolicyViolation(BaseModel):
    """A specific policy rule outcome associated with a recommendation."""

    rule_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=1000)
    severity: Literal["INFO", "WARNING", "ERROR"]


class RecommendationPolicyResult(BaseModel):
    """Policy evaluation result for one remediation recommendation."""

    validation_id: UUID = Field(default_factory=uuid4)
    recommendation_id: UUID
    candidate_id: UUID

    decision: PolicyDecision

    violations: list[PolicyViolation] = Field(default_factory=list)
    warnings: list[PolicyViolation] = Field(default_factory=list)

    policy_version: str = Field(min_length=1, max_length=50)

    human_approval_required: Literal[True] = True
    execution_authorized: Literal[False] = False
    execution_status: Literal["NOT_EXECUTED"] = "NOT_EXECUTED"

    @model_validator(mode="after")
    def validate_policy_result(self):
        """Keep policy decisions consistent with their rule outcomes."""

        if self.decision == "BLOCKED":
            if not self.violations:
                raise ValueError(
                    "Blocked recommendations must contain policy violations"
                )

        if self.decision != "BLOCKED" and self.violations:
            raise ValueError(
                "Non-blocked recommendations cannot contain blocking violations"
            )

        if self.decision == "INVESTIGATION_ONLY":
            if self.execution_authorized:
                raise ValueError(
                    "Investigation-only recommendations cannot be authorized"
                )

        return self


class RemediationPolicyValidation(BaseModel):
    """Incident-level policy validation result for a remediation plan."""

    incident_id: UUID

    validation_status: PolicyPlanStatus

    recommendation_results: list[RecommendationPolicyResult] = Field(
        default_factory=list
    )

    policy_version: str = Field(min_length=1, max_length=50)

    limitations: list[str] = Field(default_factory=list)

    human_approval_required: Literal[True] = True
    execution_authorized: Literal[False] = False
    execution_status: Literal["NOT_EXECUTED"] = "NOT_EXECUTED"

    @model_validator(mode="after")
    def validate_plan_status(self):
        """Ensure the plan status matches individual policy decisions."""

        if not self.recommendation_results:
            if self.validation_status != "NO_RECOMMENDATIONS":
                raise ValueError(
                    "An empty validation result must use NO_RECOMMENDATIONS"
                )
            return self

        decisions = {
            result.decision
            for result in self.recommendation_results
        }

        if decisions == {"BLOCKED"}:
            expected_status = "BLOCKED"
        elif "BLOCKED" in decisions:
            expected_status = "PARTIALLY_BLOCKED"
        else:
            expected_status = "VALIDATED"

        if self.validation_status != expected_status:
            raise ValueError(
                "Policy validation status does not match recommendation decisions"
            )

        if any(not item.strip() for item in self.limitations):
            raise ValueError("Policy limitations cannot contain empty strings")

        return self
