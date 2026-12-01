from uuid import uuid4

import pytest

from backend.app.telemetry.remediation_assessor import (
    assess_recommendation,
    assess_recommendations,
)
from backend.app.telemetry.remediation_models import (
    RemediationRecommendation,
)


def build_recommendation(
    *,
    category="SERVICE_UNAVAILABLE",
    classification_status="SUPPORTED",
    strategy_id="SERVICE_AVAILABILITY_RECOVERY",
    recommendation_type="REMEDIATION",
):
    return RemediationRecommendation(
        candidate_id=uuid4(),
        service_name="order-service",
        category=category,
        classification_status=classification_status,
        strategy_id=strategy_id,
        recommendation_type=recommendation_type,
        recommended_action="Review service health and recent deployments.",
        rationale="The RCA candidate indicates a service availability issue.",
        source_ranking_score=82.5,
        source_verification_status="VERIFIED",
        supporting_evidence_ids=[101, 102],
        contradictory_evidence_ids=[103],
        limitations=["Assessment is advisory only."],
        execution_status="NOT_EXECUTED",
    )


def test_assessor_applies_strategy_risk_and_impact():
    recommendation = build_recommendation()

    assessed = assess_recommendation(recommendation)

    assert assessed.risk_level == "MODERATE"
    assert assessed.impact_level == "HIGH"
    assert assessed.expected_impact
    assert assessed.expected_impact.strip()


def test_assessor_preserves_original_rca_information():
    recommendation = build_recommendation()

    assessed = assess_recommendation(recommendation)

    assert assessed.candidate_id == recommendation.candidate_id
    assert assessed.source_ranking_score == recommendation.source_ranking_score
    assert assessed.source_confidence_assessment == recommendation.source_confidence_assessment
    assert assessed.source_verification_status == recommendation.source_verification_status
    assert assessed.supporting_evidence_ids == recommendation.supporting_evidence_ids
    assert assessed.contradictory_evidence_ids == recommendation.contradictory_evidence_ids
    assert assessed.priority == "UNASSIGNED"
    assert assessed.execution_status == "NOT_EXECUTED"


def test_assessor_keeps_risk_and_impact_unknown_without_strategy():
    recommendation = build_recommendation(
        category="UNKNOWN",
        classification_status="UNSUPPORTED",
        strategy_id=None,
        recommendation_type="INVESTIGATION",
    )

    assessed = assess_recommendation(recommendation)

    assert assessed.risk_level is None
    assert assessed.impact_level is None
    assert assessed.expected_impact is None
    assert assessed.recommendation_type == "INVESTIGATION"


def test_assessor_rejects_unknown_strategy_id():
    recommendation = build_recommendation(
        strategy_id="NON_EXISTENT_STRATEGY",
    )

    with pytest.raises(ValueError, match="Unknown remediation strategy ID"):
        assess_recommendation(recommendation)


def test_assessor_rejects_strategy_category_mismatch():
    recommendation = build_recommendation(
        category="HIGH_CPU",
        strategy_id="SERVICE_AVAILABILITY_RECOVERY",
        recommendation_type="INVESTIGATION",
    )

    with pytest.raises(ValueError, match="category does not match"):
        assess_recommendation(recommendation)


def test_assessor_handles_multiple_recommendations():
    first = build_recommendation()

    second = build_recommendation(
        category="HIGH_CPU",
        strategy_id="CPU_PRESSURE_INVESTIGATION",
        recommendation_type="INVESTIGATION",
    )

    assessed = assess_recommendations([first, second])

    assert len(assessed) == 2
    assert assessed[0].risk_level == "MODERATE"
    assert assessed[0].impact_level == "HIGH"
    assert assessed[1].risk_level == "LOW"
    assert assessed[1].impact_level == "MODERATE"
    assert all(item.execution_status == "NOT_EXECUTED" for item in assessed)
