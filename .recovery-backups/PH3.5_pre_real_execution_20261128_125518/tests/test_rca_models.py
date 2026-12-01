from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.telemetry.rca_models import RCAResult, RCACandidate


def make_candidate(**overrides):
    values = {
        "service_name": "payment-service",
        "hypothesis": "Database connection timeout",
        "ranking_score": 75.0,
        "score_breakdown": {
            "trace_errors": 40.0,
            "related_logs": 35.0,
        },
        "supporting_evidence_ids": [12, 13],
        "contradictory_evidence_ids": [14],
        "limitations": ["Topology is incomplete"],
    }
    values.update(overrides)
    return RCACandidate(**values)


def test_candidate_defaults_to_hypothesis():
    candidate = make_candidate()

    assert candidate.verification_status == "HYPOTHESIS"
    assert candidate.ranking_score == 75.0
    assert candidate.supporting_evidence_ids == [12, 13]
    assert candidate.contradictory_evidence_ids == [14]


def test_candidate_rejects_score_above_maximum():
    with pytest.raises(ValidationError):
        make_candidate(ranking_score=101)


def test_candidate_rejects_negative_score_component():
    with pytest.raises(ValidationError, match="non-negative"):
        make_candidate(score_breakdown={"trace_errors": -1})


def test_candidate_rejects_non_finite_score_component():
    with pytest.raises(ValidationError, match="finite"):
        make_candidate(score_breakdown={"trace_errors": float("inf")})


def test_result_accepts_ranked_candidates():
    candidate = make_candidate()

    result = RCAResult(
        incident_id=uuid4(),
        evidence_status="AVAILABLE",
        candidates=[candidate],
        investigation_status="CANDIDATES_FOUND",
    )

    assert len(result.candidates) == 1
    assert result.investigation_status == "CANDIDATES_FOUND"


def test_result_rejects_candidates_found_without_candidates():
    with pytest.raises(ValidationError, match="at least one candidate"):
        RCAResult(
            incident_id=uuid4(),
            evidence_status="AVAILABLE",
            candidates=[],
            investigation_status="CANDIDATES_FOUND",
        )


def test_result_rejects_candidates_when_status_says_none():
    with pytest.raises(ValidationError, match="cannot contain candidates"):
        RCAResult(
            incident_id=uuid4(),
            evidence_status="AVAILABLE",
            candidates=[make_candidate()],
            investigation_status="NO_CANDIDATES",
        )


def test_insufficient_evidence_can_return_no_candidates():
    result = RCAResult(
        incident_id=uuid4(),
        evidence_status="NONE",
        candidates=[],
        investigation_status="INSUFFICIENT_EVIDENCE",
        limitations=["No telemetry was available"],
    )

    assert result.candidates == []
    assert result.evidence_status == "NONE"
