"""Persistence for controlled remediation rollback requests."""

import re
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.health_verification import HealthVerificationRecord
from backend.app.db.remediation_execution import RemediationExecutionRecord
from backend.app.db.remediation_rollback import RemediationRollbackRecord

from .remediation_approval_auth import ApprovalPrincipal
from .remediation_rollback_authorization import (
    authorize_rollback_principal,
)
from .remediation_rollback_eligibility import (
    RollbackEligibilityError,
    RollbackEligibilityRecordNotFoundError,
    assess_rollback_eligibility,
)


class RollbackRequestNotEligibleError(PermissionError):
    """Raised when an execution cannot receive a rollback request."""


class DuplicateRollbackError(ValueError):
    """Raised when a rollback already exists or its key is duplicated."""


class RollbackExecutionNotFoundError(LookupError):
    """Raised when the original execution does not exist."""


async def create_remediation_rollback_request(
    db: AsyncSession,
    *,
    execution_id: UUID,
    principal: ApprovalPrincipal | None,
    idempotency_key: str,
    now: datetime | None = None,
) -> RemediationRollbackRecord:
    """
    Create one PENDING rollback request.

    The requester must be a trusted principal with remediation:rollback.
    This function does not authorize or execute the rollback.
    """

    requested_by = authorize_rollback_principal(principal)
    current_time = now or datetime.now(timezone.utc)

    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("Rollback request time must be timezone-aware.")

    if not isinstance(idempotency_key, str) or not re.fullmatch(
        r"[A-Za-z0-9._:-]{16,128}",
        idempotency_key,
    ):
        raise ValueError(
            "Idempotency key must contain 16-128 permitted characters."
        )

    if len(requested_by) > 255:
        raise ValueError("Requester identity must not exceed 255 characters.")

    try:
        # Lock the original execution first. Authorization uses the same
        # execution-first lock order.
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
            raise RollbackExecutionNotFoundError(
                "Original remediation execution does not exist."
            )

        # The execution lock serializes rollback creation for this execution.
        existing_rollback_result = await db.execute(
            select(RemediationRollbackRecord.rollback_id)
            .where(
                RemediationRollbackRecord.execution_id == execution_id
            )
            .limit(1)
        )

        if existing_rollback_result.scalar_one_or_none() is not None:
            raise DuplicateRollbackError(
                "A rollback request already exists for this execution."
            )

        # Check eligibility while holding the execution lock.
        try:
            assessment = await assess_rollback_eligibility(
                db,
                execution_id=execution_id,
            )
        except RollbackEligibilityRecordNotFoundError as exc:
            raise RollbackExecutionNotFoundError(
                "Required rollback evidence was not found."
            ) from exc
        except RollbackEligibilityError as exc:
            raise RollbackRequestNotEligibleError(
                "Rollback eligibility evidence is inconsistent."
            ) from exc

        if not assessment.eligible:
            raise RollbackRequestNotEligibleError(assessment.reason)

        # Lock the health verification before creating the request.
        verification_result = await db.execute(
            select(HealthVerificationRecord)
            .where(
                HealthVerificationRecord.verification_id
                == assessment.verification_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        verification = verification_result.scalar_one_or_none()

        if verification is None:
            raise RollbackRequestNotEligibleError(
                "Persisted health verification no longer exists."
            )

        # Recheck eligibility after acquiring the verification lock.
        assessment = await assess_rollback_eligibility(
            db,
            execution_id=execution_id,
        )

        if not assessment.eligible:
            raise RollbackRequestNotEligibleError(assessment.reason)

        rollback = RemediationRollbackRecord(
            execution_id=assessment.execution_id,
            verification_id=assessment.verification_id,
            incident_id=assessment.incident_id,
            strategy_id=assessment.strategy_id,
            handler_id=assessment.handler_id,
            status="PENDING",
            idempotency_key=idempotency_key,
            requested_at=current_time,
            requested_by=requested_by,
        )

        db.add(rollback)
        await db.commit()
        await db.refresh(rollback)

        return rollback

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
            "uq_rollback_execution",
            "uq_rollback_idempotency_key",
        }:
            raise DuplicateRollbackError(
                "A rollback request or idempotency key already exists."
            ) from exc

        raise

    except Exception:
        await db.rollback()
        raise

