from typing import Any
from uuid import UUID

from pydantic import BaseModel, model_validator

from .incident import IncidentEvidence
from .rca_models import RCAResult
from .remediation_schemas import RemediationPlanResponse
from .remediation_policy_models import RemediationPolicyValidation


class RCAAnalysisResponse(BaseModel):
    """Validate the public response contract for RCA analysis."""

    incident_id: UUID
    evidence: IncidentEvidence
    root_cause_analysis: RCAResult
    explanations: dict[str, Any]
    remediation_plan: RemediationPlanResponse | None = None
    policy_validation: RemediationPolicyValidation | None = None
    disclaimer: str

    @model_validator(mode="after")
    def validate_policy_incident_reference(self):
        """Ensure policy validation belongs to the same incident."""

        if self.policy_validation is not None:
            if self.policy_validation.incident_id != self.incident_id:
                raise ValueError(
                    "Policy validation incident_id must match RCA incident_id"
                )

        if self.remediation_plan is not None:
            if self.remediation_plan.incident_id != self.incident_id:
                raise ValueError(
                    "Remediation plan incident_id must match RCA incident_id"
                )

        return self
