"""Background worker for asynchronous TraceRCA RCA jobs."""

# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------
# This worker runs as a standalone process, separate from the API server.
# It reads RCA jobs from a Redis Stream using a consumer group.
#
# Lifecycle of a job:
#   1. A message is read from the stream (new or reclaimed).
#   2. The worker claims the job by writing its owner token.
#   3. The RUNNING state is persisted to the database.
#   4. A heartbeat task keeps the pending message "alive".
#   5. The RCA pipeline is executed.
#   6. The job is marked COMPLETED, re-queued for retry, or FAILED.
#   7. The stream message is acknowledged when appropriate.
# ---------------------------------------------------------------------------

# Standard library imports
import asyncio
import logging
from uuid import UUID, uuid4

# Infrastructure clients: Redis, SQL database and Neo4j
from ..cache.dependencies import redis_client
from ..db.database import AsyncSessionLocal
from ..db.neo4j import neo4j_connection

# Domain model and the core RCA execution pipeline
from .incident import IncidentContext
from .rca_execution_service import execute_rca_analysis

# Queue configuration and Redis job-state helpers
from .rca_job_queue import (
    RCA_JOB_BATCH_SIZE,
    RCA_JOB_BLOCK_MS,
    RCA_JOB_GROUP,
    RCA_JOB_MAX_ATTEMPTS,
    RCA_JOB_RECLAIM_IDLE_MS,
    RCA_JOB_STREAM,
    acknowledge_job_message,
    claim_job,
    ensure_consumer_group,
    get_job_state,
    reclaim_abandoned_messages,
    retry_or_fail_owned_job,
    update_owned_job_state,
)

# Schema used to validate the job payload read from the stream
from .rca_job_schemas import RCAJobPayload

# Database persistence helpers for each job state transition
from .rca_persistence import (
    record_rca_job_completed,
    record_rca_job_failed,
    record_rca_job_retry,
    record_rca_job_running,
)


# ---------------------------------------------------------------------------
# Module-level configuration
# ---------------------------------------------------------------------------

logger = logging.getLogger("tracerca.rca_worker")

# Heartbeat runs about three times within the reclaim idle window,
# and never more often than once per second.
HEARTBEAT_INTERVAL_SECONDS = max(
    1,
    RCA_JOB_RECLAIM_IDLE_MS // 3000,
)

