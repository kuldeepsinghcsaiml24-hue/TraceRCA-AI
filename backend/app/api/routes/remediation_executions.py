
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.database import get_db
from ..dependencies.remediation_auth import (
    require_execution_principal,
    require_read_principal,
)
from ...db.remediation_approval import RemediationApprovalRequest
from ...telemetry.remediation_approval_auth import (
    ApprovalPrincipal,
    ExecutionAuthorizationError,
    authorize_execution,
)
from ...telemetry.remediation_execution_authorization import (
    ALLOWED_STRATEGY_HANDLERS,
    ExecutionAuthorizationGateError,
    ExecutionAuthorizationNotFoundError,
    authorize_remediation_execution,
)
from ...telemetry.remediation_execution_persistence import (
    DuplicateExecutionError,
    ExecutionApprovalNotEligibleError,
    ExecutionRecordNotFoundError,
    create_execution_record,
    get_execution_record,
)
from ...telemetry.remediation_execution_schemas import (
    RemediationExecutionRequest,
    RemediationExecutionResponse,
)
from ...telemetry.remediation_execution_service import (
    ControlledExecutionError,
    ControlledExecutionNotFoundError,
    execute_authorized_remediation,
)
from ...telemetry.remediation_models import RemediationRecommendation


router = APIRouter(
    prefix="/remediation/executions",
    tags=["Remediation Executions"],
)



@router.post(
    "",
    response_model=RemediationExecutionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_remediation_execution(
    request: RemediationExecutionRequest,
    principal: ApprovalPrincipal = Depends(
        require_execution_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> RemediationExecutionResponse:
    """Create a PENDING execution record for an approved remediation."""

    try:
        requested_by = authorize_execution(principal)
    except ExecutionAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The authenticated principal cannot request execution.",
        ) from exc

    result = await db.execute(
        select(RemediationApprovalRequest).where(
            RemediationApprovalRequest.approval_id == request.approval_id
        )
    )
    approval = result.scalar_one_or_none()

    if approval is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approval request not found.",
        )

    snapshot = approval.authorization_evidence

    if not isinstance(snapshot, dict) or snapshot.get("snapshot_version") != 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approval authorization evidence is invalid.",
        )

    try:
        recommendation = RemediationRecommendation.model_validate(
            snapshot["recommendation"]
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approval recommendation evidence is invalid.",
        ) from exc

    if recommendation.recommendation_id != approval.recommendation_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approval recommendation evidence does not match.",
        )

    handler_id = ALLOWED_STRATEGY_HANDLERS.get(
        recommendation.strategy_id
    )

    if handler_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No allowlisted handler exists for this strategy.",
        )

    try:
        execution = await create_execution_record(
            db,
            approval_id=request.approval_id,
            handler_id=handler_id,
            idempotency_key=request.idempotency_key,
            requested_by=requested_by,
        )
    except DuplicateExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An execution record or idempotency key already exists.",
        ) from exc
    except ExecutionApprovalNotEligibleError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The approval is not eligible for execution.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The execution request is invalid.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The execution record could not be created.",
        ) from exc

    return RemediationExecutionResponse.model_validate(execution)


@router.post(
    "/{execution_id}/authorize",
    response_model=RemediationExecutionResponse,
)
async def authorize_remediation_execution_api(
    execution_id: UUID,
    principal: ApprovalPrincipal = Depends(
        require_execution_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> RemediationExecutionResponse:
    """Authorize a PENDING execution using the trusted principal."""

    try:
        execution = await authorize_remediation_execution(
            db,
            execution_id=execution_id,
            principal=principal,
        )
    except ExecutionAuthorizationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Execution or linked approval record not found.",
        ) from exc
    except ExecutionAuthorizationGateError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Execution authorization requirements were not satisfied.",
        ) from exc
    except ExecutionAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The authenticated principal cannot authorize execution.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Execution authorization failed.",
        ) from exc

    return RemediationExecutionResponse.model_validate(execution)


@router.post(
    "/{execution_id}/execute",
    response_model=RemediationExecutionResponse,
)
async def execute_remediation_api(
    request: Request,
    execution_id: UUID,
    principal: ApprovalPrincipal = Depends(
        require_execution_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> RemediationExecutionResponse:
    """Execute one previously authorized remediation."""

    try:
        authorize_execution(principal)
    except ExecutionAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The authenticated principal cannot execute remediation.",
        ) from exc

    try:
        handler_registry = getattr(
            request.app.state,
            "execution_handler_registry",
            {},
        )
        execution = await execute_authorized_remediation(
            db,
            execution_id=execution_id,
            handler_registry=handler_registry,
        )
    except ControlledExecutionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Execution or linked approval record not found.",
        ) from exc
    except ControlledExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The execution could not safely proceed.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Remediation execution failed.",
        ) from exc

    return RemediationExecutionResponse.model_validate(execution)


@router.get(
    "/{execution_id}",
    response_model=RemediationExecutionResponse,
)
async def get_remediation_execution(
    execution_id: UUID,
    principal: ApprovalPrincipal = Depends(
        require_read_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> RemediationExecutionResponse:
    """Retrieve the current execution lifecycle state."""

    try:
        execution = await get_execution_record(
            db,
            execution_id=execution_id,
        )
    except ExecutionRecordNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Execution record not found.",
        ) from exc

    return RemediationExecutionResponse.model_validate(execution)

