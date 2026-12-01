from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.database import get_db
from ..dependencies.remediation_auth import (
    require_execution_principal,
    require_read_principal,
)
from ...db.remediation_execution import RemediationExecutionRecord
from ...telemetry.health_baseline_collector import (
    BaselineCollectionError,
    collect_baseline_health_evidence,
)
from ...telemetry.health_post_remediation_collector import (
    PostRemediationCollectionError,
    collect_post_remediation_health_evidence,
)
from ...telemetry.health_comparison import compare_health_evidence
from ...telemetry.health_comparison_schemas import HealthComparisonResult
from ...telemetry.health_verification_schemas import HealthVerificationRequest
from ...telemetry.health_verification_persistence import (
    DuplicateHealthVerificationError,
    ExecutionNotEligibleForVerificationError,
    HealthVerificationRecordNotFoundError,
    HealthVerificationPersistenceError,
    get_health_verification,
    persist_health_verification,
)
from ...telemetry.remediation_approval_auth import (
    ApprovalPrincipal,
    ExecutionAuthorizationError,
    authorize_execution,
)


router = APIRouter(
    prefix="/remediation/health-verifications",
    tags=["Remediation Health Verification"],
)



def _require_execution_permission(principal: ApprovalPrincipal) -> None:
    try:
        authorize_execution(principal)
    except ExecutionAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The authenticated principal cannot access remediation health verification.",
        ) from exc


@router.post(
    "",
    response_model=HealthComparisonResult,
    status_code=status.HTTP_201_CREATED,
)
async def create_health_verification(
    request: HealthVerificationRequest,
    principal: ApprovalPrincipal = Depends(require_execution_principal),
    db: AsyncSession = Depends(get_db),
) -> HealthComparisonResult:
    """Collect, compare, and persist post-remediation health evidence."""

    _require_execution_permission(principal)

    execution_result = await db.execute(
        select(RemediationExecutionRecord).where(
            RemediationExecutionRecord.execution_id == request.execution_id
        )
    )
    execution = execution_result.scalar_one_or_none()

    if execution is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Execution record not found.",
        )

    if execution.status != "SUCCEEDED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Health verification requires a successfully completed execution.",
        )

    try:
        baseline = await collect_baseline_health_evidence(
            db,
            execution_id=request.execution_id,
        )
    except BaselineCollectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Baseline health evidence could not be collected.",
        ) from exc

    try:
        post_remediation = await collect_post_remediation_health_evidence(
            db,
            execution_id=request.execution_id,
        )
    except PostRemediationCollectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Post-remediation evidence is not ready or could not be collected.",
        ) from exc

    try:
        comparison = compare_health_evidence(
            baseline,
            post_remediation,
            execution_id=request.execution_id,
            incident_id=execution.incident_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Health evidence could not be compared safely.",
        ) from exc

    try:
        await persist_health_verification(
            db,
            result=comparison,
        )
    except DuplicateHealthVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A health verification already exists for this execution.",
        ) from exc
    except ExecutionNotEligibleForVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The execution is not eligible for health verification.",
        ) from exc
    except HealthVerificationPersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The health verification result could not be persisted.",
        ) from exc

    return comparison


@router.get(
    "/{verification_id}",
    response_model=HealthComparisonResult,
)
async def get_health_verification_api(
    verification_id: UUID,
    _principal: ApprovalPrincipal = Depends(require_read_principal),
    db: AsyncSession = Depends(get_db),
) -> HealthComparisonResult:
    """Retrieve a persisted health verification result."""


    try:
        record = await get_health_verification(
            db,
            verification_id=verification_id,
        )
    except HealthVerificationRecordNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Health verification record not found.",
        ) from exc

    return HealthComparisonResult(
        verification_id=record.verification_id,
        execution_id=record.execution_id,
        incident_id=record.incident_id,
        service_name=record.service_name,
        status=record.status,
        evidence_status=record.evidence_status,
        baseline=record.baseline,
        post_remediation=record.post_remediation,
        primary_comparisons=record.primary_comparisons,
        metric_comparisons=record.metric_comparisons,
        findings=record.findings,
        evaluated_at=record.evaluated_at,
    )
