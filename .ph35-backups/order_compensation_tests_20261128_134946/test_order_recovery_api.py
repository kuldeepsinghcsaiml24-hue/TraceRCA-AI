import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
ORDER_APP = ROOT / "services" / "order-service" / "app"

sys.path.insert(0, str(ROOT / "shared"))
sys.path.insert(0, str(ORDER_APP))

spec = importlib.util.spec_from_file_location(
    "tracerca_order_recovery_test_module",
    ORDER_APP / "main.py",
)
order_main = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = order_main
spec.loader.exec_module(order_main)

from tracerca_recovery import RecoveryStore


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        order_main,
        "_recovery_store",
        RecoveryStore(str(tmp_path / "order-recovery.sqlite3")),
    )
    monkeypatch.setattr(
        order_main,
        "_order_recovery_token",
        "test-order-recovery-secret",
    )
    monkeypatch.setattr(
        order_main,
        "PAYMENT_SERVICE_URL_BASELINE",
        "http://127.0.0.1:8002",
    )
    monkeypatch.setattr(
        order_main,
        "_payment_service_url",
        "http://127.0.0.1:8999",
    )

    with TestClient(order_main.app) as test_client:
        yield test_client


def test_order_recovery_rejects_missing_credentials(client):
    response = client.post(
        "/internal/recovery/restore-payment-dependency",
        headers={"Idempotency-Key": "order-test-001"},
    )

    assert response.status_code == 401


def test_order_recovery_restores_baseline_configuration(client):
    response = client.post(
        "/internal/recovery/restore-payment-dependency",
        headers={
            "Authorization": "Bearer test-order-recovery-secret",
            "Idempotency-Key": "order-test-002",
        },
    )

    assert response.status_code == 200
    body = response.json()

    assert body["service"] == "order-service"
    assert body["action"] == "restore_payment_dependency"
    assert body["status"] == "applied"
    assert isinstance(body["config_revision"], int)
    assert body["config_revision"] >= 0
    assert body["changed"] is True
    assert order_main.get_payment_service_url() == "http://127.0.0.1:8002"


def test_order_recovery_replays_same_idempotency_result(client):
    headers = {
        "Authorization": "Bearer test-order-recovery-secret",
        "Idempotency-Key": "order-test-003",
    }

    first = client.post(
        "/internal/recovery/restore-payment-dependency",
        headers=headers,
    )
    second = client.post(
        "/internal/recovery/restore-payment-dependency",
        headers=headers,
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()
