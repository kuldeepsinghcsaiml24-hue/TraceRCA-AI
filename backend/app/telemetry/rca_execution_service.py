from sqlalchemy.ext.asyncio import AsyncSession

from .incident import IncidentContext
from .incident_evidence_service import build_incident_evidence
from .rca_api_schemas import RCAAnalysisResponse
from .rca_engine import rank_root_causes
from .rca_explainer import explain_root_causes
from .remediation_plan_builder import build_remediation_plan_response
from .remediation_policy_service import validate_plan_policy


RCA_DISCLAIMER = (
    "Rankings are heuristic hypotheses, not calibrated "
    "probabilities or proof of causation."
)


async def execute_rca_analysis(
    db: AsyncSession,
    incident: IncidentContext,
) -> RCAAnalysisResponse:
    """Execute RCA, generate recommendations, and validate their policies."""

    evidence = await build_incident_evidence(
        db=db,
        incident=incident,
    )
    analysis = rank_root_causes(evidence)
    explanations = explain_root_causes(evidence, analysis)

    remediation_plan = build_remediation_plan_response(analysis, evidence)

    policy_validation = validate_plan_policy(
        plan=remediation_plan.plan,
    )

    return RCAAnalysisResponse(
        incident_id=incident.incident_id,
        evidence=evidence,
        root_cause_analysis=analysis,
        explanations=explanations,
        remediation_plan=remediation_plan,
        policy_validation=policy_validation,
        disclaimer=RCA_DISCLAIMER,
    )
