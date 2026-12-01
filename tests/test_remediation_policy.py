from dataclasses import replace
from uuid import uuid4

import pytest

from backend.app.telemetry.rca_models import EvidenceConfidenceAssessment
from backend.app.telemetry.remediation_catalog import get_strategy_by_id
from backend.app.telemetry.remediation_models import (
    RemediationPlan,
    RemediationRecommendation,
)
from backend.app.telemetry.remediation_policy_config import (
    DEFAULT_REMEDIATION_POLICY,
    RemediationPolicyConfig,
)
from backend.app.telemetry.remediation_policy_evaluator import (
    evaluate_recommendation_policy,
    validate_remediation_plan,
)


def make_confidence(level="HIGH", score=85):
    return EvidenceConfidenceAssessment(
        confidence_score=score,
        confidence_level=level,
        evidence_quality={
            "direct_fault_evidence": 80.0,
            "temporal_relevance": 80.0,
            "topology_relevance": 80.0,
            "cross_source_corroboration": 80.0,
            "evidence_coverage": 80.0,
            "evidence_consistency": 80.0,
        },
    )


_DEFAULT_CONFIDENCE = object()


def make_recommendation(
    strategy_id="SERVICE_AVAILABILITY_RECOVERY",
    service_name="payment-service",
    verification_status="VERIFIED",
    confidence=_DEFAULT_CONFIDENCE,
):
    strategy = get_strategy_by_id(strategy_id)
    assert strategy is not None

    return RemediationRecommendation(
        candidate_id=uuid4(),
        service_name=service_name,
        category=strategy.category,
        classification_status="SUPPORTED",
        strategy_id=strategy.strategy_id,
        recommendation_type=strategy.recommendation_type,
        recommended_action=strategy.recommended_action,
        rationale=strategy.rationale,
        priority="UNASSIGNED",
        risk_level=strategy.risk_level,
        impact_level=strategy.impact_level,
        expected_impact=strategy.expected_impact,
        source_ranking_score=85,
        source_confidence_assessment=(
            make_confidence() if confidence is _DEFAULT_CONFIDENCE else confidence
        ),
        source_verification_status=verification_status,
        supporting_evidence_ids=[101, 102],
        contradictory_evidence_ids=[103],
        execution_status="NOT_EXECUTED",
    )


def make_plan(recommendations, evidence_status="AVAILABLE"):
    if not recommendations:
        plan_status = "NO_RECOMMENDATIONS"
        investigation_status = "NO_CANDIDATES"
    elif all(
        item.recommendation_type == "INVESTIGATION"
        for item in recommendations
    ):
        plan_status = "INVESTIGATION_REQUIRED"
        investigation_status = "CANDIDATES_FOUND"
    else:
        plan_status = "RECOMMENDATIONS_AVAILABLE"
        investigation_status = "CANDIDATES_FOUND"

    return RemediationPlan(
        incident_id=uuid4(),
        evidence_status=evidence_status,
        investigation_status=investigation_status,
        plan_status=plan_status,
        recommendations=recommendations,
    )


def test_valid_verified_high_confidence_recommendation_is_eligible():
    recommendation = make_recommendation()

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
    )

    assert result.decision == "ELIGIBLE_FOR_APPROVAL"
    assert result.violations == []
    assert result.human_approval_required is True
    assert result.execution_authorized is False
    assert result.execution_status == "NOT_EXECUTED"


def test_investigation_strategy_remains_investigation_only():
    recommendation = make_recommendation(
        strategy_id="CPU_PRESSURE_INVESTIGATION",
        service_name="order-service",
    )

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
    )

    assert result.decision == "INVESTIGATION_ONLY"
    assert result.violations == []
    assert any(
        warning.rule_id == "INVESTIGATION_ONLY"
        for warning in result.warnings
    )
    assert result.execution_authorized is False


def test_remediation_strategy_can_be_safely_downgraded_to_investigation():
    recommendation = make_recommendation()
    recommendation.recommendation_type = "INVESTIGATION"
    recommendation.recommended_action = (
        "Review the RCA hypothesis and gather additional telemetry."
    )
    recommendation.rationale = (
        "The candidate is not yet verified and requires further investigation."
    )

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
    )

    assert result.decision == "INVESTIGATION_ONLY"
    assert result.violations == []
    assert any(
        warning.rule_id == "INVESTIGATION_ONLY"
        for warning in result.warnings
    )
    assert result.human_approval_required is True
    assert result.execution_authorized is False
    assert result.execution_status == "NOT_EXECUTED"


def test_investigation_strategy_cannot_be_escalated_to_remediation():
    recommendation = make_recommendation(
        strategy_id="CPU_PRESSURE_INVESTIGATION",
        service_name="order-service",
    )
    recommendation.recommendation_type = "REMEDIATION"

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
    )

    assert result.decision == "BLOCKED"
    assert "RECOMMENDATION_TYPE_MISMATCH" in {
        item.rule_id for item in result.violations
    }
    assert result.execution_authorized is False
    assert result.execution_status == "NOT_EXECUTED"


def test_tampered_action_is_blocked():
    recommendation = make_recommendation()
    recommendation.recommended_action = "Restart the service immediately."

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
    )

    assert result.decision == "BLOCKED"
    assert "ACTION_TAMPERING" in {
        item.rule_id for item in result.violations
    }


def test_tampered_rationale_is_blocked():
    recommendation = make_recommendation()
    recommendation.rationale = "Unverified custom rationale."

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
    )

    assert result.decision == "BLOCKED"
    assert "RATIONALE_MISMATCH" in {
        item.rule_id for item in result.violations
    }


