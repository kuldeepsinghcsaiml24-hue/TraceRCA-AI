from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.telemetry.incident import IncidentContext, IncidentEvidence
from backend.app.telemetry.rca_api_schemas import RCAAnalysisResponse
from backend.app.telemetry.rca_models import RCACandidate, RCAResult
from backend.app.telemetry.remediation_models import (
    RemediationPlan,
    RemediationRecommendation,
)
from backend.app.telemetry.remediation_schemas import RemediationPlanResponse
from backend.app.telemetry.remediation_policy_models import (
    PolicyViolation,
    RecommendationPolicyResult,
    RemediationPolicyValidation,
)
from backend.app.telemetry.remediation_approval_integration import (
    create_eligible_approval_requests,
)


def make_recommendation(candidate_id, recommendation_id=None):
    return RemediationRecommendation(
        recommendation_id=recommendation_id or uuid4(),
        candidate_id=candidate_id,
        service_name="payment-service",
        category="HIGH_LATENCY",
        classification_status="SUPPORTED",
        strategy_id="restart_service",
        recommendation_type="REMEDIATION",
        recommended_action="Restart the affected service.",
        rationale="The service exhibits sustained high latency.",
        priority="MEDIUM",
        risk_level="LOW",
        impact_level="LOW",
        source_ranking_score=85.0,
        source_verification_status="VERIFIED",
    )


def make_policy_result(recommendation, decision="ELIGIBLE_FOR_APPROVAL"):
    violations = []

    if decision == "BLOCKED":
        violations = [
            PolicyViolation(
                rule_id="TEST_POLICY_BLOCK",
                message="Blocked for integration testing.",
                severity="ERROR",
            )
        ]

    return RecommendationPolicyResult(
        recommendation_id=recommendation.recommendation_id,
        candidate_id=recommendation.candidate_id,
        decision=decision,
        violations=violations,
        policy_version="test-policy-v1",
    )


def make_rca_response(recommendations=None, policy_results=None):
    incident = IncidentContext(
        service_name="payment-service",
        start_time=datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 11, 24, 10, 10, tzinfo=timezone.utc),
    )

    recommendations = recommendations or []
    policy_results = policy_results or []

    candidate = RCACandidate(
        candidate_id=(
            recommendations[0].candidate_id
            if recommendations
            else uuid4()
        ),
        service_name="payment-service",
        hypothesis="The payment service is experiencing high latency.",
        ranking_score=85.0,
        verification_status="VERIFIED",
    )

    rca_result = RCAResult(
        incident_id=incident.incident_id,
        evidence_status="AVAILABLE",
        candidates=[candidate],
        investigation_status="CANDIDATES_FOUND",
    )

    # This integration test focuses on approval orchestration.
    # Build evidence with the correct incident reference without
    # requiring database telemetry fixtures.
    evidence = IncidentEvidence.model_construct(
        incident=incident,
        telemetry_events=[],
        correlations=[],
        temporal_analysis=None,
        topology=None,
        upstream_dependencies=[],
        downstream_impact=[],
        evidence_status="AVAILABLE",
        unavailable_sources=[],
    )

    plan = RemediationPlan(
        incident_id=incident.incident_id,
        evidence_status="AVAILABLE",
        investigation_status="CANDIDATES_FOUND",
        plan_status=(
            "RECOMMENDATIONS_AVAILABLE"
            if recommendations
            else "NO_RECOMMENDATIONS"
        ),
        recommendations=recommendations,
    )

    remediation_plan = RemediationPlanResponse(
        incident_id=incident.incident_id,
        plan=plan,
    )

    policy_status = "NO_RECOMMENDATIONS"

    if policy_results:
        if all(item.decision == "BLOCKED" for item in policy_results):
            policy_status = "BLOCKED"
        elif any(item.decision == "BLOCKED" for item in policy_results):
            policy_status = "PARTIALLY_BLOCKED"
        else:
            policy_status = "VALIDATED"

    policy_validation = RemediationPolicyValidation(
        incident_id=incident.incident_id,
        validation_status=policy_status,
        recommendation_results=policy_results,
        policy_version="test-policy-v1",
    )

    return RCAAnalysisResponse(
        incident_id=incident.incident_id,
        evidence=evidence,
        root_cause_analysis=rca_result,
        explanations={},
        remediation_plan=remediation_plan,
        policy_validation=policy_validation,
        disclaimer="Test RCA response.",
    )


