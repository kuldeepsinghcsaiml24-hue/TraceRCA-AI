import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from unittest.mock import AsyncMock

import pytest

from backend.app.telemetry import rca_job_queue as queue
from backend.app.telemetry.incident import IncidentContext
from backend.app.telemetry.rca_job_schemas import RCAJobPayload


def make_payload() -> RCAJobPayload:
    now = datetime.now(timezone.utc)
    incident = IncidentContext(
        incident_id=uuid4(),
        service_name="queue-test-service",
        start_time=now - timedelta(minutes=2),
        end_time=now,
    )
    return RCAJobPayload(job_id=uuid4(), incident=incident)


@pytest.mark.asyncio
async def test_enqueue_job_uses_atomic_script_and_returns_message_id(monkeypatch):
    payload = make_payload()
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=b"12345-0")
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    message_id = await queue.enqueue_job(payload)

    assert message_id == "12345-0"
    fake_client.eval.assert_awaited_once()
    args = fake_client.eval.await_args.args
    assert args[0] == queue._ENQUEUE_SCRIPT
    assert args[1] == 2
    assert args[2] == queue._state_key(payload.job_id)
    assert args[3] == queue.RCA_JOB_STREAM
    assert args[4] == str(payload.job_id)
    assert json.loads(args[6])["status"] == "QUEUED"


@pytest.mark.asyncio
async def test_enqueue_job_rejects_duplicate_id(monkeypatch):
    payload = make_payload()
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=None)
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    with pytest.raises(ValueError, match="already exists"):
        await queue.enqueue_job(payload)


