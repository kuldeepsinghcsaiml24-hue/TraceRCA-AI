"""Conservative assessment of remediation recommendations.

This module applies predefined strategy metadata. It does not infer
incident severity, recalculate RCA confidence, authorize actions,
or execute remediation.
"""

from .remediation_catalog import get_strategy_by_id
from .remediation_models import RemediationRecommendation


def assess_recommendation(
    recommendation: RemediationRecommendation,
) -> RemediationRecommendation:
    """Apply strategy-level risk and impact metadata to one recommendation.

    Recommendations without a supported strategy retain unknown assessment
    values. Existing RCA confidence, ranking score, priority, evidence,
    verification status, and execution status are preserved.
    """

    if recommendation.strategy_id is None:
        return recommendation

    strategy = get_strategy_by_id(recommendation.strategy_id)

    if strategy is None:
        raise ValueError(
            "Unknown remediation strategy ID: "
            f"{recommendation.strategy_id}"
        )

    if strategy.category != recommendation.category:
        raise ValueError(
            "Remediation strategy category does not match recommendation "
            f"category: {recommendation.strategy_id}"
        )

    updated_data = recommendation.model_dump(mode="python")

    updated_data.update(
        {
            "risk_level": strategy.risk_level,
            "impact_level": strategy.impact_level,
            "expected_impact": strategy.expected_impact,
        }
    )

    # Revalidate the complete model rather than bypassing Pydantic validators.
    return RemediationRecommendation.model_validate(updated_data)


def assess_recommendations(
    recommendations: list[RemediationRecommendation],
) -> list[RemediationRecommendation]:
    """Assess multiple recommendations independently in input order."""

    return [
        assess_recommendation(recommendation)
        for recommendation in recommendations
    ]
