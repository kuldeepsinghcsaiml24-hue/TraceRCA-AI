from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from backend.app.api.routes import rca as rca_route
from backend.app.db.database import get_db
from backend.app.main import app
from backend.app.telemetry.incident import IncidentContext, IncidentEvidence
from backend.app.telemetry.rca_api_schemas import RCAAnalysisResponse
from backend.app.telemetry.rca_explainer import explain_root_causes
from backend.app.telemetry.remediation_plan_builder import build_remediation_plan_response
from backend.app.telemetry.rca_models import (
    CONFIDENCE_DIMENSIONS,
    EvidenceConfidenceAssessment,
    RCACandidate,
    RCAResult,
)


client = TestClient(app)


async def override_get_db():
    yield None


def valid_payload():
    return {
        "incident_id": "11111111-1111-4111-8111-111111111111",
        "service_name": "order-service",
        "start_time": "2026-10-26T09:38:17+00:00",
        "end_time": "2026-10-26T09:38:24+00:00",
    }


def test_rca_endpoint_returns_structured_analysis(monkeypatch):
    incident = IncidentContext.model_validate(valid_payload())
    evidence = IncidentEvidence(incident=incident)
    analysis = RCAResult(
        incident_id=incident.incident_id,
        evidence_status="NONE",
        investigation_status="INSUFFICIENT_EVIDENCE",
        limitations=["No telemetry evidence was available."],
    )
    remediation_plan = build_remediation_plan_response(analysis)

    monkeypatch.setitem(app.dependency_overrides, get_db, override_get_db)
    monkeypatch.setattr(
        rca_route,
        "execute_rca_analysis",
        AsyncMock(
            return_value=RCAAnalysisResponse(
                incident_id=incident.incident_id,
                evidence=evidence,
                root_cause_analysis=analysis,
                explanations=explain_root_causes(evidence, analysis),
                remediation_plan=remediation_plan,
                disclaimer=(
                    "Rankings are heuristic hypotheses, not calibrated "
                    "probabilities or proof of causation."
                ),
            )
        ),
    )

    try:
        response = client.post("/rca/analyze", json=valid_payload())
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    body = response.json()
    assert body["incident_id"] == str(incident.incident_id)
    assert body["root_cause_analysis"]["investigation_status"] == (
        "INSUFFICIENT_EVIDENCE"
    )
    assert body["root_cause_analysis"]["candidates"] == []
    assert "not calibrated probabilities" in body["disclaimer"]
    # Verify remediation-plan API serialization.
    serialized_plan = body["remediation_plan"]
    assert serialized_plan["incident_id"] == str(incident.incident_id)
    assert serialized_plan["plan"]["plan_status"] == "NO_RECOMMENDATIONS"
    assert serialized_plan["plan"]["recommendations"] == []
    assert "advisory recommendations only" in (
        serialized_plan["disclaimer"].lower()
    )
    assert "No remediation action has been executed or authorized." in (
        serialized_plan["disclaimer"]
    )


def test_rca_endpoint_rejects_invalid_incident_window():
    payload = valid_payload()
    payload["end_time"] = "2026-10-26T09:38:17+00:00"

    response = client.post("/rca/analyze", json=payload)

    assert response.status_code == 422


def test_rca_endpoint_hides_unexpected_internal_errors(monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_db, override_get_db)
    monkeypatch.setattr(
        rca_route,
        "execute_rca_analysis",
        AsyncMock(side_effect=RuntimeError("internal test failure")),
    )

    try:
        response = client.post("/rca/analyze", json=valid_payload())
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 500
    assert response.json()["detail"] == "Root cause analysis failed."
    assert "internal test failure" not in response.text



