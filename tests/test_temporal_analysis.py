from datetime import datetime, timedelta, timezone

from backend.app.telemetry.anomaly import Anomaly
from backend.app.telemetry.normalized import NormalizedTelemetry
from backend.app.telemetry.temporal_analysis import analyze_temporal_events


def make_event(event_id: int, timestamp: datetime) -> NormalizedTelemetry:
    return NormalizedTelemetry(
        event_id=event_id,
        event_type="trace",
        timestamp=timestamp,
        service_name="payment-service",
        status="OK",
    )


def make_anomaly(timestamp: datetime) -> Anomaly:
    return Anomaly(
        service_name="payment-service",
        anomaly_type="LATENCY",
        timestamp=timestamp,
        observed_value=500,
        expected_value=100,
        severity="HIGH",
        description="Payment latency increased",
    )


def test_events_are_sorted_chronologically():
    now = datetime.now(timezone.utc)
    events = [
        make_event(3, now + timedelta(seconds=2)),
        make_event(1, now),
        make_event(2, now + timedelta(seconds=1)),
    ]

    result = analyze_temporal_events(events)

    assert [event.event_id for event in result.events] == [1, 2, 3]


def test_events_are_classified_relative_to_anomaly():
    now = datetime.now(timezone.utc)
    events = [
        make_event(3, now + timedelta(seconds=5)),
        make_event(1, now - timedelta(seconds=5)),
        make_event(2, now),
    ]

    result = analyze_temporal_events(events, make_anomaly(now))

    assert result.events_before_anomaly == [1]
    assert result.events_at_anomaly == [2]
    assert result.events_after_anomaly == [3]
    assert [event.position for event in result.events] == [
        "BEFORE", "AT", "AFTER"
    ]


def test_events_without_anomaly_remain_unclassified():
    now = datetime.now(timezone.utc)
    events = [
        make_event(2, now + timedelta(seconds=1)),
        make_event(1, now),
    ]

    result = analyze_temporal_events(events)

    assert [event.event_id for event in result.events] == [1, 2]
    assert result.unclassified_events == [1, 2]
    assert all(event.position == "UNCLASSIFIED" for event in result.events)
    assert result.anomaly_timestamp is None


def test_equal_timestamps_are_ordered_by_event_id():
    now = datetime.now(timezone.utc)
    events = [
        make_event(9, now),
        make_event(2, now),
        make_event(5, now),
    ]

    result = analyze_temporal_events(events)

    assert [event.event_id for event in result.events] == [2, 5, 9]


def test_temporal_events_include_service_roles_from_topology():
    from backend.app.telemetry.topology import (
        DependencyEdge,
        ServiceNode,
        TopologyResponse,
    )

    now = datetime.now(timezone.utc)
    events = [
        NormalizedTelemetry(
            event_id=1,
            event_type="trace",
            timestamp=now - timedelta(seconds=10),
            service_name="database-service",
            status="OK",
        ),
        NormalizedTelemetry(
            event_id=2,
            event_type="trace",
            timestamp=now,
            service_name="payment-service",
            status="ERROR",
        ),
        NormalizedTelemetry(
            event_id=3,
            event_type="log",
            timestamp=now + timedelta(seconds=10),
            service_name="checkout-service",
            message="Checkout affected",
        ),
    ]

    topology = TopologyResponse(
        services=[
            ServiceNode(
                service_name=name,
                first_seen=now - timedelta(minutes=1),
                last_seen=now + timedelta(minutes=1),
            )
            for name in [
                "database-service",
                "payment-service",
                "checkout-service",
            ]
        ],
        dependencies=[
            DependencyEdge(
                source_service="payment-service",
                target_service="database-service",
                first_seen=now - timedelta(minutes=1),
                last_seen=now + timedelta(minutes=1),
            ),
            DependencyEdge(
                source_service="checkout-service",
                target_service="payment-service",
                first_seen=now - timedelta(minutes=1),
                last_seen=now + timedelta(minutes=1),
            ),
        ],
    )

    result = analyze_temporal_events(
        events,
        make_anomaly(now),
        incident_service_name="payment-service",
        topology=topology,
        upstream_dependencies=["database-service"],
        downstream_impact=["checkout-service"],
    )

    assert [event.service_role for event in result.events] == [
        "UPSTREAM_DEPENDENCY",
        "INCIDENT_SERVICE",
        "DOWNSTREAM_SERVICE",
    ]
    assert [event.position for event in result.events] == [
        "BEFORE",
        "AT",
        "AFTER",
    ]
    assert any(
        "does not establish causation" in limitation
        for limitation in result.limitations
    )


def test_temporal_events_use_unknown_role_without_topology():
    now = datetime.now(timezone.utc)
    result = analyze_temporal_events(
        [make_event(1, now)],
        make_anomaly(now),
        incident_service_name="payment-service",
        topology=None,
    )

    assert result.events[0].service_role == "UNKNOWN"
    assert any(
        "Topology was unavailable" in limitation
        for limitation in result.limitations
    )

def test_equivalent_instants_in_different_timezones_are_at_anomaly():
    from datetime import timedelta, timezone

    utc_time = datetime(2026, 10, 29, 12, 0, tzinfo=timezone.utc)
    india_time = utc_time.astimezone(timezone(timedelta(hours=5, minutes=30)))

    result = analyze_temporal_events(
        [make_event(1, india_time)],
        make_anomaly(utc_time),
    )

    assert result.events_at_anomaly == [1]
    assert result.events[0].seconds_from_anomaly == 0


def test_naive_telemetry_timestamp_is_rejected():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        make_event(1, datetime(2026, 10, 29, 12, 0))


def test_naive_anomaly_timestamp_is_rejected():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        make_anomaly(datetime(2026, 10, 29, 12, 0))


def test_mixed_aware_and_naive_event_timestamps_fail_clearly():
    import pytest
    from pydantic import ValidationError

    now = datetime.now(timezone.utc)
    with pytest.raises(ValidationError, match="timezone-aware"):
        make_event(2, datetime(2026, 10, 29, 12, 0))


def test_naive_anomaly_timestamp_is_rejected_by_temporal_analysis():
    import pytest

    now = datetime.now(timezone.utc)
    with pytest.raises((ValueError, TypeError)):
        analyze_temporal_events(
            [make_event(1, now)],
            make_anomaly(datetime(2026, 10, 29, 12, 0)),
        )
