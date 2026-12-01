from datetime import datetime, timezone

import pytest

from backend.app.telemetry.topology import (
    DependencyEdge,
    ServiceNode,
    TopologyResponse,
)
from backend.app.telemetry.topology_analysis import (
    get_upstream_dependencies,
)


NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def make_topology():
    services = [
        ServiceNode(
            service_name=name,
            first_seen=NOW,
            last_seen=NOW,
        )
        for name in [
            "payment-service",
            "database-service",
            "inventory-service",
            "checkout-service",
            "unrelated-service",
        ]
    ]

    dependencies = [
        DependencyEdge(
            source_service="payment-service",
            target_service="database-service",
            first_seen=NOW,
            last_seen=NOW,
        ),
        DependencyEdge(
            source_service="database-service",
            target_service="inventory-service",
            first_seen=NOW,
            last_seen=NOW,
        ),
        DependencyEdge(
            source_service="checkout-service",
            target_service="payment-service",
            first_seen=NOW,
            last_seen=NOW,
        ),
    ]

    return TopologyResponse(
        services=services,
        dependencies=dependencies,
    )


def test_returns_direct_and_transitive_upstream_dependencies():
    result = get_upstream_dependencies(
        make_topology(),
        "payment-service",
    )

    assert result == [
        "database-service",
        "inventory-service",
    ]


def test_limits_upstream_traversal_depth():
    result = get_upstream_dependencies(
        make_topology(),
        "payment-service",
        max_depth=1,
    )

    assert result == ["database-service"]


def test_does_not_include_downstream_or_unrelated_services():
    result = get_upstream_dependencies(
        make_topology(),
        "payment-service",
    )

    assert "checkout-service" not in result
    assert "unrelated-service" not in result


def test_handles_cycles_without_repeating_services():
    topology = make_topology()
    topology.dependencies.append(
        DependencyEdge(
            source_service="inventory-service",
            target_service="payment-service",
            first_seen=NOW,
            last_seen=NOW,
        )
    )

    result = get_upstream_dependencies(
        topology,
        "payment-service",
    )

    assert result == [
        "database-service",
        "inventory-service",
    ]
    assert len(result) == len(set(result))


def test_returns_empty_for_unknown_service():
    assert get_upstream_dependencies(
        make_topology(),
        "missing-service",
    ) == []


def test_rejects_invalid_depth():
    with pytest.raises(ValueError, match="max_depth"):
        get_upstream_dependencies(
            make_topology(),
            "payment-service",
            max_depth=0,
        )

def test_returns_direct_and_transitive_downstream_impact():
    from backend.app.telemetry.topology_analysis import (
        get_downstream_impact,
    )

    result = get_downstream_impact(
        make_topology(),
        "payment-service",
    )

    assert result == ["checkout-service"]


def test_limits_downstream_traversal_depth():
    from backend.app.telemetry.topology_analysis import (
        get_downstream_impact,
    )

    result = get_downstream_impact(
        make_topology(),
        "database-service",
        max_depth=1,
    )

    assert result == ["payment-service"]


def test_does_not_include_upstream_or_unrelated_services():
    from backend.app.telemetry.topology_analysis import (
        get_downstream_impact,
    )

    result = get_downstream_impact(
        make_topology(),
        "payment-service",
    )

    assert "database-service" not in result
    assert "inventory-service" not in result
    assert "unrelated-service" not in result


def test_handles_downstream_cycles_without_repeating_services():
    from backend.app.telemetry.topology_analysis import (
        get_downstream_impact,
    )

    topology = make_topology()
    topology.dependencies.append(
        DependencyEdge(
            source_service="payment-service",
            target_service="checkout-service",
            first_seen=NOW,
            last_seen=NOW,
        )
    )

    result = get_downstream_impact(
        topology,
        "payment-service",
    )

    assert result == ["checkout-service"]
    assert len(result) == len(set(result))


def test_returns_empty_downstream_impact_for_unknown_service():
    from backend.app.telemetry.topology_analysis import (
        get_downstream_impact,
    )

    assert get_downstream_impact(
        make_topology(),
        "missing-service",
    ) == []


def test_rejects_invalid_downstream_depth():
    from backend.app.telemetry.topology_analysis import (
        get_downstream_impact,
    )

    with pytest.raises(ValueError, match="max_depth"):
        get_downstream_impact(
            make_topology(),
            "payment-service",
            max_depth=0,
        )

def test_topology_analysis_order_is_independent_of_edge_input_order():
    from backend.app.telemetry.topology_analysis import (
        get_downstream_impact,
    )

    topology = make_topology()
    original_edges = list(topology.dependencies)

    upstream_before = get_upstream_dependencies(
        topology, "payment-service"
    )
    downstream_before = get_downstream_impact(
        topology, "database-service"
    )

    topology.dependencies = list(reversed(original_edges))

    upstream_after = get_upstream_dependencies(
        topology, "payment-service"
    )
    downstream_after = get_downstream_impact(
        topology, "database-service"
    )

    assert upstream_after == upstream_before
    assert downstream_after == downstream_before


def test_topology_analysis_order_is_independent_of_edge_input_order():
    from backend.app.telemetry.topology_analysis import (
        get_downstream_impact,
    )

    topology = make_topology()
    original_edges = list(topology.dependencies)

    upstream_before = get_upstream_dependencies(
        topology, "payment-service"
    )
    downstream_before = get_downstream_impact(
        topology, "database-service"
    )

    topology.dependencies = list(reversed(original_edges))

    upstream_after = get_upstream_dependencies(
        topology, "payment-service"
    )
    downstream_after = get_downstream_impact(
        topology, "database-service"
    )

    assert upstream_after == upstream_before
    assert downstream_after == downstream_before