def test_rca_endpoint_serializes_candidate_confidence_assessment(monkeypatch):
    incident = IncidentContext.model_validate(valid_payload())
    evidence = IncidentEvidence(incident=incident)

    assessment = EvidenceConfidenceAssessment(
        evidence_quality={name: None for name in CONFIDENCE_DIMENSIONS},
        confidence_score=0.0,
        confidence_level="LOW",
        confidence_limitations=["No assessable evidence dimensions."],
    )
    candidate = RCACandidate(
        service_name="order-service",
        hypothesis="The order service may be responsible.",
        ranking_score=42.0,
        confidence_assessment=assessment,
    )
    analysis = RCAResult(
        incident_id=incident.incident_id,
        evidence_status="PARTIAL",
        candidates=[candidate],
        investigation_status="CANDIDATES_FOUND",
        limitations=["Confidence is based on currently available evidence."],
    )

    monkeypatch.setitem(app.dependency_overrides, get_db, override_get_db)
    monkeypatch.setattr(
        rca_route,
        "execute_rca_analysis",
        AsyncMock(
            return_value=RCAAnalysisResponse(
                incident_id=incident.incident_id,
                evidence=evidence,
                root_cause_analysis=analysis,
                explanations=explain_root_causes(evidence, analysis),
                disclaimer=(
                    "Rankings are heuristic hypotheses, not calibrated "
                    "probabilities or proof of causation."
                ),
            )
        ),
    )

    try:
        response = client.post("/rca/analyze", json=valid_payload())
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    body = response.json()
    candidates = body["root_cause_analysis"]["candidates"]
    assert len(candidates) == 1

    serialized_candidate = candidates[0]
    serialized_assessment = serialized_candidate["confidence_assessment"]

    assert serialized_candidate["service_name"] == "order-service"
    assert serialized_assessment["confidence_score"] == 0.0
    assert serialized_assessment["confidence_level"] == "LOW"
    assert set(serialized_assessment["evidence_quality"]) == set(
        CONFIDENCE_DIMENSIONS
    )
    assert serialized_assessment["confidence_limitations"] == [
        "No assessable evidence dimensions."
    ]

    explanations = body["explanations"]
    assert explanations["incident_id"] == str(incident.incident_id)
    assert len(explanations["candidate_explanations"]) == 1

    explanation = explanations["candidate_explanations"][0]
    assert explanation["service_name"] == "order-service"
    assert explanation["hypothesis"] == (
        "The order service may be responsible."
    )
    assert explanation["ranking_score"] == 42.0
    assert "interpretation" in explanation
    assert "limitations" in explanation

    graph_context = explanation["graph_context"]
    assert graph_context["topology_available"] is False
    assert graph_context["candidate_relationship"] == "INCIDENT_SERVICE"

    graph_evidence = graph_context["candidate_graph_evidence"]
    assert graph_evidence["status"] == "TOPOLOGY_UNAVAILABLE"
    assert graph_evidence["path_services"] == []
    assert graph_evidence["path_edges"] == []

    graph_interpretation = graph_context["interpretation"]
    assert "Topology was unavailable" in graph_interpretation
    assert "could not be checked" in graph_interpretation

def test_async_rca_job_submission_returns_202(monkeypatch):
    enqueue = AsyncMock(return_value="1-0")
    monkeypatch.setattr(rca_route, "enqueue_job", enqueue)

    response = client.post("/rca/jobs", json=valid_payload())

    assert response.status_code == 202
    body = response.json()
    assert body["incident_id"] == valid_payload()["incident_id"]
    assert body["status"] == "QUEUED"
    assert body["status_url"] == f"/rca/jobs/{body['job_id']}"
    assert body["result_url"] == body["status_url"]
    enqueue.assert_awaited_once()


def test_async_rca_job_submission_returns_503_when_queue_fails(monkeypatch):
    monkeypatch.setattr(
        rca_route,
        "enqueue_job",
        AsyncMock(side_effect=RuntimeError("Redis unavailable")),
    )

    response = client.post("/rca/jobs", json=valid_payload())

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "RCA job queue is temporarily unavailable."
    )
    assert "Redis unavailable" not in response.text


def test_async_rca_job_submission_returns_409_for_duplicate_job_id(
    monkeypatch,
):
    monkeypatch.setattr(
        rca_route,
        "enqueue_job",
        AsyncMock(side_effect=ValueError("duplicate")),
    )

    response = client.post("/rca/jobs", json=valid_payload())

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "RCA job could not be queued because its ID already exists."
    )


def test_async_rca_job_status_returns_stored_state(monkeypatch):
    job_id = "22222222-2222-4222-8222-222222222222"
    incident_id = valid_payload()["incident_id"]
    state = {
        "job_id": job_id,
        "incident_id": incident_id,
        "status": "QUEUED",
        "created_at": "2026-10-30T00:00:00+00:00",
        "updated_at": "2026-10-30T00:00:00+00:00",
        "result": None,
        "error": None,
    }
    lookup = AsyncMock(return_value=state)
    monkeypatch.setattr(rca_route, "get_job_state", lookup)

    response = client.get(f"/rca/jobs/{job_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["job_id"] == job_id
    assert body["incident_id"] == incident_id
    assert body["status"] == "QUEUED"
    assert body["result"] is None
    lookup.assert_awaited_once()


def test_async_rca_job_status_returns_404_when_job_is_missing(monkeypatch):
    job_id = "33333333-3333-4333-8333-333333333333"
    monkeypatch.setattr(
        rca_route,
        "get_job_state",
        AsyncMock(return_value=None),
    )

    response = client.get(f"/rca/jobs/{job_id}")

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "RCA job not found or its status has expired."
    )


def test_async_rca_job_status_returns_503_when_lookup_fails(monkeypatch):
    job_id = "44444444-4444-4444-8444-444444444444"
    monkeypatch.setattr(
        rca_route,
        "get_job_state",
        AsyncMock(side_effect=RuntimeError("Redis unavailable")),
    )

    response = client.get(f"/rca/jobs/{job_id}")

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "RCA job status is temporarily unavailable."
    )
    assert "Redis unavailable" not in response.text


