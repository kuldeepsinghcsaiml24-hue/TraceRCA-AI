import logging

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from .incident import IncidentContext
from .incident_evidence_service import build_incident_evidence
from .rca_api_schemas import RCAAnalysisResponse, OllamaAdvisory
from .rca_engine import rank_root_causes
from .rca_verification import verify_availability_candidate
from .rca_explainer import explain_root_causes
from .remediation_plan_builder import build_remediation_plan_response
from .remediation_policy_service import validate_plan_policy
from .ollama_healing_reasoner import (
    propose_healing,
    OllamaReasoningError,
)


logger = logging.getLogger(__name__)

RCA_DISCLAIMER = (
    "Rankings are heuristic hypotheses, not calibrated "
    "probabilities or proof of causation."
)


async def execute_rca_analysis(
    db: AsyncSession,
    incident: IncidentContext,
) -> RCAAnalysisResponse:

    evidence = await build_incident_evidence(
        db=db,
        incident=incident,
    )
    analysis = rank_root_causes(evidence)

# Deterministic RCA verification before remediation planning.
    analysis.candidates = [
    verify_availability_candidate(evidence, candidate)
    for candidate in analysis.candidates
]

    explanations = explain_root_causes(evidence, analysis)

    remediation_plan = build_remediation_plan_response(
        analysis, evidence
    )

    policy_validation = validate_plan_policy(
        plan=remediation_plan.plan,
    )

    result = RCAAnalysisResponse(
        incident_id=incident.incident_id,
        evidence=evidence,
        root_cause_analysis=analysis,
        explanations=explanations,
        remediation_plan=remediation_plan,
        policy_validation=policy_validation,
        disclaimer=RCA_DISCLAIMER,
    )

    config = get_settings()

    if not config.ollama_enabled:
        result.ollama_advisory = OllamaAdvisory(
            status="DISABLED"
        )
        return result

    try:
        proposal = await propose_healing(result, config)

        if proposal is None:
            result.ollama_advisory = OllamaAdvisory(
                status="NO_PROPOSAL"
            )
            return result

        recommendation_id = (
            proposal.recommendation.recommendation_id
        )

        policy_result = next(
            (
                item
                for item in
                policy_validation.recommendation_results
                if item.recommendation_id == recommendation_id
            ),
            None,
        )

        if policy_result is None:
            result.ollama_advisory = OllamaAdvisory(
                status="UNAVAILABLE_OR_INVALID"
            )
            return result

        result.ollama_advisory = OllamaAdvisory(
            status="PROPOSED",
            recommendation_id=recommendation_id,
            evidence_references=proposal.evidence_references,
            reason=proposal.reason,
            policy_decision=policy_result.decision,
            execution_authorized=False,
        )

    except OllamaReasoningError:
        logger.warning(
            "Ollama advisory reasoning failed for incident %s",
            incident.incident_id,
        )

        result.ollama_advisory = OllamaAdvisory(
            status="UNAVAILABLE_OR_INVALID"
        )

    return result