def make_mock_approval(**kwargs):
    now = datetime.now(timezone.utc)

    return SimpleNamespace(
        approval_id=uuid4(),
        incident_id=kwargs["incident_id"],
        recommendation_id=kwargs["recommendation_id"],
        validation_id=kwargs["validation_id"],
        policy_version=kwargs["policy_version"],
        status="PENDING",
        requested_at=now,
        expires_at=kwargs["expires_at"],
        decided_at=None,
        approver_subject=None,
        decision_reason=None,
        execution_authorized=False,
        execution_status="NOT_EXECUTED",
    )


@pytest.mark.asyncio
async def test_eligible_recommendation_creates_approval_request(monkeypatch):
    import backend.app.telemetry.remediation_approval_integration as integration

    recommendation = make_recommendation(uuid4())
    policy_result = make_policy_result(recommendation)

    response = make_rca_response(
        [recommendation],
        [policy_result],
    )

    captured = []

    async def fake_create(db, **kwargs):
        captured.append(kwargs)
        return make_mock_approval(**kwargs)

    monkeypatch.setattr(
        integration,
        "create_approval_request",
        fake_create,
    )

    results = await create_eligible_approval_requests(
        db=object(),
        rca_response=response,
    )

    assert len(results) == 1
    assert results[0].status == "PENDING"
    assert results[0].incident_id == response.incident_id
    assert results[0].recommendation_id == recommendation.recommendation_id
    assert results[0].validation_id == policy_result.validation_id
    assert results[0].policy_version == policy_result.policy_version
    assert results[0].execution_authorized is False
    assert results[0].execution_status == "NOT_EXECUTED"

    assert len(captured) == 1
    assert captured[0]["incident_id"] == response.incident_id
    assert captured[0]["recommendation_id"] == recommendation.recommendation_id
    assert captured[0]["validation_id"] == policy_result.validation_id

    snapshot = captured[0]["authorization_evidence"]
    assert snapshot["snapshot_version"] == 1
    assert snapshot["incident_id"] == str(response.incident_id)
    assert snapshot["evidence_status"] == "AVAILABLE"
    assert snapshot["validation_status"] == "VALIDATED"
    assert snapshot["recommendation"]["recommendation_id"] == str(
        recommendation.recommendation_id
    )
    assert snapshot["recommendation"]["strategy_id"] == recommendation.strategy_id
    assert snapshot["policy_result"]["validation_id"] == str(
        policy_result.validation_id
    )
    assert snapshot["policy_result"]["decision"] == "ELIGIBLE_FOR_APPROVAL"
    assert snapshot["policy_result"]["execution_authorized"] is False


@pytest.mark.asyncio
async def test_only_eligible_recommendations_create_requests(monkeypatch):
    import backend.app.telemetry.remediation_approval_integration as integration

    eligible = make_recommendation(uuid4())
    blocked = make_recommendation(uuid4())
    investigation = make_recommendation(uuid4())

    eligible_result = make_policy_result(eligible, "ELIGIBLE_FOR_APPROVAL")
    blocked_result = make_policy_result(blocked, "BLOCKED")
    investigation_result = make_policy_result(investigation, "INVESTIGATION_ONLY")

    response = make_rca_response(
        [eligible, blocked, investigation],
        [eligible_result, blocked_result, investigation_result],
    )

    captured = []

    async def fake_create(db, **kwargs):
        captured.append(kwargs)
        return make_mock_approval(**kwargs)

    monkeypatch.setattr(
        integration,
        "create_approval_request",
        fake_create,
    )

    results = await create_eligible_approval_requests(
        db=object(),
        rca_response=response,
    )

    assert len(results) == 1
    assert results[0].recommendation_id == eligible.recommendation_id
    assert len(captured) == 1


