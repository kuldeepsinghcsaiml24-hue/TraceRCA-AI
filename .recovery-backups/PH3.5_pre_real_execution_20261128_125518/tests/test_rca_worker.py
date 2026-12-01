import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from backend.app.telemetry import rca_worker as worker_module
from backend.app.telemetry.incident import IncidentContext
from backend.app.telemetry.rca_job_schemas import RCAJobPayload


class FakeSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class FakeResult:
    def model_dump(self, *, mode):
        assert mode == "json"
        return {
            "incident_id": str(uuid4()),
            "test_result": True,
            "remediation_plan": {
                "incident_id": str(uuid4()),
                "plan": {
                    "plan_status": "INVESTIGATION_REQUIRED",
                    "recommendations": [
                        {
                            "recommendation_type": "INVESTIGATION",
                            "execution_status": "NOT_EXECUTED",
                        }
                    ],
                },
                "disclaimer": (
                    "Advisory recommendations only. "
                    "No remediation action has been executed or authorized."
                ),
            },
        }


def make_payload():
    now = datetime.now(timezone.utc)
    incident = IncidentContext(
        incident_id=uuid4(),
        service_name="worker-test-service",
        start_time=now - timedelta(minutes=5),
        end_time=now,
    )
    return RCAJobPayload(job_id=uuid4(), incident=incident)


def mock_claim(monkeypatch):
    async def claim(job_id, *, owner_token, allow_reclaim=False):
        return {
            "job_id": str(job_id),
            "status": "RUNNING",
            "attempt_count": 1,
            "owner_token": owner_token,
        }

    monkeypatch.setattr(worker_module, "claim_job", claim)


@pytest.mark.asyncio
async def test_worker_completes_successful_job(monkeypatch):
    payload = make_payload()
    mock_claim(monkeypatch)

    monkeypatch.setattr(
        worker_module, "AsyncSessionLocal", lambda: FakeSession()
    )
    execute = AsyncMock(return_value=FakeResult())
    monkeypatch.setattr(worker_module, "execute_rca_analysis", execute)

    update = AsyncMock(return_value=True)
    acknowledge = AsyncMock(return_value=1)
    monkeypatch.setattr(worker_module, "update_owned_job_state", update)
    monkeypatch.setattr(
        worker_module, "acknowledge_job_message", acknowledge
    )

    worker = worker_module.RCAWorker()
    await worker._process_message(
        "100-0",
        {
            "job_id": str(payload.job_id),
            "payload": payload.model_dump_json(),
        },
        allow_reclaim=False,
    )

    execute.assert_awaited_once()
    update.assert_awaited_once()
    assert update.await_args.kwargs["status"] == "COMPLETED"
    assert update.await_args.kwargs["owner_token"]
    assert update.await_args.kwargs["result"]["test_result"] is True

    stored_result = update.await_args.kwargs["result"]
    assert "remediation_plan" in stored_result

    stored_plan = stored_result["remediation_plan"]
    assert stored_plan["plan"]["plan_status"] == "INVESTIGATION_REQUIRED"
    assert stored_plan["plan"]["recommendations"][0]["execution_status"] == (
        "NOT_EXECUTED"
    )
    assert "No remediation action has been executed or authorized." in (
        stored_plan["disclaimer"]
    )
    acknowledge.assert_awaited_once_with("100-0")


@pytest.mark.asyncio
async def test_worker_retries_when_rca_execution_fails(monkeypatch):
    payload = make_payload()
    mock_claim(monkeypatch)

    monkeypatch.setattr(
        worker_module, "AsyncSessionLocal", lambda: FakeSession()
    )
    execute = AsyncMock(side_effect=RuntimeError("simulated failure"))
    monkeypatch.setattr(worker_module, "execute_rca_analysis", execute)

    retry = AsyncMock(return_value={"status": "QUEUED", "message_id": "101-0"})
    monkeypatch.setattr(
        worker_module, "retry_or_fail_owned_job", retry
    )
    acknowledge = AsyncMock(return_value=1)
    monkeypatch.setattr(
        worker_module, "acknowledge_job_message", acknowledge
    )

    worker = worker_module.RCAWorker()
    await worker._process_message(
        "100-0",
        {
            "job_id": str(payload.job_id),
            "payload": payload.model_dump_json(),
        },
        allow_reclaim=False,
    )

    retry.assert_awaited_once()
    assert retry.await_args.kwargs["message_id"] == "100-0"
    assert retry.await_args.kwargs["owner_token"]
    assert "worker logs" in retry.await_args.kwargs["error"]
    acknowledge.assert_not_awaited()


