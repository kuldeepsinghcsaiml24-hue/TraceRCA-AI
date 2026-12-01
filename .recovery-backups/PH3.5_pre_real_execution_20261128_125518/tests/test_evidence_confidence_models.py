import pytest
from pydantic import ValidationError

from backend.app.telemetry.rca_models import (
    CONFIDENCE_DIMENSIONS,
    EvidenceConfidenceAssessment,
)


def make_quality(**overrides):
    values = {dimension: 60.0 for dimension in CONFIDENCE_DIMENSIONS}
    values.update(overrides)
    return values


def make_assessment(**overrides):
    values = {
        "confidence_score": 55.0,
        "confidence_level": "MODERATE",
        "evidence_quality": make_quality(),
        "confidence_limitations": [],
    }
    values.update(overrides)
    return EvidenceConfidenceAssessment(**values)


def test_valid_assessment_accepts_all_six_dimensions():
    assessment = make_assessment()

    assert len(assessment.evidence_quality) == 6
    assert assessment.confidence_score == 55.0
    assert assessment.confidence_level == "MODERATE"


def test_unavailable_dimension_is_distinct_from_zero():
    quality = make_quality(direct_fault_evidence=None)
    quality["temporal_relevance"] = 0.0

    assessment = make_assessment(evidence_quality=quality)

    assert assessment.evidence_quality["direct_fault_evidence"] is None
    assert assessment.evidence_quality["temporal_relevance"] == 0.0


def test_missing_dimension_is_rejected():
    quality = make_quality()
    quality.pop("direct_fault_evidence")

    with pytest.raises(ValidationError, match="exactly the six"):
        make_assessment(evidence_quality=quality)


def test_unexpected_dimension_is_rejected():
    quality = make_quality()
    quality["unknown_dimension"] = 50.0

    with pytest.raises(ValidationError, match="exactly the six"):
        make_assessment(evidence_quality=quality)


@pytest.mark.parametrize("score", [-1, 101, float("inf"), float("-inf"), float("nan")])
def test_invalid_confidence_score_is_rejected(score):
    with pytest.raises(ValidationError):
        make_assessment(confidence_score=score)


@pytest.mark.parametrize("score", [-1, 101, float("inf"), float("nan")])
def test_invalid_dimension_score_is_rejected(score):
    quality = make_quality(direct_fault_evidence=score)

    with pytest.raises(ValidationError):
        make_assessment(evidence_quality=quality)


def test_score_of_75_can_be_moderate_when_safeguards_fail():
    assessment = make_assessment(
        confidence_score=75.0,
        confidence_level="MODERATE",
    )

    assert assessment.confidence_score == 75.0
    assert assessment.confidence_level == "MODERATE"


def test_score_of_75_can_be_high_at_model_validation_layer():
    assessment = make_assessment(
        confidence_score=75.0,
        confidence_level="HIGH",
    )

    assert assessment.confidence_level == "HIGH"


@pytest.mark.parametrize(
    ("score", "level"),
    [
        (20.0, "MODERATE"),
        (50.0, "LOW"),
        (75.0, "LOW"),
    ],
)
def test_inconsistent_confidence_level_is_rejected(score, level):
    with pytest.raises(ValidationError, match="inconsistent"):
        make_assessment(confidence_score=score, confidence_level=level)


def test_empty_limitation_message_is_rejected():
    with pytest.raises(ValidationError, match="cannot contain empty strings"):
        make_assessment(confidence_limitations=["   "])


def test_limitation_messages_are_preserved():
    assessment = make_assessment(
        confidence_limitations=["Direct telemetry is unavailable."]
    )

    assert assessment.confidence_limitations == [
        "Direct telemetry is unavailable."
    ]