def test_unknown_strategy_is_blocked():
    recommendation = make_recommendation()
    recommendation.strategy_id = "UNKNOWN_STRATEGY"

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
    )

    rule_ids = {item.rule_id for item in result.violations}

    assert result.decision == "BLOCKED"
    assert "STRATEGY_NOT_ALLOWLISTED" in rule_ids
    assert "UNKNOWN_STRATEGY" in rule_ids


def test_strategy_not_in_active_allowlist_is_blocked():
    recommendation = make_recommendation()
    config = replace(
        DEFAULT_REMEDIATION_POLICY,
        allowed_strategy_ids=frozenset(),
    )

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
        config=config,
    )

    assert result.decision == "BLOCKED"
    assert "STRATEGY_NOT_ALLOWLISTED" in {
        item.rule_id for item in result.violations
    }


def test_unverified_rca_candidate_is_blocked():
    recommendation = make_recommendation(
        verification_status="HYPOTHESIS",
    )

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
    )

    assert result.decision == "BLOCKED"
    assert "RCA_NOT_VERIFIED" in {
        item.rule_id for item in result.violations
    }


@pytest.mark.parametrize(
    "confidence",
    [
        make_confidence("MODERATE", 60),
        make_confidence("LOW", 30),
        None,
    ],
)
def test_insufficient_or_missing_confidence_is_blocked(confidence):
    recommendation = make_recommendation(confidence=confidence)

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
    )

    assert result.decision == "BLOCKED"
    rule_ids = {item.rule_id for item in result.violations}
    assert (
        "CONFIDENCE_INSUFFICIENT" in rule_ids
        or "CONFIDENCE_MISSING" in rule_ids
    )


@pytest.mark.parametrize("evidence_status", ["PARTIAL", "NONE"])
def test_unavailable_evidence_blocks_remediation(evidence_status):
    recommendation = make_recommendation()

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status=evidence_status,
    )

    assert result.decision == "BLOCKED"
    assert "EVIDENCE_UNAVAILABLE" in {
        item.rule_id for item in result.violations
    }


def test_restricted_service_is_blocked():
    recommendation = make_recommendation(service_name="payment-service")
    config = replace(
        DEFAULT_REMEDIATION_POLICY,
        blocked_service_names=frozenset({"PAYMENT-SERVICE"}),
    )

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
        config=config,
    )

    assert result.decision == "BLOCKED"
    assert "SERVICE_RESTRICTED" in {
        item.rule_id for item in result.violations
    }


def test_disallowed_risk_level_blocks_remediation():
    recommendation = make_recommendation()
    config = replace(
        DEFAULT_REMEDIATION_POLICY,
        allowed_risk_levels=frozenset({"LOW"}),
    )

    result = evaluate_recommendation_policy(
        recommendation,
        evidence_status="AVAILABLE",
        config=config,
    )

    assert result.decision == "BLOCKED"
    assert "RISK_NOT_ALLOWED" in {
        item.rule_id for item in result.violations
    }


def test_plan_with_valid_recommendation_is_validated():
    plan = make_plan([make_recommendation()])

    result = validate_remediation_plan(plan)

    assert result.validation_status == "VALIDATED"
    assert len(result.recommendation_results) == 1
    assert result.recommendation_results[0].decision == "ELIGIBLE_FOR_APPROVAL"
    assert result.execution_authorized is False
    assert result.execution_status == "NOT_EXECUTED"


def test_plan_with_only_investigation_is_validated_but_not_executable():
    recommendation = make_recommendation(
        strategy_id="CPU_PRESSURE_INVESTIGATION",
    )
    plan = make_plan([recommendation])

    result = validate_remediation_plan(plan)

    assert result.validation_status == "VALIDATED"
    assert result.recommendation_results[0].decision == "INVESTIGATION_ONLY"
    assert result.execution_authorized is False
    assert result.execution_status == "NOT_EXECUTED"
    assert result.limitations


def test_plan_with_mixed_valid_and_blocked_recommendations_is_partial():
    valid = make_recommendation()
    blocked = make_recommendation(service_name="restricted-service")

    config = replace(
        DEFAULT_REMEDIATION_POLICY,
        blocked_service_names=frozenset({"restricted-service"}),
    )
    plan = make_plan([valid, blocked])

    result = validate_remediation_plan(plan, config=config)

    assert result.validation_status == "PARTIALLY_BLOCKED"
    assert [item.decision for item in result.recommendation_results] == [
        "ELIGIBLE_FOR_APPROVAL",
        "BLOCKED",
    ]
    assert result.execution_authorized is False


def test_plan_with_all_recommendations_blocked_is_blocked():
    recommendation = make_recommendation(service_name="restricted-service")
    config = replace(
        DEFAULT_REMEDIATION_POLICY,
        blocked_service_names=frozenset({"restricted-service"}),
    )

    result = validate_remediation_plan(
        make_plan([recommendation]),
        config=config,
    )

    assert result.validation_status == "BLOCKED"
    assert result.recommendation_results[0].decision == "BLOCKED"


def test_empty_plan_returns_no_recommendations():
    result = validate_remediation_plan(make_plan([]))

    assert result.validation_status == "NO_RECOMMENDATIONS"
    assert result.recommendation_results == []
    assert result.execution_authorized is False
    assert result.execution_status == "NOT_EXECUTED"


def test_every_policy_result_preserves_non_execution_guarantees():
    recommendations = [
        make_recommendation(),
        make_recommendation(strategy_id="CPU_PRESSURE_INVESTIGATION"),
    ]

    result = validate_remediation_plan(make_plan(recommendations))

    assert result.human_approval_required is True
    assert result.execution_authorized is False
    assert result.execution_status == "NOT_EXECUTED"

    assert all(
        item.human_approval_required is True
        and item.execution_authorized is False
        and item.execution_status == "NOT_EXECUTED"
        for item in result.recommendation_results
    )
