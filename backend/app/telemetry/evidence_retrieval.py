# SQLAlchemy helpers: select() builds queries, AsyncSession runs them
# without blocking the event loop.
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Database model for stored telemetry, and the incident being examined.
from backend.app.db.models import TelemetryEvent
from backend.app.telemetry.incident import IncidentContext


# Upper bound on events returned, so that one incident cannot load
# an unlimited amount of telemetry into memory.
DEFAULT_MAX_EVIDENCE_EVENTS = 500


# ---------------------------------------------------------------------------
# Telemetry retrieval
# ---------------------------------------------------------------------------
async def retrieve_telemetry_events(
    db: AsyncSession,
    incident: IncidentContext,
    limit: int = DEFAULT_MAX_EVIDENCE_EVENTS,
) -> list[TelemetryEvent]:
    """
    Retrieve bounded telemetry for an incident and related services.

    First retrieves events for the incident service. If capacity remains,
    it retrieves cross-service events sharing those events' trace IDs.
    Both queries use the incident time window.
    """
    # Step 1: Validate input. A limit of zero or less makes no sense.
    if limit < 1:
        raise ValueError("limit must be greater than zero")

    # Step 2: Define the incident time window (both ends inclusive).
    # The same filters are reused by both queries below.
    time_filters = (
        TelemetryEvent.timestamp >= incident.start_time,
        TelemetryEvent.timestamp <= incident.end_time,
    )

    # Step 3: Primary query - events emitted by the incident service,
    # oldest first. The ID breaks ties between equal timestamps.
    primary_result = await db.execute(
        select(TelemetryEvent)
        .where(
            TelemetryEvent.service_name == incident.service_name,
            *time_filters,
        )
        .order_by(
            TelemetryEvent.timestamp.asc(),
            TelemetryEvent.id.asc(),
        )
        .limit(limit)
    )

    # Convert the result into a list and work out the unused capacity.
    primary_events = list(primary_result.scalars().all())
    remaining = limit - len(primary_events)

    # Step 4: Stop early if the primary events already fill the limit.
    if remaining <= 0:
        return primary_events[:limit]

    # Step 5: Collect unique, non-empty trace IDs from the primary events.
    # Sorting keeps the order predictable.
    trace_ids = sorted({
        event.trace_id
        for event in primary_events
        if event.trace_id
    })

    # Without trace IDs there is no way to link other services.
    if not trace_ids:
        return primary_events

    # Step 6: Related query - events from other services that share a
    # trace ID, inside the same time window, limited to the remaining space.
    related_result = await db.execute(
        select(TelemetryEvent)
        .where(
            *time_filters,
            TelemetryEvent.service_name != incident.service_name,
            TelemetryEvent.trace_id.in_(trace_ids),
        )
        .order_by(
            TelemetryEvent.timestamp.asc(),
            TelemetryEvent.id.asc(),
        )
        .limit(remaining)
    )

    # Convert the related results into a list.
    related_events = list(related_result.scalars().all())

    # Keep the combined result bounded and deterministically ordered.
    events_by_id = {
        event.id: event
        for event in [*primary_events, *related_events]
    }

    # Step 7: Return events ordered by time, then ID, within the limit.
    return sorted(
        events_by_id.values(),
        key=lambda event: (event.timestamp, event.id),
    )[:limit]
