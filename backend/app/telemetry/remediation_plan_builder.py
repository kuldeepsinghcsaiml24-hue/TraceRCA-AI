"""Build structured, advisory remediation plans from RCA results.

This module organizes recommendations into an incident-specific plan.
It does not validate execution policies, authorize actions, or execute
remediation. Those responsibilities belong to later Part 3 milestones.
"""

from .rca_models import RCAResult
from .incident import IncidentEvidence
from .remediation_models import RemediationPlan
from .remediation_recommender import generate_recommendations
from .remediation_schemas import RemediationPlanResponse


def _determine_plan_status(recommendations: list) -> str:
    """Determine plan status from the generated recommendations."""

    if not recommendations:
        return "NO_RECOMMENDATIONS"

    if all(
        recommendation.recommendation_type == "INVESTIGATION"
        for recommendation in recommendations
    ):
        return "INVESTIGATION_REQUIRED"

    return "RECOMMENDATIONS_AVAILABLE"


def _unique_limitations(limitations: list[str]) -> list[str]:
    """Preserve limitation order while removing duplicate entries."""

    result: list[str] = []

    for limitation in limitations:
        if limitation and limitation not in result:
            result.append(limitation)

    return result


def build_remediation_plan(
    rca_result: RCAResult,
    evidence: IncidentEvidence | None = None,
) -> RemediationPlan:
    """Build a validated remediation plan from an RCA result.

    The builder preserves the original incident and investigation metadata,
    includes all generated recommendations, and carries forward RCA
    limitations.

    The resulting plan is advisory only. It does not authorize or execute
    any recommended action.
    """

    recommendations = generate_recommendations(rca_result, evidence)

    plan_status = _determine_plan_status(recommendations)

    return RemediationPlan(
        incident_id=rca_result.incident_id,
        evidence_status=rca_result.evidence_status,
        investigation_status=rca_result.investigation_status,
        plan_status=plan_status,
        recommendations=recommendations,
        limitations=_unique_limitations(rca_result.limitations),
    )


def build_remediation_plan_response(
    rca_result: RCAResult,
    evidence: IncidentEvidence | None = None,
) -> RemediationPlanResponse:
    """Build the public response wrapper for a remediation plan."""

    plan = build_remediation_plan(rca_result, evidence)

    return RemediationPlanResponse(
        incident_id=rca_result.incident_id,
        plan=plan,
    )
