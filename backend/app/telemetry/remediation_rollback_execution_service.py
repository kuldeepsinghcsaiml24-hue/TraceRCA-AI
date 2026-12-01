"""Controlled, allowlisted execution of remediation rollback compensation."""

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Mapping
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.health_verification import HealthVerificationRecord
from backend.app.db.remediation_execution import RemediationExecutionRecord
from backend.app.db.remediation_rollback import RemediationRollbackRecord

from .remediation_execution_authorization import ALLOWED_STRATEGY_HANDLERS
from .remediation_rollback_state_machine import (
    RollbackStatus,
    validate_rollback_transition,
)


class ControlledRollbackError(RuntimeError):
    """Raised when controlled rollback cannot safely proceed."""


class ControlledRollbackNotFoundError(LookupError):
    """Raised when a required rollback record is missing."""


@dataclass(frozen=True, slots=True)
class RollbackHandlerContext:
    """Read-only context supplied to a rollback compensation handler."""

    rollback_id: UUID
    execution_id: UUID
    incident_id: UUID
    verification_id: UUID
    strategy_id: str
    idempotency_key: str
    execution_result: Mapping[str, Any] = field(default_factory=dict)


RollbackHandler = Callable[
    [RollbackHandlerContext],
    Awaitable[dict[str, Any]],
]


async def simulated_service_rollback(
    context: RollbackHandlerContext,
) -> dict[str, Any]:
    """
    Simulate compensation for a service recovery remediation.

    This function does not contact or modify real infrastructure.
    """


    return {
        "mode": "simulation",
        "handler_id": "simulated_service_recovery",
        "operation": "rollback_compensation",
        "outcome": "success",
        "message": (
            "Simulated rollback compensation completed. "
            "No real service or infrastructure was modified."
        ),
        "infrastructure_modified": False,
    }


_ROLLBACK_HANDLER_REGISTRY: Mapping[str, RollbackHandler] = {
    "simulated_service_recovery": simulated_service_rollback,
}


