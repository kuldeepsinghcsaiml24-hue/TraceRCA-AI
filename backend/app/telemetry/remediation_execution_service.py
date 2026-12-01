"""Controlled execution service for allowlisted remediation handlers."""

import json
from datetime import datetime, timezone
from typing import Any, Mapping
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.db.remediation_execution import RemediationExecutionRecord

from .remediation_execution_authorization import (
    ALLOWED_STRATEGY_HANDLERS,
    _load_authorization_snapshot,
)
from .remediation_execution_handler_registry import (
    ExecutionHandler,
    ExecutionHandlerNotFoundError,
    get_execution_handler,
)
from .remediation_execution_handlers import ExecutionHandlerContext
from .remediation_policy_config import DEFAULT_REMEDIATION_POLICY
from .remediation_policy_evaluator import evaluate_recommendation_policy
from .remediation_execution_state_machine import (
    ExecutionStatus,
    validate_execution_transition,
)


class ControlledExecutionError(RuntimeError):
    """Raised when controlled execution cannot safely proceed."""


class ControlledExecutionNotFoundError(LookupError):
    """Raised when the requested execution or approval is missing."""


def _require_timezone_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ControlledExecutionError(
            f"{field_name} must be timezone-aware."
        )


def _resolve_handler(
    handler_id: str,
    handler_registry: Mapping[str, ExecutionHandler] | None,
) -> ExecutionHandler:
    """Resolve a handler from the production registry or a test registry."""

    if handler_registry is None:
        try:
            return get_execution_handler(handler_id)
        except ExecutionHandlerNotFoundError as exc:
            raise ControlledExecutionError(
                "The execution handler is not registered."
            ) from exc

    handler = handler_registry.get(handler_id)
    if handler is None:
        raise ControlledExecutionError(
            "The execution handler is not registered."
        )

    return handler


