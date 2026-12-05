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