def _require_aware_timestamp(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ControlledRollbackError(
            f"{field_name} must be timezone-aware."
        )


async def execute_authorized_rollback(
    db: AsyncSession,
    *,
    rollback_id: UUID,
    now: datetime | None = None,
    handler_registry: Mapping[str, RollbackHandler] | None = None,
) -> RemediationRollbackRecord:
    """
    Execute one previously authorized rollback.

    RUNNING is committed before handler invocation. The handler runs outside
    the database transaction. No automatic retry is performed.
    """

    current_time = now or datetime.now(timezone.utc)
    _require_aware_timestamp(current_time, "Rollback execution time")

    try:
        initial_result = await db.execute(
            select(RemediationRollbackRecord.execution_id).where(
                RemediationRollbackRecord.rollback_id == rollback_id
            )
        )
        execution_id = initial_result.scalar_one_or_none()

        if execution_id is None:
            raise ControlledRollbackNotFoundError(
                "Rollback record does not exist."
            )

        execution_result = await db.execute(
            select(RemediationExecutionRecord)
            .where(
                RemediationExecutionRecord.execution_id == execution_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        execution = execution_result.scalar_one_or_none()

        if execution is None:
            raise ControlledRollbackNotFoundError(
                "Original remediation execution does not exist."
            )

        rollback_result = await db.execute(
            select(RemediationRollbackRecord)
            .where(
                RemediationRollbackRecord.rollback_id == rollback_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        rollback = rollback_result.scalar_one_or_none()

        if rollback is None:
            raise ControlledRollbackNotFoundError(
                "Rollback record does not exist."
            )

        if rollback.execution_id != execution.execution_id:
            raise ControlledRollbackError(
                "Rollback and execution linkage is inconsistent."
            )

        if rollback.status != RollbackStatus.AUTHORIZED.value:
            raise ControlledRollbackError(
                "Only AUTHORIZED rollback records can be executed."
            )

        if execution.status != "SUCCEEDED":
            raise ControlledRollbackError(
                "Original remediation execution must remain SUCCEEDED."
            )

        if rollback.incident_id != execution.incident_id:
            raise ControlledRollbackError(
                "Rollback incident does not match original execution."
            )

        if not rollback.authorized_by or not rollback.authorized_by.strip():
            raise ControlledRollbackError(
                "Rollback authorization identity is missing."
            )

        if rollback.authorized_at is None:
            raise ControlledRollbackError(
                "Rollback authorization timestamp is missing."
            )

        _require_aware_timestamp(
            rollback.authorized_at,
            "Rollback authorization timestamp",
        )

        if current_time < rollback.authorized_at:
            raise ControlledRollbackError(
                "Execution time cannot precede rollback authorization."
            )

        verification_result = await db.execute(
            select(HealthVerificationRecord)
            .where(
                HealthVerificationRecord.verification_id
                == rollback.verification_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        verification = verification_result.scalar_one_or_none()

        if verification is None:
            raise ControlledRollbackNotFoundError(
                "Linked health verification does not exist."
            )

        if (
            verification.execution_id != execution.execution_id
            or verification.incident_id != execution.incident_id
        ):
            raise ControlledRollbackError(
                "Rollback health verification linkage is inconsistent."
            )

        if verification.status not in {"DEGRADED", "UNHEALTHY"}:
            raise ControlledRollbackError(
                "Current health verification does not permit rollback."
            )

        expected_handler = ALLOWED_STRATEGY_HANDLERS.get(
            rollback.strategy_id
        )

        if (
            expected_handler is None
            or rollback.handler_id != expected_handler
            or execution.handler_id != expected_handler
        ):
            raise ControlledRollbackError(
                "Rollback compensation handler is not allowlisted."
            )

        registry = (
            handler_registry
            if handler_registry is not None
            else _ROLLBACK_HANDLER_REGISTRY
        )
        handler = registry.get(rollback.handler_id)

        if handler is None:
            raise ControlledRollbackError(
                "Rollback compensation handler is not registered."
            )

        context = RollbackHandlerContext(
            rollback_id=rollback.rollback_id,
            execution_id=execution.execution_id,
            incident_id=execution.incident_id,
            verification_id=rollback.verification_id,
            strategy_id=rollback.strategy_id,
            idempotency_key=rollback.idempotency_key,
            execution_result=(
                execution.result if isinstance(execution.result, dict) else {}
            ),
        )

        rollback.status = validate_rollback_transition(
            rollback.status,
            RollbackStatus.RUNNING,
        ).value
        rollback.started_at = current_time
        rollback.completed_at = None
        rollback.result = None
        rollback.error_code = None
        rollback.error_message = None

        # Commit before invoking the handler to prevent duplicate execution.
        await db.commit()

    except Exception:
        await db.rollback()
        raise

    try:
        handler_result: Any = await handler(context)

        if not isinstance(handler_result, dict):
            raise TypeError("Rollback handler result must be a dictionary.")

        json.dumps(handler_result, allow_nan=False)

    except Exception:
        try:
            rollback.status = validate_rollback_transition(
                RollbackStatus.RUNNING,
                RollbackStatus.FAILED,
            ).value
            rollback.completed_at = max(datetime.now(timezone.utc), current_time)
            rollback.result = None
            rollback.error_code = "ROLLBACK_HANDLER_FAILED"
            rollback.error_message = (
                "Rollback compensation handler failed. "
                "No automatic retry was performed."
            )

            await db.commit()
            await db.refresh(rollback)
            return rollback

        except Exception:
            await db.rollback()
            raise

    try:
        rollback.status = validate_rollback_transition(
            RollbackStatus.RUNNING,
            RollbackStatus.SUCCEEDED,
        ).value
        rollback.completed_at = max(datetime.now(timezone.utc), current_time)
        rollback.result = handler_result
        rollback.error_code = None
        rollback.error_message = None

        await db.commit()
        await db.refresh(rollback)
        return rollback

    except Exception:
        await db.rollback()
        raise