@pytest.mark.asyncio
async def test_missing_policy_validation_returns_empty_list(monkeypatch):
    import backend.app.telemetry.remediation_approval_integration as integration

    recommendation = make_recommendation(uuid4())
    response = make_rca_response([recommendation], [])

    response = response.model_copy(update={"policy_validation": None})

    async def should_not_be_called(*args, **kwargs):
        pytest.fail("Persistence must not be called without policy validation")

    monkeypatch.setattr(
        integration,
        "create_approval_request",
        should_not_be_called,
    )

    results = await create_eligible_approval_requests(
        db=object(),
        rca_response=response,
    )

    assert results == []


@pytest.mark.asyncio
async def test_missing_remediation_plan_returns_empty_list(monkeypatch):
    import backend.app.telemetry.remediation_approval_integration as integration

    recommendation = make_recommendation(uuid4())
    policy_result = make_policy_result(recommendation)

    response = make_rca_response(
        [recommendation],
        [policy_result],
    )
    response = response.model_copy(update={"remediation_plan": None})

    async def should_not_be_called(*args, **kwargs):
        pytest.fail("Persistence must not be called without a remediation plan")

    monkeypatch.setattr(
        integration,
        "create_approval_request",
        should_not_be_called,
    )

    results = await create_eligible_approval_requests(
        db=object(),
        rca_response=response,
    )

    assert results == []


@pytest.mark.asyncio
async def test_unknown_recommendation_reference_is_rejected(monkeypatch):
    import backend.app.telemetry.remediation_approval_integration as integration

    recommendation = make_recommendation(uuid4())
    policy_result = make_policy_result(recommendation)

    response = make_rca_response(
        [recommendation],
        [policy_result],
    )

    unknown_result = policy_result.model_copy(
        update={"recommendation_id": uuid4()}
    )
    response = response.model_copy(
        update={
            "policy_validation": response.policy_validation.model_copy(
                update={"recommendation_results": [unknown_result]}
            )
        }
    )

    async def should_not_be_called(*args, **kwargs):
        pytest.fail("Persistence must not be called for an unknown recommendation")

    monkeypatch.setattr(
        integration,
        "create_approval_request",
        should_not_be_called,
    )

    with pytest.raises(ValueError, match="unknown recommendation"):
        await create_eligible_approval_requests(
            db=object(),
            rca_response=response,
        )


@pytest.mark.asyncio
async def test_incident_mismatch_is_rejected():
    recommendation = make_recommendation(uuid4())
    policy_result = make_policy_result(recommendation)

    response = make_rca_response(
        [recommendation],
        [policy_result],
    )

    mismatched_policy = response.policy_validation.model_copy(
        update={"incident_id": uuid4()}
    )
    response = response.model_copy(
        update={"policy_validation": mismatched_policy}
    )

    with pytest.raises(ValueError, match="Policy validation incident mismatch"):
        await create_eligible_approval_requests(
            db=object(),
            rca_response=response,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("expiry", [0, -1, 10081, 20000])
async def test_invalid_expiry_duration_is_rejected(expiry):
    response = make_rca_response()

    with pytest.raises(ValueError, match="Approval expiry"):
        await create_eligible_approval_requests(
            db=object(),
            rca_response=response,
            expires_in_minutes=expiry,
        )


@pytest.mark.asyncio
async def test_unsafe_execution_authorization_is_rejected(monkeypatch):
    import backend.app.telemetry.remediation_approval_integration as integration

    recommendation = make_recommendation(uuid4())
    policy_result = make_policy_result(recommendation)

    unsafe_result = policy_result.model_copy(
        update={"execution_authorized": True}
    )

    response = make_rca_response(
        [recommendation],
        [unsafe_result],
    )

    async def should_not_be_called(*args, **kwargs):
        pytest.fail("Unsafe policy results must not reach persistence")

    monkeypatch.setattr(
        integration,
        "create_approval_request",
        should_not_be_called,
    )

    with pytest.raises(ValueError, match="unsafe execution authorization"):
        await create_eligible_approval_requests(
            db=object(),
            rca_response=response,
        )

