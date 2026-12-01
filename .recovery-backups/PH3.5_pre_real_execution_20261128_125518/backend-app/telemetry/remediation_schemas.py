from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from .remediation_models import RemediationPlan


class RemediationPlanResponse(BaseModel):
    """Public response contract for a remediation recommendation plan.

    The response communicates recommendations only. It does not
    authorize or execute any remediation action.
    """

    incident_id: UUID
    plan: RemediationPlan

    disclaimer: str = Field(
        default=(
            "These are advisory recommendations only. "
            "No remediation action has been executed or authorized. "
            "Policy validation and human approval are required "
            "before any future execution."
        ),
        min_length=1,
        max_length=2000,
    )

    @model_validator(mode="after")
    def validate_incident_reference(self):
        """Ensure the response and plan refer to the same incident."""

        if self.incident_id != self.plan.incident_id:
            raise ValueError(
                "Response incident_id must match remediation plan incident_id"
            )

        return self
