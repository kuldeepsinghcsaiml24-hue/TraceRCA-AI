from uuid import uuid4
from types import SimpleNamespace

import pytest

from backend.app.telemetry.rca_models import (
    EvidenceConfidenceAssessment,
    RCACandidate,
    RCAResult,
)
from backend.app.telemetry.remediation_recommender import (
    generate_recommendations,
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
        confidence_assessment=confidence or make_confidence(),
        supporting_evidence_ids=[101, 102],
        contradictory_evidence_ids=[103],
        limitations=["Source RCA limitation"],
    )


def make_result(candidate, evidence_status="AVAILABLE"):
    return RCAResult(
        incident_id=uuid4(),
        evidence_status=evidence_status,
        candidates=[candidate],
        investigation_status="CANDIDATES_FOUND",
    )


@pytest.mark.parametrize(
    "verification_status, confidence, evidence_status",
    [
        ("HYPOTHESIS", make_confidence(), "AVAILABLE"),
        ("VERIFIED", make_confidence("MODERATE", 60), "AVAILABLE"),
        ("VERIFIED", make_confidence("LOW", 30), "AVAILABLE"),
        ("VERIFIED", make_confidence(), "PARTIAL"),
        ("VERIFIED", make_confidence(), "NONE"),
        ("REJECTED", make_confidence(), "AVAILABLE"),
    ],
)
def test_ineligible_candidates_remain_investigation_only(
    verification_status,
    confidence,
    evidence_status,
):
    candidate = make_candidate(
        verification_status=verification_status,
        confidence=confidence,
    )

    recommendations = generate_recommendations(
        make_result(candidate, evidence_status)
    )

    assert len(recommendations) == 1
    assert recommendations[0].recommendation_type == "INVESTIGATION"
    assert recommendations[0].execution_status == "NOT_EXECUTED"


def test_verified_high_confidence_candidate_can_receive_remediation():
    candidate = make_candidate()

    recommendations = generate_recommendations(make_result(candidate))

    assert len(recommendations) == 1

    recommendation = recommendations[0]

    assert recommendation.recommendation_type == "REMEDIATION"
    assert recommendation.category == "SERVICE_UNAVAILABLE"
    assert recommendation.strategy_id == "SERVICE_AVAILABILITY_RECOVERY"
    assert recommendation.execution_status == "NOT_EXECUTED"


def test_investigation_catalog_strategy_never_becomes_remediation():
    candidate = make_candidate(
        hypothesis="High CPU utilization detected",
        service_name="order-service",
    )

    recommendations = generate_recommendations(make_result(candidate))

    assert len(recommendations) == 1
    assert recommendations[0].recommendation_type == "INVESTIGATION"
    assert recommendations[0].category == "HIGH_CPU"


def test_unsupported_candidate_remains_investigation_only():
    candidate = make_candidate(
        hypothesis="An unknown system condition occurred",
    )

    recommendations = generate_recommendations(make_result(candidate))

    assert len(recommendations) == 1

    recommendation = recommendations[0]

    assert recommendation.recommendation_type == "INVESTIGATION"
    assert recommendation.category == "UNKNOWN"
    assert recommendation.classification_status == "UNSUPPORTED"
    assert recommendation.strategy_id is None


def test_source_evidence_and_candidate_details_are_preserved():
    candidate = make_candidate()

    recommendations = generate_recommendations(make_result(candidate))

    recommendation = recommendations[0]

    assert recommendation.candidate_id == candidate.candidate_id
    assert recommendation.service_name == candidate.service_name
    assert recommendation.source_ranking_score == candidate.ranking_score
    assert (
        recommendation.source_verification_status
        == candidate.verification_status
    )
    assert (
        recommendation.source_confidence_assessment
        == candidate.confidence_assessment
    )
    assert recommendation.supporting_evidence_ids == [101, 102]
    assert recommendation.contradictory_evidence_ids == [103]
    assert "Source RCA limitation" in recommendation.limitations


def test_priority_remains_unassigned_and_strategy_risk_impact_are_assessed():
    candidate = make_candidate()

    recommendation = generate_recommendations(
        make_result(candidate)
    )[0]

    assert recommendation.priority == "UNASSIGNED"
    assert recommendation.risk_level == "MODERATE"
    assert recommendation.impact_level == "HIGH"
    assert recommendation.expected_impact is not None
    assert recommendation.expected_impact.strip()
    assert recommendation.execution_status == "NOT_EXECUTED"


def test_multiple_candidates_are_processed_independently():
    candidates = [
        make_candidate(
            "Payment service is unavailable",
            "payment-service",
        ),
        make_candidate(
            "High CPU utilization detected",
            "order-service",
        ),
        make_candidate(
            "An unknown system condition occurred",
            "inventory-service",
        ),
    ]

    rca_result = RCAResult(
        incident_id=uuid4(),
        evidence_status="AVAILABLE",
        candidates=candidates,
        investigation_status="CANDIDATES_FOUND",
    )

    recommendations = generate_recommendations(rca_result)

    assert len(recommendations) == 3

    assert recommendations[0].recommendation_type == "REMEDIATION"
    assert recommendations[1].recommendation_type == "INVESTIGATION"
    assert recommendations[2].recommendation_type == "INVESTIGATION"

    assert [
        item.candidate_id for item in recommendations
    ] == [
        item.candidate_id for item in candidates
    ]

    assert all(
        item.execution_status == "NOT_EXECUTED"
        for item in recommendations
    )


def test_empty_rca_result_returns_no_recommendations():
    rca_result = RCAResult(
        incident_id=uuid4(),
        evidence_status="NONE",
        candidates=[],
        investigation_status="NO_CANDIDATES",
    )

    recommendations = generate_recommendations(rca_result)

    assert recommendations == []

def test_linked_payment_failure_evidence_classifies_service_unavailable():
    candidate = make_candidate(
        hypothesis="A payment dependency issue requires investigation.",
        service_name="payment-service",
    )
    evidence = SimpleNamespace(
        telemetry_events=[
            SimpleNamespace(
                event_id=101,
                service_name="payment-service",
                message="DEMO FAILURE: Payment processor unavailable",
            )
        ]
    )

    recommendation = generate_recommendations(
        make_result(candidate),
        evidence,
    )[0]

    assert recommendation.category == "SERVICE_UNAVAILABLE"
    assert recommendation.classification_status == "SUPPORTED"
    assert recommendation.strategy_id == "SERVICE_AVAILABILITY_RECOVERY"
    assert recommendation.recommendation_type == "REMEDIATION"
    assert recommendation.execution_status == "NOT_EXECUTED"


def test_evidence_from_another_service_cannot_classify_candidate():
    candidate = make_candidate(
        hypothesis="A payment dependency issue requires investigation.",
        service_name="payment-service",
    )
    evidence = SimpleNamespace(
        telemetry_events=[
            SimpleNamespace(
                event_id=101,
                service_name="order-service",
                message="DEMO FAILURE: Payment processor unavailable",
            )
        ]
    )

    recommendation = generate_recommendations(
        make_result(candidate),
        evidence,
    )[0]

    assert recommendation.category == "UNKNOWN"
    assert recommendation.classification_status == "UNSUPPORTED"
    assert recommendation.strategy_id is None
    assert recommendation.recommendation_type == "INVESTIGATION"
    assert recommendation.execution_status == "NOT_EXECUTED"