@pytest.mark.asyncio
async def test_worker_does_not_complete_job_after_ownership_loss(monkeypatch):
    payload = make_payload()
    mock_claim(monkeypatch)

    monkeypatch.setattr(
        worker_module, "AsyncSessionLocal", lambda: FakeSession()
    )
    monkeypatch.setattr(
        worker_module, "HEARTBEAT_INTERVAL_SECONDS", 0.01
    )

    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=0)
    monkeypatch.setattr(
        worker_module.redis_client, "client", fake_client
    )

    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_execution(*, db, incident):
        started.set()
        await release.wait()
        return FakeResult()

    monkeypatch.setattr(
        worker_module, "execute_rca_analysis", slow_execution
    )
    update = AsyncMock(return_value=True)
    acknowledge = AsyncMock(return_value=1)
    monkeypatch.setattr(worker_module, "update_owned_job_state", update)
    monkeypatch.setattr(
        worker_module, "acknowledge_job_message", acknowledge
    )

    worker = worker_module.RCAWorker()
    task = asyncio.create_task(
        worker._process_message(
            "102-0",
            {
                "job_id": str(payload.job_id),
                "payload": payload.model_dump_json(),
            },
            allow_reclaim=False,
        )
    )

    await asyncio.wait_for(started.wait(), timeout=1)
    for _ in range(20):
        if fake_client.eval.await_count:
            break
        await asyncio.sleep(0.01)

    assert fake_client.eval.await_count > 0
    release.set()
    await asyncio.wait_for(task, timeout=2)

    update.assert_not_awaited()
    acknowledge.assert_not_awaited()


@pytest.mark.asyncio
async def test_worker_fails_and_acknowledges_malformed_payload(monkeypatch):
    job_id = uuid4()
    mock_claim(monkeypatch)

    update = AsyncMock(return_value=True)
    acknowledge = AsyncMock(return_value=1)
    execute = AsyncMock()

    monkeypatch.setattr(worker_module, "update_owned_job_state", update)
    monkeypatch.setattr(
        worker_module, "acknowledge_job_message", acknowledge
    )
    monkeypatch.setattr(worker_module, "execute_rca_analysis", execute)

    worker = worker_module.RCAWorker()
    await worker._process_message(
        "104-0",
        {
            "job_id": str(job_id),
            "payload": "{invalid-json",
        },
        allow_reclaim=False,
    )

    update.assert_awaited_once()
    assert update.await_args.args[0] == job_id
    assert update.await_args.kwargs["status"] == "FAILED"
    assert update.await_args.kwargs["error"] == "Invalid RCA job payload."
    assert update.await_args.kwargs["owner_token"]
    acknowledge.assert_awaited_once_with("104-0")
    execute.assert_not_awaited()
@pytest.mark.asyncio
async def test_worker_acknowledges_message_with_invalid_job_id(monkeypatch):
    acknowledge = AsyncMock(return_value=1)
    claim = AsyncMock()
    monkeypatch.setattr(
        worker_module, "acknowledge_job_message", acknowledge
    )
    monkeypatch.setattr(worker_module, "claim_job", claim)

    worker = worker_module.RCAWorker()
    await worker._process_message(
        "103-0",
        {"job_id": "not-a-uuid", "payload": "{}"},
        allow_reclaim=False,
    )

    acknowledge.assert_awaited_once_with("103-0")
    claim.assert_not_awaited()


