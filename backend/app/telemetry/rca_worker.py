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


