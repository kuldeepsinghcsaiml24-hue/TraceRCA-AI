from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.db.remediation_execution import RemediationExecutionRecord


class ExecutionApprovalNotEligibleError(PermissionError):
    """The approval is not eligible for execution record creation."""


class DuplicateExecutionError(ValueError):
    """An execution record or idempotency key already exists."""


class ExecutionRecordNotFoundError(LookupError):
    """The requested execution record does not exist."""


async def create_execution_record(
    db: AsyncSession,
    *,
    approval_id: UUID,
    handler_id: str,
    idempotency_key: str,
    requested_by: str,
    now: datetime | None = None,
) -> RemediationExecutionRecord:
    """
    Create a PENDING execution record for an approved, unexpired request.

    This function does not authorize or execute remediation.
    Approval eligibility is checked under a database row lock.
    """

    current_time = now or datetime.now(timezone.utc)

    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("Execution time must be timezone-aware.")

    if not handler_id or not handler_id.strip():
        raise ValueError("Handler ID must not be empty.")

    if len(handler_id) > 100:
        raise ValueError("Handler ID must not exceed 100 characters.")

    if not idempotency_key or not idempotency_key.strip():
        raise ValueError("Idempotency key must not be empty.")

    if len(idempotency_key) > 128:
        raise ValueError("Idempotency key must not exceed 128 characters.")

    if not requested_by or not requested_by.strip():
        raise ValueError("Requester identity must not be empty.")

    if len(requested_by) > 255:
        raise ValueError("Requester identity must not exceed 255 characters.")

    try:
        result = await db.execute(
            select(RemediationApprovalRequest)
            .where(
                RemediationApprovalRequest.approval_id == approval_id
            )
            .with_for_update()
        )

        approval = result.scalar_one_or_none()

        if approval is None:
            raise ExecutionApprovalNotEligibleError(
                "The approval request does not exist."
            )

        if approval.status != "APPROVED":
            raise ExecutionApprovalNotEligibleError(
                "Only approved requests can receive execution records."
            )

        if approval.expires_at.tzinfo is None:
            raise ExecutionApprovalNotEligibleError(
                "Approval expiry timestamp is not timezone-aware."
            )

        if approval.expires_at <= current_time:
            raise ExecutionApprovalNotEligibleError(
                "The approval request has expired."
            )

        if approval.execution_authorized is not False:
            raise ExecutionApprovalNotEligibleError(
                "Approval execution authorization state is invalid."
            )

        if approval.execution_status != "NOT_EXECUTED":
            raise ExecutionApprovalNotEligibleError(
                "Approval execution status is not NOT_EXECUTED."
            )

        execution = RemediationExecutionRecord(
            approval_id=approval.approval_id,
            incident_id=approval.incident_id,
            recommendation_id=approval.recommendation_id,
            validation_id=approval.validation_id,
            handler_id=handler_id.strip(),
            status="PENDING",
            idempotency_key=idempotency_key.strip(),
            requested_at=current_time,
            requested_by=requested_by.strip(),
        )

        db.add(execution)
        await db.commit()
        await db.refresh(execution)

        return execution

    except IntegrityError as exc:
        await db.rollback()

        constraint_name = None
        current_exception = exc.orig

        while current_exception is not None:
            constraint_name = getattr(
                current_exception,
                "constraint_name",
                None,
            )

            if constraint_name:
                break

            diagnostic = getattr(current_exception, "diag", None)
            constraint_name = getattr(
                diagnostic,
                "constraint_name",
                None,
            )

            if constraint_name:
                break

            current_exception = (
                current_exception.__cause__
                or current_exception.__context__
            )

        if constraint_name in {
            "uq_execution_approval",
            "uq_execution_idempotency_key",
        }:
            raise DuplicateExecutionError(
                "An execution record or idempotency key already exists."
            ) from exc

        raise

    except Exception:
        await db.rollback()
        raise


async def get_execution_record(
    db: AsyncSession,
    *,
    execution_id: UUID,
) -> RemediationExecutionRecord:
    """Retrieve an execution record by its identifier."""

    result = await db.execute(
        select(RemediationExecutionRecord).where(
            RemediationExecutionRecord.execution_id == execution_id
        )
    )

    execution = result.scalar_one_or_none()

    if execution is None:
        raise ExecutionRecordNotFoundError(
            f"Execution record not found: {execution_id}"
        )

    return execution

