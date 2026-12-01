from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.telemetry.incident import IncidentContext
from backend.app.telemetry.incident_evidence_service import (
    build_incident_evidence,
)
from backend.app.telemetry.normalized import NormalizedTelemetry
from backend.app.telemetry.topology import TopologyResponse


def make_incident():
    now = datetime.now(timezone.utc)
    return IncidentContext(
        service_name="payment-service",
        start_time=now - timedelta(minutes=5),
        end_time=now,
    )


def make_trace():
    return NormalizedTelemetry(
        event_id=1,
        event_type="trace",
        timestamp=datetime.now(timezone.utc),
        service_name="payment-service",
        trace_id="trace-123",
        span_id="span-123",
        status="ERROR",
    )


@pytest.mark.asyncio
async def test_builds_evidence_with_telemetry_and_topology():
    incident = make_incident()
    trace = make_trace()
    topology = TopologyResponse(services=[], dependencies=[])

    with (
        patch(
            "backend.app.telemetry.incident_evidence_service.retrieve_telemetry_events",
            new=AsyncMock(return_value=[object()]),
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.normalize_event",
            return_value=trace,
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.correlate_events",
            return_value=[],
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.topology_service.get_incident_topology",
            new=AsyncMock(return_value=topology),
        ),
    ):
        evidence = await build_incident_evidence(
            db=object(),
            incident=incident,
        )

    assert evidence.telemetry_events == [trace]
    assert evidence.topology == topology
    assert evidence.unavailable_sources == []
    assert evidence.evidence_status == "AVAILABLE"


@pytest.mark.asyncio
async def test_marks_topology_unavailable_when_retrieval_fails():
    incident = make_incident()
    trace = make_trace()

    with (
        patch(
            "backend.app.telemetry.incident_evidence_service.retrieve_telemetry_events",
            new=AsyncMock(return_value=[object()]),
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.normalize_event",
            return_value=trace,
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.correlate_events",
            return_value=[],
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.topology_service.get_incident_topology",
            new=AsyncMock(side_effect=RuntimeError("Neo4j unavailable")),
        ),
    ):
        evidence = await build_incident_evidence(
            db=object(),
            incident=incident,
        )

    assert evidence.telemetry_events == [trace]
    assert evidence.topology is None
    assert evidence.unavailable_sources == ["topology"]
    assert evidence.evidence_status == "PARTIAL"


@pytest.mark.asyncio
async def test_marks_telemetry_and_topology_unavailable():
    incident = make_incident()

    with (
        patch(
            "backend.app.telemetry.incident_evidence_service.retrieve_telemetry_events",
            new=AsyncMock(side_effect=RuntimeError("Database unavailable")),
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.topology_service.get_incident_topology",
            new=AsyncMock(side_effect=RuntimeError("Neo4j unavailable")),
        ),
    ):
        evidence = await build_incident_evidence(
            db=object(),
            incident=incident,
        )

    assert evidence.telemetry_events == []
    assert evidence.topology is None
    assert set(evidence.unavailable_sources) == {"telemetry", "topology"}
    assert evidence.evidence_status == "PARTIAL"


@pytest.mark.asyncio
async def test_normalization_error_is_not_hidden_as_retrieval_failure():
    incident = make_incident()

    with (
        patch(
            "backend.app.telemetry.incident_evidence_service.retrieve_telemetry_events",
            new=AsyncMock(return_value=[object()]),
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.normalize_event",
            side_effect=ValueError("Invalid telemetry event"),
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.topology_service.get_incident_topology",
            new=AsyncMock(),
        ) as get_topology,
    ):
        with pytest.raises(ValueError, match="Invalid telemetry event"):
            await build_incident_evidence(
                db=object(),
                incident=incident,
            )

    get_topology.assert_not_awaited()

