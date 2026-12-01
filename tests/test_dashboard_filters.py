from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.db.database import get_db


def make_result(rows=None, scalar=None, recent_events=None):
    result = MagicMock()
    result.all.return_value = rows or []
    result.scalar_one.return_value = scalar
    result.scalars.return_value.all.return_value = recent_events or []
    return result


@pytest.fixture
def client():
    mock_db = AsyncMock()
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = lambda: mock_db

    test_client = TestClient(app)
    try:
        yield test_client, mock_db
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


def test_overview_rejects_unsupported_source(client):
    test_client, mock_db = client

    response = test_client.get("/dashboard/overview?source=unknown")

    assert response.status_code == 400
    mock_db.execute.assert_not_awaited()


def test_services_rejects_unsupported_source(client):
    test_client, mock_db = client

    response = test_client.get("/dashboard/services?source=unknown")

    assert response.status_code == 400
    mock_db.execute.assert_not_awaited()


def test_overview_filters_testbed_events(client):
    test_client, mock_db = client
    mock_db.execute.side_effect = [
        make_result(rows=[("trace", 22)]),
        make_result(scalar=22),
        make_result(scalar=2),
        make_result(scalar=0),
        make_result(recent_events=[]),
    ]

    response = test_client.get("/dashboard/overview?source=testbed")

    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "testbed"
    assert data["total_events"] == 22
    assert data["trace_count"] == 22
    assert data["log_count"] == 0
    assert data["metric_count"] == 0
    assert data["service_count"] == 2
    assert mock_db.execute.await_count == 5


def test_services_filters_testbed_services(client):
    test_client, mock_db = client

    order_service = MagicMock(
        service_name="order-service",
        event_count=6,
        error_trace_count=0,
        average_duration_ms=100.0,
        last_seen=None,
    )
    payment_service = MagicMock(
        service_name="payment-service",
        event_count=16,
        error_trace_count=0,
        average_duration_ms=10.0,
        last_seen=None,
    )
    mock_db.execute.return_value = make_result(
        rows=[order_service, payment_service]
    )

    response = test_client.get("/dashboard/services?source=testbed")

    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "testbed"
    assert data["service_count"] == 2
    assert {
        service["service_name"] for service in data["services"]
    } == {"order-service", "payment-service"}


def test_overview_defaults_to_all_sources(client):
    test_client, mock_db = client
    mock_db.execute.side_effect = [
        make_result(rows=[
            ("trace", 68),
            ("log", 35),
            ("metric", 34),
        ]),
        make_result(scalar=137),
        make_result(scalar=7),
        make_result(scalar=2),
        make_result(recent_events=[]),
    ]

    response = test_client.get("/dashboard/overview")

    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "all"
    assert data["total_events"] == 137
    assert data["trace_count"] == 68
    assert data["log_count"] == 35
    assert data["metric_count"] == 34
    assert data["service_count"] == 7
