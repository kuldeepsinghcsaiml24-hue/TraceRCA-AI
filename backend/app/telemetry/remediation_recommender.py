"""Generate advisory remediation recommendations from RCA candidates.

This module never executes actions or authorizes infrastructure changes.
Actionable remediation recommendations require verified RCA candidates,
HIGH evidence confidence, and AVAILABLE investigation evidence.
"""

from .rca_models import RCAResult
from .incident import IncidentEvidence
from .remediation_assessor import assess_recommendations
from .remediation_catalog import get_strategy_by_id
from .remediation_classifier import classify_candidate
from .remediation_models import RemediationRecommendation


def _unique_items(*groups: list[str] | tuple[str, ...]) -> list[str]:
    """Preserve first occurrence while removing duplicate text."""

    result: list[str] = []

    for group in groups:
        for item in group:
            if item and item not in result:
                result.append(item)

    return result


def _investigation_action() -> str:
    """Return a safe generic investigation action."""

    return (
        "Review the RCA hypothesis, inspect supporting and contradictory "
        "evidence, and gather additional telemetry before selecting "
        "a remediation action."
    )


def _investigation_rationale() -> str:
    """Explain why further investigation is required."""

    return (
        "The available RCA information does not satisfy the conditions "
        "for an actionable remediation recommendation. Further verification "
        "and evidence review are required."
    )


def generate_recommendations(
    rca_result: RCAResult,
    evidence: IncidentEvidence | None = None,
) -> list[RemediationRecommendation]:
    """Generate one conservative recommendation for each RCA candidate.

    A catalog strategy classified as REMEDIATION is only emitted as an
    actionable remediation recommendation when:
    - the candidate verification status is VERIFIED;
    - the evidence confidence level is HIGH; and
    - the investigation evidence status is AVAILABLE.

    All other cases remain investigation-only.
    """

    recommendations: list[RemediationRecommendation] = []

    for candidate in rca_result.candidates:
        classification = classify_candidate(candidate, evidence)

        strategy = (
            get_strategy_by_id(classification.strategy_id)
            if classification.strategy_id is not None
            else None
        )

        # Defensive handling if a supposedly supported classification
        # references a strategy that is no longer available.
        if (
            classification.classification_status == "SUPPORTED"
            and strategy is None
        ):
            raise ValueError(
                "Supported candidate classification references a missing "
                f"strategy: {classification.strategy_id}"
            )

        limitations = _unique_items(
            candidate.limitations,
            classification.limitations,
        )

        recommendation_type = "INVESTIGATION"
        recommended_action = _investigation_action()
        rationale = _investigation_rationale()

        if classification.classification_status == "SUPPORTED" and strategy:
            if strategy.recommendation_type == "INVESTIGATION":
                recommended_action = strategy.recommended_action
                rationale = strategy.rationale

            else:
                confidence = candidate.confidence_assessment

                eligible_for_remediation = (
                    candidate.verification_status == "VERIFIED"
                    and confidence is not None
                    and confidence.confidence_level == "HIGH"
                    and rca_result.evidence_status == "AVAILABLE"
                )

                if eligible_for_remediation:
                    recommendation_type = "REMEDIATION"
                    recommended_action = strategy.recommended_action
                    rationale = strategy.rationale

                else:
                    if candidate.verification_status != "VERIFIED":
                        limitations.append(
                            "The RCA candidate has not been verified."
                        )

                    if confidence is None:
                        limitations.append(
                            "No evidence confidence assessment is available."
                        )
                    elif confidence.confidence_level != "HIGH":
                        limitations.append(
                            "HIGH evidence confidence is required for an "
                            "actionable remediation recommendation."
                        )

                    if rca_result.evidence_status != "AVAILABLE":
                        limitations.append(
                            "Investigation evidence is not fully available."
                        )

        recommendation = RemediationRecommendation(
            candidate_id=candidate.candidate_id,
            service_name=candidate.service_name,
            category=classification.category,
            classification_status=classification.classification_status,
            strategy_id=classification.strategy_id,
            recommendation_type=recommendation_type,
            recommended_action=recommended_action,
            rationale=rationale,
            priority="UNASSIGNED",
            risk_level=None,
            impact_level=None,
            expected_impact=None,
            source_ranking_score=candidate.ranking_score,
            source_confidence_assessment=candidate.confidence_assessment,
            source_verification_status=candidate.verification_status,
            supporting_evidence_ids=list(
                candidate.supporting_evidence_ids
            ),
            contradictory_evidence_ids=list(
                candidate.contradictory_evidence_ids
            ),
            limitations=limitations,
            execution_status="NOT_EXECUTED",
        )

        recommendations.append(recommendation)

    return assess_recommendations(recommendations)