@pytest.mark.asyncio
async def test_preserves_correlations_in_incident_evidence():
    from backend.app.telemetry.correlation import CorrelationResult

    incident = make_incident()
    trace = make_trace()
    log = NormalizedTelemetry(
        event_id=2,
        event_type="log",
        timestamp=trace.timestamp + timedelta(seconds=1),
        service_name="payment-service",
        trace_id="trace-123",
        span_id="span-123",
        message="Payment failed",
    )
    correlation = CorrelationResult(
        source_event_id=trace.event_id,
        target_event_id=log.event_id,
        correlation_type="span_id",
        strength="VERY_STRONG",
        reason="Same trace_id and span_id",
    )
    topology = TopologyResponse(services=[], dependencies=[])

    with (
        patch(
            "backend.app.telemetry.incident_evidence_service.retrieve_telemetry_events",
            new=AsyncMock(return_value=[object(), object()]),
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.normalize_event",
            side_effect=[trace, log],
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.correlate_events",
            return_value=[correlation],
        ) as correlate_mock,
        patch(
            "backend.app.telemetry.incident_evidence_service.topology_service.get_incident_topology",
            new=AsyncMock(return_value=topology),
        ),
    ):
        evidence = await build_incident_evidence(
            db=object(),
            incident=incident,
        )

    correlate_mock.assert_called_once_with([trace, log])
    assert evidence.correlations == [correlation]
    assert evidence.evidence_status == "AVAILABLE"


@pytest.mark.asyncio
async def test_includes_upstream_and_downstream_topology_analysis():
    from backend.app.telemetry.topology import (
        DependencyEdge,
        ServiceNode,
    )

    incident = make_incident()
    now = datetime.now(timezone.utc)

    services = [
        ServiceNode(
            service_name=name,
            first_seen=now,
            last_seen=now,
        )
        for name in [
            "payment-service",
            "database-service",
            "inventory-service",
            "checkout-service",
        ]
    ]

    dependencies = [
        DependencyEdge(
            source_service="payment-service",
            target_service="database-service",
            first_seen=now,
            last_seen=now,
        ),
        DependencyEdge(
            source_service="database-service",
            target_service="inventory-service",
            first_seen=now,
            last_seen=now,
        ),
        DependencyEdge(
            source_service="checkout-service",
            target_service="payment-service",
            first_seen=now,
            last_seen=now,
        ),
    ]

    topology = TopologyResponse(
        services=services,
        dependencies=dependencies,
    )

    with (
        patch(
            "backend.app.telemetry.incident_evidence_service.retrieve_telemetry_events",
            new=AsyncMock(return_value=[]),
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.correlate_events",
            return_value=[],
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.topology_service.get_incident_topology",
            new=AsyncMock(return_value=topology),
        ) as get_topology,
    ):
        evidence = await build_incident_evidence(
            db=object(),
            incident=incident,
        )

    get_topology.assert_awaited_once_with("payment-service")
    assert evidence.topology == topology
    assert evidence.upstream_dependencies == [
        "database-service",
        "inventory-service",
    ]
    assert evidence.downstream_impact == ["checkout-service"]
    assert evidence.unavailable_sources == []
    assert evidence.evidence_status == "NONE"
@pytest.mark.asyncio
async def test_includes_temporal_analysis_relative_to_anomaly():
    from backend.app.telemetry.anomaly import Anomaly

    now = datetime.now(timezone.utc)
    incident = IncidentContext(
        service_name="payment-service",
        start_time=now - timedelta(minutes=2),
        end_time=now + timedelta(minutes=2),
        anomaly=Anomaly(
            service_name="payment-service",
            timestamp=now,
            anomaly_type="LATENCY",
            observed_value=2.5,
            expected_value=0.5,
            severity="HIGH",
            description="Payment latency increased",
        ),
    )

    before_event = NormalizedTelemetry(
        event_id=101,
        event_type="trace",
        timestamp=now - timedelta(seconds=30),
        service_name="payment-service",
        trace_id="trace-before",
        span_id="span-before",
        status="OK",
    )
    after_event = NormalizedTelemetry(
        event_id=102,
        event_type="log",
        timestamp=now + timedelta(seconds=30),
        service_name="payment-service",
        message="Payment timeout",
    )
    topology = TopologyResponse(services=[], dependencies=[])

    with (
        patch(
            "backend.app.telemetry.incident_evidence_service.retrieve_telemetry_events",
            new=AsyncMock(return_value=[object(), object()]),
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.normalize_event",
            side_effect=[after_event, before_event],
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.correlate_events",
            return_value=[],
        ),
        patch(
            "backend.app.telemetry.incident_evidence_service.topology_service.get_incident_topology",
            new=AsyncMock(return_value=topology),
        ),
    ):
        evidence = await build_incident_evidence(
            db=object(),
            incident=incident,
        )

    assert evidence.temporal_analysis is not None
    assert evidence.temporal_analysis.events_before_anomaly == [101]
    assert evidence.temporal_analysis.events_at_anomaly == []
    assert evidence.temporal_analysis.events_after_anomaly == [102]
    assert [
        event.event_id for event in evidence.temporal_analysis.events
    ] == [101, 102]
