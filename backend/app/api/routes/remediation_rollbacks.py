
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.database import get_db
from ..dependencies.remediation_auth import (
    require_rollback_principal,
    require_read_principal,
)
from ...db.remediation_rollback import RemediationRollbackRecord
from ...telemetry.remediation_approval_auth import ApprovalPrincipal
from ...telemetry.remediation_rollback_authorization import (
    RollbackAuthorizationError,
    RollbackAuthorizationNotFoundError,
    authorize_rollback_principal,
    authorize_remediation_rollback,
)
from ...telemetry.remediation_rollback_execution_service import (
    ControlledRollbackError,
    ControlledRollbackNotFoundError,
    execute_authorized_rollback,
)
from ...telemetry.remediation_rollback_persistence import (
    DuplicateRollbackError,
    RollbackExecutionNotFoundError,
    RollbackRequestNotEligibleError,
    create_remediation_rollback_request,
)
from ...telemetry.remediation_rollback_schemas import (
    RemediationRollbackRequest,
    RemediationRollbackResponse,
)


router = APIRouter(
    prefix="/remediation/rollbacks",
    tags=["Remediation Rollbacks"],
)



def _require_rollback_permission(principal: ApprovalPrincipal) -> str:
    """Require the dedicated remediation:rollback permission."""
    try:
        return authorize_rollback_principal(principal)
    except RollbackAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The authenticated principal cannot access rollback operations.",
        ) from exc


@router.post(
    "",
    response_model=RemediationRollbackResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_remediation_rollback_api(
    request: RemediationRollbackRequest,
    principal: ApprovalPrincipal = Depends(
        require_rollback_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> RemediationRollbackResponse:
    """Create a PENDING rollback request for an eligible execution."""

    _require_rollback_permission(principal)

    try:
        rollback = await create_remediation_rollback_request(
            db,
            execution_id=request.execution_id,
            principal=principal,
            idempotency_key=request.idempotency_key,
        )
    except RollbackExecutionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Execution or required rollback evidence not found.",
        ) from exc
    except DuplicateRollbackError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A rollback request or idempotency key already exists.",
        ) from exc
    except RollbackRequestNotEligibleError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The execution is not eligible for rollback.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The rollback request is invalid.",
        ) from exc

    return RemediationRollbackResponse.model_validate(rollback)


@router.post(
    "/{rollback_id}/authorize",
    response_model=RemediationRollbackResponse,
)
async def authorize_remediation_rollback_api(
    rollback_id: UUID,
    principal: ApprovalPrincipal = Depends(
        require_rollback_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> RemediationRollbackResponse:
    """Authorize a PENDING rollback using the trusted principal."""

    _require_rollback_permission(principal)

    try:
        rollback = await authorize_remediation_rollback(
            db,
            rollback_id=rollback_id,
            principal=principal,
        )
    except RollbackAuthorizationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rollback or linked evidence record not found.",
        ) from exc
    except RollbackAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rollback authorization requirements were not satisfied.",
        ) from exc

    return RemediationRollbackResponse.model_validate(rollback)


@router.post(
    "/{rollback_id}/execute",
    response_model=RemediationRollbackResponse,
)
async def execute_remediation_rollback_api(
    rollback_id: UUID,
    request: Request,
    principal: ApprovalPrincipal = Depends(
        require_rollback_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> RemediationRollbackResponse:
    """Execute one previously authorized rollback."""

    _require_rollback_permission(principal)

    try:
        handler_registry = getattr(
            request.app.state,
            "rollback_handler_registry",
            {},
        )
        rollback = await execute_authorized_rollback(
            db,
            rollback_id=rollback_id,
            handler_registry=handler_registry,
        )
    except ControlledRollbackNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rollback or linked record not found.",
        ) from exc
    except ControlledRollbackError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The rollback could not safely proceed.",
        ) from exc

    return RemediationRollbackResponse.model_validate(rollback)


@router.get(
    "/{rollback_id}",
    response_model=RemediationRollbackResponse,
)
async def get_remediation_rollback_api(
    rollback_id: UUID,
    principal: ApprovalPrincipal = Depends(
        require_read_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> RemediationRollbackResponse:
    """Retrieve the current rollback lifecycle state."""


    result = await db.execute(
        select(RemediationRollbackRecord).where(
            RemediationRollbackRecord.rollback_id == rollback_id
        )
    )
    rollback = result.scalar_one_or_none()

    if rollback is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rollback record not found.",
        )

    return RemediationRollbackResponse.model_validate(rollback)