async def execute_authorized_remediation(
    db: AsyncSession,
    *,
    execution_id: UUID,
    now: datetime | None = None,
    handler_registry: Mapping[str, ExecutionHandler] | None = None,
) -> RemediationExecutionRecord:
    """
    Execute one previously authorized remediation through an allowlisted handler.

    The RUNNING state is committed before invoking the handler. No database
    row lock or transaction is held while the handler is running.
    """

    current_time = now or datetime.now(timezone.utc)
    _require_timezone_aware(current_time, "Execution time")

    try:
        # Initial lookup identifies the approval whose row must be locked first.
        initial_result = await db.execute(
            select(RemediationExecutionRecord).where(
                RemediationExecutionRecord.execution_id == execution_id
            )
        )
        initial_execution = initial_result.scalar_one_or_none()

        if initial_execution is None:
            raise ControlledExecutionNotFoundError(
                "Execution record does not exist."
            )

        # Keep the same approval -> execution lock ordering used by authorization.
        approval_result = await db.execute(
            select(RemediationApprovalRequest)
            .where(
                RemediationApprovalRequest.approval_id
                == initial_execution.approval_id
            )
            .with_for_update()
        )
        approval = approval_result.scalar_one_or_none()

        if approval is None:
            raise ControlledExecutionNotFoundError(
                "Linked approval request does not exist."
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
            raise ControlledExecutionNotFoundError(
                "Execution record does not exist."
            )

        if execution.approval_id != approval.approval_id:
            raise ControlledExecutionError(
                "Execution and approval linkage is inconsistent."
            )

        if approval.status != "APPROVED":
            raise ControlledExecutionError(
                "The linked approval is not approved."
            )

        _require_timezone_aware(approval.expires_at, "Approval expiry")

        if approval.expires_at <= current_time:
            raise ControlledExecutionError(
                "The linked approval has expired."
            )

        if approval.execution_authorized is not False:
            raise ControlledExecutionError(
                "The approval execution state is invalid."
            )

        if approval.execution_status != "NOT_EXECUTED":
            raise ControlledExecutionError(
                "The approval is not in its original unexecuted state."
            )

        if execution.status != ExecutionStatus.AUTHORIZED.value:
            raise ControlledExecutionError(
                "Only AUTHORIZED executions can be started."
            )

        if not execution.authorized_by:
            raise ControlledExecutionError(
                "Execution authorization identity is missing."
            )

        if execution.authorized_at is None:
            raise ControlledExecutionError(
                "Execution authorization timestamp is missing."
            )

        _require_timezone_aware(
            execution.authorized_at,
            "Execution authorization timestamp",
        )

        if not execution.authorization_policy_version:
            raise ControlledExecutionError(
                "Execution authorization policy version is missing."
            )

        if execution.authorization_policy_version != approval.policy_version:
            raise ControlledExecutionError(
                "Execution authorization policy does not match the approval."
            )

        if execution.incident_id != approval.incident_id:
            raise ControlledExecutionError(
                "Execution incident does not match approval."
            )

        if execution.recommendation_id != approval.recommendation_id:
            raise ControlledExecutionError(
                "Execution recommendation does not match approval."
            )

        if execution.validation_id != approval.validation_id:
            raise ControlledExecutionError(
                "Execution validation does not match approval."
            )

        recommendation, original_policy_result = _load_authorization_snapshot(
            approval,
            execution,
            DEFAULT_REMEDIATION_POLICY,
        )

        current_policy_result = evaluate_recommendation_policy(
            recommendation=recommendation,
            evidence_status=approval.authorization_evidence["evidence_status"],
            config=DEFAULT_REMEDIATION_POLICY,
        )

        if (
            current_policy_result.decision != "ELIGIBLE_FOR_APPROVAL"
            or current_policy_result.policy_version
            != execution.authorization_policy_version
            or original_policy_result.policy_version
            != execution.authorization_policy_version
        ):
            raise ControlledExecutionError(
                "Current policy no longer permits this remediation."
            )

        expected_handler = ALLOWED_STRATEGY_HANDLERS.get(
            recommendation.strategy_id
        )

        if (
            expected_handler is None
            or execution.handler_id != expected_handler
        ):
            raise ControlledExecutionError(
                "The handler is not allowlisted for this remediation strategy."
            )

        handler = _resolve_handler(execution.handler_id, handler_registry)

        context = ExecutionHandlerContext(
            execution_id=execution.execution_id,
            incident_id=execution.incident_id,
            recommendation_id=execution.recommendation_id,
            service_name=recommendation.service_name,
            idempotency_key=execution.idempotency_key,
            approval_id=execution.approval_id,
            authorized_by=execution.authorized_by,
            authorized_at=execution.authorized_at,
            authorization_policy_version=execution.authorization_policy_version,
        )

        execution.status = validate_execution_transition(
            execution.status,
            ExecutionStatus.RUNNING,
        ).value
        execution.started_at = current_time
        execution.completed_at = None
        execution.result = None
        execution.error_code = None
        execution.error_message = None

        # Commit RUNNING before invoking the handler. A competing worker will
        # now see a non-AUTHORIZED state and cannot invoke the handler again.
        await db.commit()

    except Exception:
        await db.rollback()
        raise

    # Handler invocation deliberately happens outside the database transaction.
    try:
        handler_result: Any = await handler(context)

        if not isinstance(handler_result, dict):
            raise TypeError("Handler result must be a dictionary.")

        # Ensure the result can safely be stored in a JSON database column.
        json.dumps(handler_result, allow_nan=False)

    except Exception:
        try:
            execution.status = validate_execution_transition(
                ExecutionStatus.RUNNING,
                ExecutionStatus.FAILED,
            ).value
            execution.completed_at = datetime.now(timezone.utc)
            execution.result = None
            execution.error_code = "HANDLER_EXECUTION_FAILED"
            execution.error_message = (
                "The remediation handler failed. "
                "No automatic retry was performed."
            )

            await db.commit()
            await db.refresh(execution)
            return execution
        except Exception:
            await db.rollback()
            raise

    try:
        execution.status = validate_execution_transition(
            ExecutionStatus.RUNNING,
            ExecutionStatus.SUCCEEDED,
        ).value
        execution.completed_at = datetime.now(timezone.utc)
        execution.result = handler_result
        execution.error_code = None
        execution.error_message = None

        await db.commit()
        await db.refresh(execution)
        return execution

    except Exception:
        await db.rollback()
        raise



