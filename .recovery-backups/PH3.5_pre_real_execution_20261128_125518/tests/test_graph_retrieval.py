from datetime import datetime, timezone

import pytest

from backend.app.telemetry.graph_retrieval import (
    retrieve_candidate_graph_evidence,
)
from backend.app.telemetry.topology import (
    DependencyEdge,
    ServiceNode,
    TopologyResponse,
)


def make_topology() -> TopologyResponse:
    first_seen = datetime(2026, 10, 29, 10, 0, tzinfo=timezone.utc)
    last_seen = datetime(2026, 10, 29, 10, 5, tzinfo=timezone.utc)

    return TopologyResponse(
        services=[
            ServiceNode(
                service_name=name,
                first_seen=first_seen,
                last_seen=last_seen,
            )
            for name in ("order", "payment", "database", "reporting")
        ],
        dependencies=[
            DependencyEdge(
                source_service="order",
                target_service="payment",
                first_seen=first_seen,
                last_seen=last_seen,
            ),
            DependencyEdge(
                source_service="payment",
                target_service="database",
                first_seen=first_seen,
                last_seen=last_seen,
            ),
            DependencyEdge(
                source_service="reporting",
                target_service="order",
                first_seen=first_seen,
                last_seen=last_seen,
            ),
        ],
    )


def test_retrieves_direct_dependency_path():
    result = retrieve_candidate_graph_evidence(
        make_topology(), "order", "payment"
    )

    assert result["status"] == "FOUND"
    assert result["path_services"] == ["payment", "order"]
    assert result["relationship"] == "DIRECT_DEPENDENCY"
    assert result["path_edges"][0]["source_service"] == "order"
    assert result["path_edges"][0]["target_service"] == "payment"
    assert result["path_edges"][0]["traversal"] == (
        "AGAINST_DEPENDENCY_DIRECTION"
    )


def test_retrieves_bounded_multi_hop_path():
    result = retrieve_candidate_graph_evidence(
        make_topology(), "order", "database", max_depth=2
    )

    assert result["status"] == "FOUND"
    assert result["path_services"] == ["database", "payment", "order"]
    assert result["relationship"] == "INDIRECT_DEPENDENCY"
    assert len(result["path_edges"]) == 2


def test_does_not_exceed_max_depth():
    result = retrieve_candidate_graph_evidence(
        make_topology(), "reporting", "database", max_depth=1
    )

    assert result["status"] == "NO_PATH_FOUND"
    assert result["path_edges"] == []


def test_reports_unavailable_topology():
    result = retrieve_candidate_graph_evidence(
        None, "order", "payment"
    )

    assert result["status"] == "TOPOLOGY_UNAVAILABLE"
    assert result["relationship"] == "UNKNOWN"


def test_reports_service_missing_from_topology():
    result = retrieve_candidate_graph_evidence(
        make_topology(), "order", "unknown-service"
    )

    assert result["status"] == "SERVICE_NOT_IN_TOPOLOGY"
    assert result["path_services"] == []


def test_incident_service_candidate_needs_no_edges():
    result = retrieve_candidate_graph_evidence(
        make_topology(), "order", "order"
    )

    assert result["status"] == "FOUND"
    assert result["path_services"] == ["order"]
    assert result["path_edges"] == []
    assert result["relationship"] == "INCIDENT_SERVICE"


def test_rejects_invalid_max_depth():
    with pytest.raises(ValueError, match="max_depth"):
        retrieve_candidate_graph_evidence(
            make_topology(), "order", "payment", max_depth=0
        )


def test_reports_no_path_between_disconnected_services():
    topology = TopologyResponse(
        services=make_topology().services,
        dependencies=[],
    )

    result = retrieve_candidate_graph_evidence(
        topology, "order", "database"
    )

    assert result["status"] == "NO_PATH_FOUND"
    assert result["path_services"] == []


def test_cycles_do_not_cause_repeated_services():
    topology = make_topology()
    topology.dependencies.append(
        DependencyEdge(
            source_service="database",
            target_service="order",
            first_seen=datetime(2026, 10, 29, 10, 0, tzinfo=timezone.utc),
            last_seen=datetime(2026, 10, 29, 10, 5, tzinfo=timezone.utc),
        )
    )

    result = retrieve_candidate_graph_evidence(
        topology, "order", "database", max_depth=4
    )

    assert result["status"] == "FOUND"
    assert result["path_services"] == ["database", "order"]
    assert len(result["path_services"]) == len(set(result["path_services"]))


def test_shortest_path_is_selected_deterministically():
    topology = make_topology()
    first_seen = datetime(2026, 10, 29, 10, 0, tzinfo=timezone.utc)
    last_seen = datetime(2026, 10, 29, 10, 5, tzinfo=timezone.utc)

    topology.dependencies.append(
        DependencyEdge(
            source_service="database",
            target_service="reporting",
            first_seen=first_seen,
            last_seen=last_seen,
        )
    )

    first = retrieve_candidate_graph_evidence(
        topology, "order", "database", max_depth=3
    )
    second = retrieve_candidate_graph_evidence(
        topology, "order", "database", max_depth=3
    )

    assert first == second
    assert len(first["path_edges"]) == 2