# Refresh the pending-message idle time only while this worker still owns
# the RUNNING job. The ownership check and XCLAIM happen atomically in Redis.
#
# Script inputs:
#   KEYS[1] -> job state key
#   KEYS[2] -> job stream name
#   ARGV[1] -> consumer group
#   ARGV[2] -> consumer name
#   ARGV[3] -> stream message ID
#   ARGV[4] -> owner token
#
# Returns 1 when the heartbeat succeeded, otherwise 0.
_HEARTBEAT_SCRIPT = """
local raw_state = redis.call('GET', KEYS[1])
if not raw_state then
    return 0
end

local state = cjson.decode(raw_state)
if state.status ~= 'RUNNING' or state.owner_token ~= ARGV[4] then
    return 0
end

local claimed = redis.call(
    'XCLAIM', KEYS[2], ARGV[1], ARGV[2], 0, ARGV[3], 'JUSTID'
)
if #claimed == 0 then
    return 0
end

return 1
"""
class RCAWorker:
    """Consume RCA jobs using Redis Streams and execute the RCA pipeline."""

    def __init__(self) -> None:
        # A unique name lets Redis track pending messages per worker.
        self.consumer_name = f"rca-worker-{uuid4()}"
        # Position from which the next abandoned-message scan starts.
        self.reclaim_cursor = "0-0"

    # -----------------------------------------------------------------------
    # Main loop
    # -----------------------------------------------------------------------

    async def run(self) -> None:
        """Continuously recover abandoned messages and consume new jobs."""
        # The consumer group must exist before reading from the stream.
        await ensure_consumer_group()
        logger.info("RCA worker started: %s", self.consumer_name)

        while True:
            try:
                # Step 1: look for messages left behind by other workers.
                self.reclaim_cursor, abandoned = (
                    await reclaim_abandoned_messages(
                        self.consumer_name,
                        start_id=self.reclaim_cursor,
                        min_idle_ms=RCA_JOB_RECLAIM_IDLE_MS,
                        count=RCA_JOB_BATCH_SIZE,
                    )
                )

                # Recovered messages are handled before any new ones.
                if abandoned:
                    for message_id, fields in abandoned:
                        await self._process_message(
                            str(message_id), fields, allow_reclaim=True
                        )
                    continue

                # Step 2: block and wait for brand new messages (">").
                response = await redis_client.client.xreadgroup(
                    groupname=RCA_JOB_GROUP,
                    consumername=self.consumer_name,
                    streams={RCA_JOB_STREAM: ">"},
                    count=RCA_JOB_BATCH_SIZE,
                    block=RCA_JOB_BLOCK_MS,
                )

                # Step 3: process each message one at a time.
                for _, messages in response or []:
                    for message_id, fields in messages:
                        await self._process_message(
                            str(message_id), fields, allow_reclaim=False
                        )

            except asyncio.CancelledError:
                # Let shutdown requests propagate normally.
                raise
            except Exception:
                # Any other error should not kill the worker.
                logger.exception("Worker loop error; will retry.")
                await asyncio.sleep(1)

    # -----------------------------------------------------------------------
    # Heartbeat handling
    # -----------------------------------------------------------------------

    async def _heartbeat(
        self,
        job_id: UUID,
        message_id: str,
        owner_token: str,
        ownership_lost: asyncio.Event,
    ) -> None:
        """Keep a live job's pending message from being reclaimed."""
        # Redis key that stores the current state of this job.
        state_key = f"tracerca:rca:job:{job_id}"

        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)

            try:
                # Run the Lua script with 2 keys followed by 4 arguments.
                refreshed = await redis_client.client.eval(
                    _HEARTBEAT_SCRIPT,
                    2,
                    state_key,
                    RCA_JOB_STREAM,
                    RCA_JOB_GROUP,
                    self.consumer_name,
                    message_id,
                    owner_token,
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                # A temporary Redis error: try again on the next tick.
                logger.exception(
                    "Heartbeat failed for RCA job %s", job_id
                )
                continue

            # Anything other than 1 means this worker no longer owns the job.
            if int(refreshed) != 1:
                ownership_lost.set()
                logger.warning(
                    "Worker lost ownership of RCA job %s", job_id
                )
                return

    @staticmethod
    async def _stop_heartbeat(task: asyncio.Task) -> None:
        # Cancel the task and wait until it has actually finished.
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

# -----------------------------------------------------------------------
    # Database persistence helpers
    # -----------------------------------------------------------------------

    @staticmethod
    async def _persist_running(
        job_id: UUID,
        *,
        owner_token: str,
        attempt_count: int,
        incident: IncidentContext,
    ) -> None:
        # Errors are logged only, so the analysis can still proceed.
        try:
            async with AsyncSessionLocal() as db:
                # Skip persistence if the session cannot commit.
                if not hasattr(db, "commit"):
                    return
                await record_rca_job_running(
                    db,
                    job_id=job_id,
                    owner_token=owner_token,
                    attempt_count=attempt_count,
                    incident=incident,
                )
        except Exception:
            logger.exception("Could not persist RUNNING state for RCA job %s", job_id)

    @staticmethod
    async def _persist_completed(
        job_id: UUID,
        *,
        owner_token: str,
        result: dict,
        incident: IncidentContext,
    ) -> None:
        # Unlike the other helpers, errors here are raised to the caller.
        async with AsyncSessionLocal() as db:
            if not hasattr(db, "commit"):
                return
            await record_rca_job_completed(
                db,
                job_id=job_id,
                owner_token=owner_token,
                result=result,
                incident=incident,
            )

    @staticmethod
    async def _persist_retry(
        job_id: UUID,
        *,
        owner_token: str,
        error: str,
    ) -> None:
        # Record that the job will be attempted again.
        try:
            async with AsyncSessionLocal() as db:
                if not hasattr(db, "commit"):
                    return
                await record_rca_job_retry(
                    db,
                    job_id=job_id,
                    owner_token=owner_token,
                    error=error,
                )
        except Exception:
            logger.exception("Could not persist retry state for RCA job %s", job_id)

    @staticmethod
    async def _persist_failed(
        job_id: UUID,
        *,
        error: str,
        owner_token: str | None = None,
        incident: IncidentContext | None = None,
    ) -> None:
        # owner_token and incident are optional because some failures
        # happen before they are available.
        try:
            async with AsyncSessionLocal() as db:
                if not hasattr(db, "commit"):
                    return
                await record_rca_job_failed(
                    db,
                    job_id=job_id,
                    error=error,
                    owner_token=owner_token,
                    incident=incident,
                )
        except Exception:
            logger.exception("Could not persist FAILED state for RCA job %s", job_id)

    # -----------------------------------------------------------------------
    # Message processing
    # -----------------------------------------------------------------------

    async def _process_message(
        self,
        message_id: str,
        fields: dict,
        *,
        allow_reclaim: bool,
    ) -> None:
        """Claim and execute one message, safely completing or retrying it."""
        # Entries without a field dictionary cannot be processed.
        if not isinstance(fields, dict):
            logger.warning("Discarding empty reclaimed stream entry: %s", message_id)
            await acknowledge_job_message(message_id)
            return

        # Extract the job ID and raw JSON payload from the message.
        raw_job_id = fields.get("job_id")
        payload_json = fields.get("payload", "{}")

        # A malformed job ID will never succeed, so discard it.
        try:
            job_id = UUID(str(raw_job_id))
        except (ValueError, TypeError, AttributeError):
            logger.error("Discarding message with invalid job ID: %s", message_id)
            await acknowledge_job_message(message_id)
            return

        # Fresh token that identifies this particular processing attempt.
        owner_token = str(uuid4())

        # --- Claim the job -------------------------------------------------
        try:
            claimed_state = await claim_job(
                job_id,
                owner_token=owner_token,
                allow_reclaim=allow_reclaim,
            )
        except Exception:
            # Leave the message pending so it can be recovered later.
            logger.exception("Could not claim RCA job %s", job_id)
            return

        if claimed_state is None:
            # A terminal duplicate can be acknowledged. Do not acknowledge a
            # job that is still queued or owned by another worker.
            state = await get_job_state(job_id)
            if state and state.get("status") in {"COMPLETED", "FAILED"}:
                await acknowledge_job_message(message_id)
            elif state is None:
                # The Redis state is gone, so mark it failed in the database.
                logger.warning(
                    "Discarding stream message for expired/missing job state: %s",
                    job_id,
                )
                await self._persist_failed(
                    job_id,
                    error="RCA job state expired in Redis before completion.",
                )
                await acknowledge_job_message(message_id)
            return

        # The claim itself may return a FAILED state.
        if claimed_state.get("status") == "FAILED":
            await self._persist_failed(
                job_id,
                error=str(
                    claimed_state.get("error")
                    or "Maximum worker attempts exceeded."
                ),
            )
            await acknowledge_job_message(message_id)
            return

        # Continue only if this attempt truly owns a RUNNING job.
        if (
            claimed_state.get("status") != "RUNNING"
            or claimed_state.get("owner_token") != owner_token
        ):
            return

        # --- Validate the payload ------------------------------------------
        try:
            payload = RCAJobPayload.model_validate_json(payload_json)
            if payload.job_id != job_id:
                raise ValueError("Payload job ID does not match stream message.")
        except Exception:
            # Invalid payloads are failed immediately without retrying.
            logger.warning("Invalid RCA payload for job %s", job_id)
            try:
                updated = await update_owned_job_state(
                    job_id,
                    owner_token=owner_token,
                    status="FAILED",
                    error="Invalid RCA job payload.",
                )
                if updated:
                    await self._persist_failed(
                        job_id,
                        error="Invalid RCA job payload.",
                        owner_token=owner_token,
                    )
                    await acknowledge_job_message(message_id)
            except Exception:
                logger.exception("Could not finalize invalid job %s", job_id)
            return

        # --- Mark as running -----------------------------------------------
        await self._persist_running(
            job_id,
            owner_token=owner_token,
            attempt_count=int(claimed_state.get("attempt_count") or 1),
            incident=payload.incident,
        )

        # --- Start the heartbeat -------------------------------------------
        ownership_lost = asyncio.Event()
        heartbeat_task = asyncio.create_task(
            self._heartbeat(
                job_id, message_id, owner_token, ownership_lost
            )
        )



