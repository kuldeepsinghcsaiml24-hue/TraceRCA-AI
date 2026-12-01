from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.telemetry.rca_models import (
    EvidenceConfidenceAssessment,
    RCACandidate,
    RCAResult,
)
from backend.app.telemetry.remediation_models import RemediationPlan
from backend.app.telemetry.remediation_schemas import RemediationPlanResponse
from backend.app.telemetry.remediation_plan_builder import (
    build_remediation_plan,
    build_remediation_plan_response,
)


def make_confidence():
    return EvidenceConfidenceAssessment(
        confidence_score=85,
        confidence_level="HIGH",
        evidence_quality={
            "direct_fault_evidence": 80.0,
            "temporal_relevance": 80.0,
            "topology_relevance": 80.0,
            "cross_source_corroboration": 80.0,
            "evidence_coverage": 80.0,
            "evidence_consistency": 80.0,
        },
    )


def make_candidate(
    hypothesis="Payment service is unavailable",
    service_name="payment-service",
    verification_status="VERIFIED",
    confidence=None,
):
    return RCACandidate(
        candidate_id=uuid4(),
        service_name=service_name,
        hypothesis=hypothesis,
        ranking_score=85,
        verification_status=verification_status,
        confidence_assessment=(
            confidence if confidence is not None else make_confidence()
        ),
        supporting_evidence_ids=[101, 102],
        contradictory_evidence_ids=[103],
        limitations=["Candidate limitation"],
    )


def make_result(
    candidates,
    evidence_status="AVAILABLE",
    investigation_status="CANDIDATES_FOUND",
    limitations=None,
):
    return RCAResult(
        incident_id=uuid4(),
        evidence_status=evidence_status,
        candidates=candidates,
        investigation_status=investigation_status,
        limitations=limitations or [],
    )


def test_empty_rca_result_builds_no_recommendations_plan():
    rca_result = make_result(
        candidates=[],
        evidence_status="NONE",
        investigation_status="NO_CANDIDATES",
    )

    plan = build_remediation_plan(rca_result)

    assert isinstance(plan, RemediationPlan)
    assert plan.incident_id == rca_result.incident_id
    assert plan.evidence_status == "NONE"
    assert plan.investigation_status == "NO_CANDIDATES"
    assert plan.plan_status == "NO_RECOMMENDATIONS"
    assert plan.recommendations == []


def test_investigation_only_candidate_builds_investigation_plan():
    candidate = make_candidate(
        hypothesis="High CPU utilization detected",
        service_name="order-service",
    )
    rca_result = make_result([candidate])

    plan = build_remediation_plan(rca_result)

    assert plan.plan_status == "INVESTIGATION_REQUIRED"
    assert len(plan.recommendations) == 1
    assert plan.recommendations[0].recommendation_type == "INVESTIGATION"
    assert plan.recommendations[0].category == "HIGH_CPU"


def test_eligible_remediation_candidate_builds_recommendations_available_plan():
    candidate = make_candidate()
    rca_result = make_result([candidate])

    plan = build_remediation_plan(rca_result)

    assert plan.plan_status == "RECOMMENDATIONS_AVAILABLE"
    assert len(plan.recommendations) == 1
    assert plan.recommendations[0].recommendation_type == "REMEDIATION"


def test_mixed_candidates_are_preserved_in_original_order():
    candidates = [
        make_candidate(
            hypothesis="Payment service is unavailable",
            service_name="payment-service",
        ),
        make_candidate(
            hypothesis="High CPU utilization detected",
            service_name="order-service",
        ),
        make_candidate(
            hypothesis="Unknown system condition",
            service_name="inventory-service",
        ),
    ]
    rca_result = make_result(candidates)

    plan = build_remediation_plan(rca_result)

    assert plan.plan_status == "RECOMMENDATIONS_AVAILABLE"
    assert len(plan.recommendations) == 3

    assert [
        item.service_name for item in plan.recommendations
    ] == [
        "payment-service",
        "order-service",
        "inventory-service",
    ]

    assert [
        item.recommendation_type for item in plan.recommendations
    ] == [
        "REMEDIATION",
        "INVESTIGATION",
        "INVESTIGATION",
    ]


def test_plan_preserves_incident_metadata_and_limitations():
    candidate = make_candidate()
    rca_result = make_result(
        [candidate],
        limitations=[
            "RCA limitation one",
            "RCA limitation two",
            "RCA limitation one",
        ],
    )

    plan = build_remediation_plan(rca_result)

    assert plan.incident_id == rca_result.incident_id
    assert plan.evidence_status == rca_result.evidence_status
    assert plan.investigation_status == rca_result.investigation_status
    assert plan.limitations == [
        "RCA limitation one",
        "RCA limitation two",
    ]


def test_plan_preserves_recommendation_evidence_and_execution_boundary():
    candidate = make_candidate()
    plan = build_remediation_plan(make_result([candidate]))

    recommendation = plan.recommendations[0]

    assert recommendation.candidate_id == candidate.candidate_id
    assert recommendation.supporting_evidence_ids == [101, 102]
    assert recommendation.contradictory_evidence_ids == [103]
    assert recommendation.source_confidence_assessment == (
        candidate.confidence_assessment
    )
    assert recommendation.source_verification_status == "VERIFIED"
    assert recommendation.execution_status == "NOT_EXECUTED"


def test_response_contains_plan_and_advisory_only_disclaimer():
    rca_result = make_result([make_candidate()])

    response = build_remediation_plan_response(rca_result)

    assert isinstance(response, RemediationPlanResponse)
    assert response.incident_id == rca_result.incident_id
    assert response.plan.incident_id == rca_result.incident_id
    assert "advisory recommendations only" in response.disclaimer
    assert "No remediation action has been executed or authorized" in response.disclaimer
    assert "human approval" in response.disclaimer


def test_response_rejects_mismatched_incident_ids():
    plan = build_remediation_plan(
        make_result([make_candidate()])
    )

    with pytest.raises(ValidationError):
        RemediationPlanResponse(
            incident_id=uuid4(),
            plan=plan,
        )

