"""Fail-closed authorization gate for controlled remediation rollback."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.health_verification import HealthVerificationRecord
from backend.app.db.remediation_execution import RemediationExecutionRecord
from backend.app.db.remediation_rollback import RemediationRollbackRecord

from .remediation_approval_auth import (
    ApprovalPrincipal,
    _validate_principal,
)
from .remediation_execution_authorization import ALLOWED_STRATEGY_HANDLERS
from .remediation_rollback_eligibility import (
    RollbackEligibilityError,
    RollbackEligibilityRecordNotFoundError,
    assess_rollback_eligibility,
)
from .remediation_rollback_state_machine import (
    RollbackStatus,
    validate_rollback_transition,
)


ROLLBACK_PERMISSION = "remediation:rollback"


class RollbackAuthorizationError(PermissionError):
    """Raised whenever rollback authorization fails."""


class RollbackAuthorizationNotFoundError(LookupError):
    """Raised when the requested rollback or linked record is missing."""


def authorize_rollback_principal(
    principal: ApprovalPrincipal | None,
) -> str:
    """Validate a trusted principal with the dedicated rollback permission."""

    return _validate_principal(
        principal,
        ROLLBACK_PERMISSION,
        RollbackAuthorizationError,
        "rollback authorizer",
    )


def _require_aware_timestamp(
    value: datetime,
    field_name: str,
) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise RollbackAuthorizationError(
            f"{field_name} must be timezone-aware."
        )


async def authorize_remediation_rollback(
    db: AsyncSession,
    *,
    rollback_id: UUID,
    principal: ApprovalPrincipal | None,
    now: datetime | None = None,
) -> RemediationRollbackRecord:
    """
    Authorize one existing PENDING rollback record.

    This function only authorizes rollback. It never invokes a compensation
    handler or modifies external infrastructure.
    """

    authorized_subject = authorize_rollback_principal(principal)
    current_time = now or datetime.now(timezone.utc)
    _require_aware_timestamp(current_time, "Rollback authorization time")

    try:
        # Initial lookup identifies the execution for consistent lock ordering.
        initial_lookup = await db.execute(
            select(RemediationRollbackRecord.execution_id).where(
                RemediationRollbackRecord.rollback_id == rollback_id
            )
        )
        initial_execution_id = initial_lookup.scalar_one_or_none()

        if initial_execution_id is None:
            raise RollbackAuthorizationNotFoundError(
                "Rollback record does not exist."
            )

        # Lock original execution before rollback to serialize authorization
        # against operations on the same remediation execution.
        execution_lookup = await db.execute(
            select(RemediationExecutionRecord)
            .where(
                RemediationExecutionRecord.execution_id
                == initial_execution_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        execution = execution_lookup.scalar_one_or_none()

        if execution is None:
            raise RollbackAuthorizationNotFoundError(
                "Original remediation execution does not exist."
            )

        rollback_lookup = await db.execute(
            select(RemediationRollbackRecord)
            .where(
                RemediationRollbackRecord.rollback_id == rollback_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        rollback = rollback_lookup.scalar_one_or_none()

        if rollback is None:
            raise RollbackAuthorizationNotFoundError(
                "Rollback record does not exist."
            )

        if rollback.execution_id != execution.execution_id:
            raise RollbackAuthorizationError(
                "Rollback and execution linkage is inconsistent."
            )

        if rollback.status != RollbackStatus.PENDING.value:
            raise RollbackAuthorizationError(
                "Only PENDING rollback records can be authorized."
            )

        if execution.status != "SUCCEEDED":
            raise RollbackAuthorizationError(
                "Original remediation execution must remain SUCCEEDED."
            )

        if rollback.incident_id != execution.incident_id:
            raise RollbackAuthorizationError(
                "Rollback incident does not match original execution."
            )

        verification_lookup = await db.execute(
            select(HealthVerificationRecord)
            .where(
                HealthVerificationRecord.verification_id
                == rollback.verification_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        verification = verification_lookup.scalar_one_or_none()

        if verification is None:
            raise RollbackAuthorizationNotFoundError(
                "Linked health verification does not exist."
            )

        if (
            verification.execution_id != execution.execution_id
            or verification.incident_id != execution.incident_id
        ):
            raise RollbackAuthorizationError(
                "Rollback and health verification linkage is inconsistent."
            )

        if verification.status not in {"DEGRADED", "UNHEALTHY"}:
            raise RollbackAuthorizationError(
                "Current health verification no longer permits rollback."
            )

        try:
            assessment = await assess_rollback_eligibility(
                db,
                execution_id=execution.execution_id,
                exclude_rollback_id=rollback.rollback_id,
            )
        except RollbackEligibilityRecordNotFoundError as exc:
            raise RollbackAuthorizationNotFoundError(
                "Required rollback eligibility evidence was not found."
            ) from exc
        except RollbackEligibilityError as exc:
            raise RollbackAuthorizationError(
                "Rollback eligibility evidence is inconsistent."
            ) from exc

        if not assessment.eligible:
            raise RollbackAuthorizationError(
                f"Rollback eligibility revalidation failed: {assessment.reason}"
            )

        if (
            assessment.verification_id != rollback.verification_id
            or assessment.incident_id != rollback.incident_id
            or assessment.strategy_id != rollback.strategy_id
            or assessment.handler_id != rollback.handler_id
        ):
            raise RollbackAuthorizationError(
                "Rollback record does not match current eligibility evidence."
            )

        expected_handler = ALLOWED_STRATEGY_HANDLERS.get(
            rollback.strategy_id
        )

        if expected_handler is None or rollback.handler_id != expected_handler:
            raise RollbackAuthorizationError(
                "Rollback compensation handler is not allowlisted."
            )

        if (
            rollback.requested_at is None
            or rollback.requested_by is None
            or not rollback.requested_by.strip()
        ):
            raise RollbackAuthorizationError(
                "Rollback request audit evidence is incomplete."
            )

        _require_aware_timestamp(
            rollback.requested_at,
            "Rollback request timestamp",
        )

        if current_time < rollback.requested_at:
            raise RollbackAuthorizationError(
                "Rollback authorization time cannot precede its request time."
            )

        target_status = validate_rollback_transition(
            rollback.status,
            RollbackStatus.AUTHORIZED,
        )

        rollback.status = target_status.value
        rollback.authorized_by = authorized_subject
        rollback.authorized_at = current_time

        await db.commit()
        await db.refresh(rollback)

        return rollback

    except Exception:
        await db.rollback()
        raise

