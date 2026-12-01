from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from backend.app.telemetry import rca_execution_service as service
from backend.app.telemetry.incident import IncidentContext, IncidentEvidence
from backend.app.telemetry.rca_models import RCAResult


@pytest.mark.asyncio
async def test_execute_rca_analysis_uses_existing_pipeline(monkeypatch):
    now = datetime.now(timezone.utc)
    incident = IncidentContext(
        incident_id=uuid4(),
        service_name="order-service",
        start_time=now - timedelta(minutes=5),
        end_time=now,
    )

    evidence = IncidentEvidence(incident=incident)
    analysis = RCAResult(
        incident_id=incident.incident_id,
        evidence_status="NONE",
        investigation_status="INSUFFICIENT_EVIDENCE",
        candidates=[],
        limitations=["No telemetry evidence was available."],
    )
    explanations = {
        "incident_id": str(incident.incident_id),
        "evidence_status": "NONE",
        "investigation_status": "INSUFFICIENT_EVIDENCE",
        "candidate_explanations": [],
        "limitations": ["No telemetry evidence was available."],
    }

    build_mock = AsyncMock(return_value=evidence)
    rank_mock = lambda received_evidence: analysis
    explain_mock = lambda received_evidence, received_analysis: explanations

    monkeypatch.setattr(service, "build_incident_evidence", build_mock)
    monkeypatch.setattr(service, "rank_root_causes", rank_mock)
    monkeypatch.setattr(service, "explain_root_causes", explain_mock)

    response = await service.execute_rca_analysis(
        db=None,
        incident=incident,
    )

    build_mock.assert_awaited_once_with(db=None, incident=incident)
    assert response.incident_id == incident.incident_id
    assert response.evidence == evidence
    assert response.root_cause_analysis == analysis
    assert response.explanations == explanations
    assert response.disclaimer == service.RCA_DISCLAIMER

    # Verify the integrated advisory remediation plan.
    assert response.remediation_plan is not None
    assert response.remediation_plan.incident_id == incident.incident_id
    assert response.remediation_plan.plan.plan_status == "NO_RECOMMENDATIONS"
    assert (
        "No telemetry evidence was available."
        in response.remediation_plan.plan.limitations
    )
    assert "advisory recommendations only" in (
        response.remediation_plan.disclaimer.lower()
    )
    assert "No remediation action has been executed or authorized." in (
        response.remediation_plan.disclaimer
    )