@pytest.mark.asyncio
async def test_get_job_state_returns_none_when_missing(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.get = AsyncMock(return_value=None)
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    assert await queue.get_job_state(uuid4()) is None


@pytest.mark.asyncio
async def test_get_job_state_decodes_json(monkeypatch):
    expected = {"status": "QUEUED", "result": None}
    fake_client = type("FakeRedis", (), {})()
    fake_client.get = AsyncMock(return_value=json.dumps(expected))
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    assert await queue.get_job_state(uuid4()) == expected


@pytest.mark.asyncio
async def test_get_job_state_decodes_raw_result_json_preserving_empty_lists(
    monkeypatch,
):
    result = {
        "evidence": {
            "telemetry_events": [],
            "correlations": [],
            "temporal_analysis": {"events": []},
        },
        "root_cause_analysis": {"candidates": []},
    }
    stored_state = {
        "job_id": str(uuid4()),
        "incident_id": str(uuid4()),
        "status": "COMPLETED",
        "result": None,
        "result_json": json.dumps(result),
    }

    fake_client = type("FakeRedis", (), {})()
    fake_client.get = AsyncMock(return_value=json.dumps(stored_state))
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    state = await queue.get_job_state(stored_state["job_id"])

    assert state is not None
    assert "result_json" not in state
    assert state["result"]["evidence"]["telemetry_events"] == []
    assert state["result"]["evidence"]["correlations"] == []
    assert state["result"]["evidence"]["temporal_analysis"]["events"] == []
    assert state["result"]["root_cause_analysis"]["candidates"] == []


@pytest.mark.asyncio
async def test_update_job_state_returns_true_for_success(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=1)
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    result = await queue.update_job_state(
        uuid4(),
        status="RUNNING",
        expected_status="QUEUED",
    )

    assert result is True
    args = fake_client.eval.await_args.args
    assert args[0] == queue._UPDATE_STATE_SCRIPT
    assert args[1] == 1
    assert args[3] == "RUNNING"
    assert args[6] == "QUEUED"


@pytest.mark.asyncio
async def test_update_job_state_returns_false_when_missing(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=0)
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    assert await queue.update_job_state(
        uuid4(),
        status="RUNNING",
    ) is False


@pytest.mark.asyncio
async def test_update_job_state_rejects_stale_status(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=-2)
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    with pytest.raises(ValueError, match="status changed"):
        await queue.update_job_state(
            uuid4(),
            status="FAILED",
            expected_status="QUEUED",
        )


@pytest.mark.asyncio
async def test_update_job_state_rejects_illegal_transition(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=-1)
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    with pytest.raises(ValueError, match="Invalid RCA job transition"):
        await queue.update_job_state(
            uuid4(),
            status="RUNNING",
        )


@pytest.mark.asyncio
async def test_update_job_state_rejects_unknown_status_before_redis(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock()
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    with pytest.raises(ValueError, match="Invalid RCA job status"):
        await queue.update_job_state(
            uuid4(),
            status="UNKNOWN",
        )

    fake_client.eval.assert_not_awaited()


def test_queue_scripts_include_atomic_duplicate_and_transition_guards():
    assert "EXISTS" in queue._ENQUEUE_SCRIPT
    assert "XADD" in queue._ENQUEUE_SCRIPT
    assert "SET" in queue._ENQUEUE_SCRIPT
    assert "expected_status" not in queue._UPDATE_STATE_SCRIPT
    assert "current_status ~= ARGV[4]" in queue._UPDATE_STATE_SCRIPT
    assert "COMPLETED" in queue._UPDATE_STATE_SCRIPT
    assert "FAILED" in queue._UPDATE_STATE_SCRIPT


@pytest.mark.asyncio
async def test_claim_job_returns_claimed_state(monkeypatch):
    job_id = uuid4()
    state = {
        "job_id": str(job_id),
        "status": "RUNNING",
        "attempt_count": 1,
        "owner_token": "worker-token-1",
    }
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=[1, json.dumps(state)])
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    result = await queue.claim_job(
        job_id,
        owner_token="worker-token-1",
    )

    assert result == state
    args = fake_client.eval.await_args.args
    assert args[0] == queue._CLAIM_JOB_SCRIPT
    assert args[1] == 1
    assert args[2] == queue._state_key(job_id)
    assert args[3] == "worker-token-1"


@pytest.mark.asyncio
async def test_claim_job_returns_none_when_not_claimable(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=[-1, ""])
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    result = await queue.claim_job(
        uuid4(),
        owner_token="worker-token-2",
    )

    assert result is None


@pytest.mark.asyncio
async def test_claim_job_rejects_empty_owner_token(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock()
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    with pytest.raises(ValueError, match="must not be empty"):
        await queue.claim_job(uuid4(), owner_token=" ")

    fake_client.eval.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_owned_job_state_succeeds(monkeypatch):
    job_id = uuid4()
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=1)
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    result = await queue.update_owned_job_state(
        job_id,
        owner_token="worker-token-1",
        status="COMPLETED",
        result={"root_cause": "payment-service"},
    )

    assert result is True
    args = fake_client.eval.await_args.args
    assert args[0] == queue._UPDATE_OWNED_STATE_SCRIPT
    assert args[1] == 1
    assert args[2] == queue._state_key(job_id)
    assert args[3] == "COMPLETED"
    assert args[6] == "worker-token-1"


@pytest.mark.asyncio
async def test_update_owned_job_state_rejects_stale_owner(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=-2)
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    with pytest.raises(ValueError, match="no longer owns"):
        await queue.update_owned_job_state(
            uuid4(),
            owner_token="old-worker-token",
            status="COMPLETED",
        )




@pytest.mark.asyncio
async def test_reclaim_abandoned_messages_returns_cursor_and_messages(monkeypatch):
    messages = [("12345-0", {"job_id": "test-job"})]
    fake_client = type("FakeRedis", (), {})()
    fake_client.xautoclaim = AsyncMock(return_value=("0-0", messages))
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    cursor, claimed = await queue.reclaim_abandoned_messages("worker-recovery")

    assert cursor == "0-0"
    assert claimed == messages
    fake_client.xautoclaim.assert_awaited_once_with(
        queue.RCA_JOB_STREAM,
        queue.RCA_JOB_GROUP,
        "worker-recovery",
        queue.RCA_JOB_RECLAIM_IDLE_MS,
        "0-0",
        count=queue.RCA_JOB_BATCH_SIZE,
    )


@pytest.mark.asyncio
async def test_reclaim_abandoned_messages_validates_arguments(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.xautoclaim = AsyncMock()
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    with pytest.raises(ValueError, match="Consumer name"):
        await queue.reclaim_abandoned_messages(" ")

    with pytest.raises(ValueError, match="idle time"):
        await queue.reclaim_abandoned_messages("worker", min_idle_ms=-1)

    with pytest.raises(ValueError, match="batch size"):
        await queue.reclaim_abandoned_messages("worker", count=0)

    fake_client.xautoclaim.assert_not_awaited()


@pytest.mark.asyncio
async def test_acknowledge_job_message_returns_count(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.xack = AsyncMock(return_value=1)
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    result = await queue.acknowledge_job_message("12345-0")

    assert result == 1
    fake_client.xack.assert_awaited_once_with(
        queue.RCA_JOB_STREAM,
        queue.RCA_JOB_GROUP,
        "12345-0",
    )


@pytest.mark.asyncio
async def test_acknowledge_job_message_rejects_empty_id(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.xack = AsyncMock()
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    with pytest.raises(ValueError, match="message ID"):
        await queue.acknowledge_job_message(" ")

    fake_client.xack.assert_not_awaited()


@pytest.mark.asyncio
async def test_retry_or_fail_owned_job_schedules_retry(monkeypatch):
    job_id = uuid4()
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=[1, "98765-0"])
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    result = await queue.retry_or_fail_owned_job(
        job_id,
        owner_token="worker-token-1",
        payload_json='{"job_id":"test"}',
        message_id="12345-0",
        error="temporary failure",
    )

    assert result == {"status": "QUEUED", "message_id": "98765-0"}
    args = fake_client.eval.await_args.args
    assert args[0] == queue._RETRY_OWNED_JOB_SCRIPT
    assert args[1] == 2
    assert args[2] == queue._state_key(job_id)
    assert args[3] == queue.RCA_JOB_STREAM
    assert args[4] == "worker-token-1"
    assert args[10] == queue.RCA_JOB_GROUP
    assert args[11] == "12345-0"


@pytest.mark.asyncio
async def test_retry_or_fail_owned_job_marks_exhausted_attempts_failed(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=[2, ""])
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    result = await queue.retry_or_fail_owned_job(
        uuid4(),
        owner_token="worker-token-1",
        payload_json='{"job_id":"test"}',
        message_id="12345-0",
        error="attempts exhausted",
    )

    assert result == {"status": "FAILED", "message_id": None}


@pytest.mark.asyncio
async def test_retry_or_fail_owned_job_rejects_stale_owner(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock(return_value=[-2, ""])
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    with pytest.raises(ValueError, match="no longer owns"):
        await queue.retry_or_fail_owned_job(
            uuid4(),
            owner_token="old-worker",
            payload_json='{"job_id":"test"}',
            message_id="12345-0",
            error="failure",
        )


@pytest.mark.asyncio
async def test_retry_or_fail_owned_job_rejects_empty_owner_token(monkeypatch):
    fake_client = type("FakeRedis", (), {})()
    fake_client.eval = AsyncMock()
    monkeypatch.setattr(queue.redis_client, "client", fake_client)

    with pytest.raises(ValueError, match="must not be empty"):
        await queue.retry_or_fail_owned_job(
            uuid4(),
            owner_token=" ",
            payload_json='{"job_id":"test"}',
            message_id="12345-0",
            error="failure",
        )

    fake_client.eval.assert_not_awaited()
