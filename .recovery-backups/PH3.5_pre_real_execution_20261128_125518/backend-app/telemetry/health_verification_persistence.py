from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.health_verification import HealthVerificationRecord
from backend.app.db.remediation_approval import RemediationApprovalRequest
from backend.app.db.remediation_execution import RemediationExecutionRecord

from .health_comparison_schemas import HealthComparisonResult
from .remediation_execution_authorization import _load_authorization_snapshot
from .remediation_policy_config import DEFAULT_REMEDIATION_POLICY


class HealthVerificationPersistenceError(ValueError):
    """Health verification could not be persisted."""


class ExecutionNotEligibleForVerificationError(PermissionError):
    """The execution is not eligible for health verification persistence."""


class DuplicateHealthVerificationError(ValueError):
    """A different verification result already exists for this execution."""


class HealthVerificationRecordNotFoundError(LookupError):
    """The requested health verification record does not exist."""


def _same_persisted_result(
    existing: HealthVerificationRecord,
    result: HealthComparisonResult,
) -> bool:
    """Check whether an existing record is an exact retry of this result."""

    payload = result.model_dump(mode="json")

    return (
        existing.verification_id == result.verification_id
        and existing.execution_id == result.execution_id
        and existing.incident_id == result.incident_id
        and existing.service_name == result.service_name
        and existing.status == result.status
        and existing.evidence_status == result.evidence_status
        and existing.baseline == payload["baseline"]
        and existing.post_remediation == payload["post_remediation"]
        and existing.primary_comparisons == payload["primary_comparisons"]
        and existing.metric_comparisons == payload["metric_comparisons"]
        and existing.findings == payload["findings"]
        and existing.evaluated_at == result.evaluated_at
    )


async def persist_health_verification(
    db: AsyncSession,
    *,
    result: HealthComparisonResult,
) -> HealthVerificationRecord:
    """
    Persist a completed health comparison for a successful execution.

    The execution and approval records are read-only here.
    One verification is allowed per execution.
    An identical retry returns the existing record.
    """

    if result.evaluated_at.tzinfo is None or result.evaluated_at.utcoffset() is None:
        raise HealthVerificationPersistenceError(
            "Verification evaluated_at must be timezone-aware."
        )

    try:
        execution_result = await db.execute(
            select(RemediationExecutionRecord)
            .where(
                RemediationExecutionRecord.execution_id == result.execution_id
            )
            .with_for_update()
        )
        execution = execution_result.scalar_one_or_none()

        if execution is None:
            raise ExecutionNotEligibleForVerificationError(
                "The linked execution record does not exist."
            )

        if execution.status != "SUCCEEDED":
            raise ExecutionNotEligibleForVerificationError(
                "Health verification persistence requires a SUCCEEDED execution."
            )

        if execution.completed_at is None:
            raise ExecutionNotEligibleForVerificationError(
                "The successful execution has no completed_at timestamp."
            )

        if (
            execution.completed_at.tzinfo is None
            or execution.completed_at.utcoffset() is None
        ):
            raise ExecutionNotEligibleForVerificationError(
                "Execution completed_at must be timezone-aware."
            )

        if execution.incident_id != result.incident_id:
            raise ExecutionNotEligibleForVerificationError(
                "Execution and verification incident linkage is inconsistent."
            )

        approval_result = await db.execute(
            select(RemediationApprovalRequest).where(
                RemediationApprovalRequest.approval_id == execution.approval_id
            )
        )
        approval = approval_result.scalar_one_or_none()

        if approval is None:
            raise ExecutionNotEligibleForVerificationError(
                "The linked approval request does not exist."
            )

        if (
            execution.incident_id != approval.incident_id
            or execution.recommendation_id != approval.recommendation_id
            or execution.validation_id != approval.validation_id
        ):
            raise ExecutionNotEligibleForVerificationError(
                "Execution and approval linkage is inconsistent."
            )

        try:
            recommendation, _ = _load_authorization_snapshot(
                approval,
                execution,
                DEFAULT_REMEDIATION_POLICY,
            )
        except Exception as exc:
            raise ExecutionNotEligibleForVerificationError(
                "The execution authorization snapshot is invalid."
            ) from exc

        if recommendation.service_name != result.service_name:
            raise ExecutionNotEligibleForVerificationError(
                "Verification service does not match the authorized target service."
            )

        existing_result = await db.execute(
            select(HealthVerificationRecord)
            .where(
                HealthVerificationRecord.execution_id == result.execution_id
            )
        )
        existing = existing_result.scalar_one_or_none()

        if existing is not None:
            if _same_persisted_result(existing, result):
                await db.commit()
                await db.refresh(existing)
                return existing

            raise DuplicateHealthVerificationError(
                "A different health verification already exists for this execution."
            )

        payload = result.model_dump(mode="json")

        record = HealthVerificationRecord(
            verification_id=result.verification_id,
            execution_id=result.execution_id,
            incident_id=result.incident_id,
            service_name=result.service_name,
            status=result.status,
            evidence_status=result.evidence_status,
            baseline=payload["baseline"],
            post_remediation=payload["post_remediation"],
            primary_comparisons=payload["primary_comparisons"],
            metric_comparisons=payload["metric_comparisons"],
            findings=payload["findings"],
            evaluated_at=result.evaluated_at.astimezone(timezone.utc),
        )

        db.add(record)
        await db.commit()
        await db.refresh(record)

        return record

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

        if constraint_name == "uq_health_verification_execution":
            raise DuplicateHealthVerificationError(
                "A health verification already exists for this execution."
            ) from exc

        raise

    except Exception:
        await db.rollback()
        raise


async def get_health_verification(
    db: AsyncSession,
    *,
    verification_id: UUID,
) -> HealthVerificationRecord:
    """Retrieve a persisted health verification by its identifier."""

    query_result = await db.execute(
        select(HealthVerificationRecord).where(
            HealthVerificationRecord.verification_id == verification_id
        )
    )

    record = query_result.scalar_one_or_none()

    if record is None:
        raise HealthVerificationRecordNotFoundError(
            f"Health verification record not found: {verification_id}"
        )

    return record

