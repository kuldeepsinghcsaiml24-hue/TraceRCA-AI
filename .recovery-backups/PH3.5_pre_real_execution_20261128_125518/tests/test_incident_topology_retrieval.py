from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from neo4j.time import DateTime

from backend.app.telemetry.topology_service import TopologyService


NOW = DateTime(2026, 1, 1, tzinfo=timezone.utc)


def service_record(name):
    return {
        "service_name": name,
        "first_seen": NOW,
        "last_seen": NOW,
    }


def edge_record(source, target):
    return {
        "source_service": source,
        "target_service": target,
        "first_seen": NOW,
        "last_seen": NOW,
    }


def make_session(service_records, edge_records):
    session = MagicMock()

    service_result = MagicMock()
    service_result.data = AsyncMock(return_value=service_records)

    edge_result = MagicMock()
    edge_result.data = AsyncMock(return_value=edge_records)

    session.run = AsyncMock(
        side_effect=[service_result, edge_result]
    )

    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=session)
    context.__aexit__ = AsyncMock(return_value=False)

    return session, context


@pytest.mark.asyncio
async def test_get_incident_topology_returns_selected_services_and_edges():
    service_records = [
        service_record("payment-service"),
        service_record("database-service"),
        service_record("checkout-service"),
    ]
    edge_records = [
        edge_record("payment-service", "database-service"),
        edge_record("checkout-service", "payment-service"),
    ]

    session, context = make_session(service_records, edge_records)
    driver = MagicMock()
    driver.session.return_value = context

    with patch(
        "backend.app.telemetry.topology_service.neo4j_connection"
    ) as connection:
        connection.driver = driver

        topology = await TopologyService().get_incident_topology(
            "payment-service"
        )

    assert {
        service.service_name for service in topology.services
    } == {
        "payment-service",
        "database-service",
        "checkout-service",
    }

    assert [
        (edge.source_service, edge.target_service)
        for edge in topology.dependencies
    ] == [
        ("payment-service", "database-service"),
        ("checkout-service", "payment-service"),
    ]

    service_query = session.run.await_args_list[0]
    assert "DEPENDS_ON*1..2" in service_query.args[0]
    assert "LIMIT $max_services" in service_query.args[0]
    assert service_query.kwargs["max_services"] == 100

    edge_query = session.run.await_args_list[1]
    assert "source.service_name IN $service_names" in edge_query.args[0]
    assert "target.service_name IN $service_names" in edge_query.args[0]


@pytest.mark.asyncio
async def test_get_incident_topology_rejects_blank_service_name():
    with pytest.raises(ValueError, match="service_name"):
        await TopologyService().get_incident_topology("   ")


@pytest.mark.asyncio
async def test_get_incident_topology_requires_neo4j_driver():
    with patch(
        "backend.app.telemetry.topology_service.neo4j_connection"
    ) as connection:
        connection.driver = None

        with pytest.raises(RuntimeError, match="Neo4j"):
            await TopologyService().get_incident_topology(
                "payment-service"
            )

@pytest.mark.asyncio
async def test_get_incident_topology_returns_empty_when_service_is_missing():
    session = MagicMock()

    service_result = MagicMock()
    service_result.data = AsyncMock(return_value=[])
    session.run = AsyncMock(return_value=service_result)

    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=session)
    context.__aexit__ = AsyncMock(return_value=False)

    driver = MagicMock()
    driver.session.return_value = context

    with patch(
        "backend.app.telemetry.topology_service.neo4j_connection"
    ) as connection:
        connection.driver = driver

        topology = await TopologyService().get_incident_topology(
            "missing-service"
        )

    assert topology.services == []
    assert topology.dependencies == []
    session.run.assert_awaited_once()

@pytest.mark.asyncio
async def test_get_incident_topology_configures_query_service_limit():
    service_records = [
        service_record("incident-service")
    ] + [
        service_record(f"related-service-{index:03d}")
        for index in range(1, 121)
    ]

    session, context = make_session(service_records, [])
    driver = MagicMock()
    driver.session.return_value = context

    with patch(
        "backend.app.telemetry.topology_service.neo4j_connection"
    ) as connection:
        connection.driver = driver

        topology = await TopologyService().get_incident_topology(
            "incident-service"
        )

    service_query = session.run.await_args_list[0]
    assert "LIMIT $max_services" in service_query.args[0]
    assert service_query.kwargs["max_services"] == 100


@pytest.mark.asyncio
async def test_get_incident_topology_configures_query_service_limit():
    service_records = [
        service_record("incident-service")
    ] + [
        service_record(f"related-service-{index:03d}")
        for index in range(1, 121)
    ]

    session, context = make_session(service_records, [])
    driver = MagicMock()
    driver.session.return_value = context

    with patch(
        "backend.app.telemetry.topology_service.neo4j_connection"
    ) as connection:
        connection.driver = driver

        topology = await TopologyService().get_incident_topology(
            "incident-service"
        )

    service_query = session.run.await_args_list[0]
    assert "LIMIT $max_services" in service_query.args[0]
    assert service_query.kwargs["max_services"] == 100
