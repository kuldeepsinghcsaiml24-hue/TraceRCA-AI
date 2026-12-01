from contextlib import asynccontextmanager
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from neo4j.exceptions import ServiceUnavailable

from backend.app.main import app
from backend.app.telemetry.topology import (
    DependencyEdge,
    ServiceNode,
    TopologyResponse,
)
from backend.app.telemetry.topology_service import topology_service


@pytest.fixture
def client():
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def test_lifespan(_app):
        yield

    app.router.lifespan_context = test_lifespan
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.router.lifespan_context = original_lifespan


def test_dashboard_topology_returns_services_and_dependencies(client):
    now = datetime.now(timezone.utc)
    topology = TopologyResponse(
        services=[
            ServiceNode(
                service_name="order-service",
                first_seen=now,
                last_seen=now,
            ),
            ServiceNode(
                service_name="payment-service",
                first_seen=now,
                last_seen=now,
            ),
        ],
        dependencies=[
            DependencyEdge(
                source_service="order-service",
                target_service="payment-service",
                first_seen=now,
                last_seen=now,
            ),
        ],
    )

    with patch.object(
        topology_service,
        "get_topology",
        new_callable=AsyncMock,
        return_value=topology,
    ):
        response = client.get("/dashboard/topology")

    assert response.status_code == 200
    data = response.json()
    assert len(data["services"]) == 2
    assert len(data["dependencies"]) == 1
    assert {
        service["service_name"] for service in data["services"]
    } == {"order-service", "payment-service"}
    assert data["dependencies"][0]["source_service"] == "order-service"
    assert data["dependencies"][0]["target_service"] == "payment-service"


def test_dashboard_topology_returns_503_when_neo4j_is_uninitialized(client):
    with patch.object(
        topology_service,
        "get_topology",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Neo4j connection is not initialized"),
    ):
        response = client.get("/dashboard/topology")

    assert response.status_code == 503
    assert response.json()["detail"] == "Service topology is unavailable"


def test_dashboard_topology_handles_neo4j_unavailable(client):
    with patch.object(
        topology_service,
        "get_topology",
        new_callable=AsyncMock,
        side_effect=ServiceUnavailable("Neo4j is unavailable"),
    ):
        response = client.get("/dashboard/topology")

    assert response.status_code == 503
    assert response.json()["detail"] == "Service topology is unavailable"
