from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.app.db.models import TelemetryEvent
from backend.app.telemetry.evidence_retrieval import (
    retrieve_telemetry_events,
)
from backend.app.telemetry.incident import IncidentContext


def make_incident():
    now = datetime.now(timezone.utc)
    return IncidentContext(
        service_name="payment-service",
        start_time=now - timedelta(minutes=5),
        end_time=now,
    )


def make_event(event_id, service, timestamp, trace_id=None):
    return TelemetryEvent(
        id=event_id,
        event_type="trace",
        service_name=service,
        timestamp=timestamp,
        trace_id=trace_id,
    )


def mock_result(events):
    result = MagicMock()
    result.scalars.return_value.all.return_value = events
    return result


@pytest.mark.asyncio
async def test_retrieves_related_services_within_total_limit():
    incident = make_incident()
    now = incident.end_time

    primary = make_event(2, "payment-service", now, "trace-1")
    earlier_related = make_event(
        3, "order-service", now - timedelta(seconds=1), "trace-1"
    )
    later_related = make_event(
        4, "order-service", now, "trace-1"
    )

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[
        mock_result([primary]),
        mock_result([later_related, earlier_related]),
    ])

    events = await retrieve_telemetry_events(db, incident, limit=3)

    assert [event.id for event in events] == [3, 2, 4]
    assert len(events) <= 3
    assert db.execute.await_count == 2


@pytest.mark.asyncio
async def test_does_not_query_related_services_without_trace_ids():
    incident = make_incident()
    event = make_event(
        1, "payment-service", incident.end_time, trace_id=None
    )

    db = MagicMock()
    db.execute = AsyncMock(return_value=mock_result([event]))

    events = await retrieve_telemetry_events(db, incident, limit=10)

    assert [item.id for item in events] == [1]
    db.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_rejects_non_positive_event_limit():
    db = MagicMock()
    db.execute = AsyncMock()

    with pytest.raises(ValueError, match="greater than zero"):
        await retrieve_telemetry_events(db, make_incident(), limit=0)

    db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_primary_service_events_take_priority_when_limit_is_reached():
    incident = make_incident()
    now = incident.end_time

    primary_events = [
        make_event(1, "payment-service", now - timedelta(seconds=2), "trace-1"),
        make_event(2, "payment-service", now - timedelta(seconds=1), "trace-2"),
    ]

    db = MagicMock()
    db.execute = AsyncMock(return_value=mock_result(primary_events))

    events = await retrieve_telemetry_events(db, incident, limit=2)

    assert [event.id for event in events] == [1, 2]
    assert db.execute.await_count == 1


@pytest.mark.asyncio
async def test_retrieval_returns_deterministic_timestamp_and_id_order():
    incident = make_incident()
    now = incident.end_time

    primary = make_event(5, "payment-service", now, "trace-1")
    related_same_time_higher_id = make_event(
        9, "order-service", now, "trace-1"
    )
    related_earlier = make_event(
        3, "order-service", now - timedelta(seconds=1), "trace-1"
    )
    related_same_time_lower_id = make_event(
        7, "order-service", now, "trace-1"
    )

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[
        mock_result([primary]),
        mock_result([
            related_same_time_higher_id,
            related_earlier,
            related_same_time_lower_id,
        ]),
    ])

    events = await retrieve_telemetry_events(db, incident, limit=4)

    assert [event.id for event in events] == [3, 5, 7, 9]


@pytest.mark.asyncio
async def test_retrieval_does_not_exceed_total_event_limit():
    incident = make_incident()
    now = incident.end_time

    primary = make_event(1, "payment-service", now, "trace-1")
    related = [
        make_event(i, "order-service", now, "trace-1")
        for i in range(2, 8)
    ]

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[
        mock_result([primary]),
        mock_result(related[:2]),
    ])

    events = await retrieve_telemetry_events(db, incident, limit=3)

    assert len(events) <= 3
    assert len({event.id for event in events}) == len(events)


@pytest.mark.asyncio
async def test_retrieval_uses_both_incident_time_boundaries():
    incident = make_incident()

    db = MagicMock()
    db.execute = AsyncMock(return_value=mock_result([]))

    await retrieve_telemetry_events(db, incident, limit=10)

    statement = db.execute.await_args_list[0].args[0]
    compiled_sql = str(statement.compile(
        compile_kwargs={"literal_binds": True}
    ))

    assert "timestamp >=" in compiled_sql
    assert "timestamp <=" in compiled_sql
