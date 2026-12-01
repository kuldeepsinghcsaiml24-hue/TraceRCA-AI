from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.database import get_db
from ..dependencies.remediation_auth import (
    require_approval_principal,
    require_read_principal,
)
from ...db.remediation_approval import RemediationApprovalRequest
from ...telemetry.incident import IncidentContext
from ...telemetry.rca_execution_service import execute_rca_analysis
from ...telemetry.remediation_approval_auth import (
    ApprovalAuthorizationError,
    ApprovalPrincipal,
)
from ...telemetry.remediation_approval_integration import (
    create_eligible_approval_requests,
)
from ...telemetry.remediation_approval_persistence import (
    ApprovalRequestNotFoundError,
    DuplicateApprovalRequestError,
    decide_approval_request,
)
from ...telemetry.remediation_approval_schemas import (
    RemediationApprovalDecision,
    RemediationApprovalResponse,
)
from ...telemetry.remediation_approval_state_machine import ApprovalAction


router = APIRouter(
    prefix="/remediation/approvals",
    tags=["Remediation Approvals"],
)


class ApprovalRequestCreate(BaseModel):
    """Input for creating approval requests from a server-generated RCA result."""

    incident: IncidentContext
    expires_in_minutes: int = Field(default=30, ge=1, le=10080)



@router.post(
    "",
    response_model=list[RemediationApprovalResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_approval_requests(
    request: ApprovalRequestCreate,
    _principal: ApprovalPrincipal = Depends(require_approval_principal),
    db: AsyncSession = Depends(get_db),
) -> list[RemediationApprovalResponse]:
    """Run RCA on the server and create only policy-eligible approval requests."""
    try:
        rca_response = await execute_rca_analysis(
            db=db,
            incident=request.incident,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Root cause analysis failed while preparing approval requests.",
        ) from exc

    try:
        return await create_eligible_approval_requests(
            db=db,
            rca_response=rca_response,
            expires_in_minutes=request.expires_in_minutes,
        )
    except DuplicateApprovalRequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An approval request already exists for this recommendation.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The RCA result is not valid for approval request creation.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Approval requests could not be created.",
        ) from exc


@router.get(
    "/{approval_id}",
    response_model=RemediationApprovalResponse,
)
async def get_approval_request(
    approval_id: UUID,
    _principal: ApprovalPrincipal = Depends(require_read_principal),
    db: AsyncSession = Depends(get_db),
) -> RemediationApprovalResponse:
    """Retrieve one approval request."""
    result = await db.execute(
        select(RemediationApprovalRequest).where(
    RemediationApprovalRequest.approval_id == approval_id
)
    )
    approval = result.scalar_one_or_none()

    if approval is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approval request not found.",
        )

    return RemediationApprovalResponse.model_validate(approval)


@router.post(
    "/{approval_id}/decision",
    response_model=RemediationApprovalResponse,
)
async def decide_approval(
    approval_id: UUID,
    request: RemediationApprovalDecision,
    principal: ApprovalPrincipal = Depends(require_approval_principal),
    db: AsyncSession = Depends(get_db),
) -> RemediationApprovalResponse:
    """Record an authenticated human approval or rejection decision."""
    action = (
        ApprovalAction.APPROVE
        if request.decision == "APPROVED"
        else ApprovalAction.REJECT
    )

    try:
        approval = await decide_approval_request(
            db,
            approval_id=approval_id,
            action=action,
            principal=principal,
            reason=request.reason,
        )
    except ApprovalRequestNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approval request not found.",
        ) from exc
    except ApprovalAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The authenticated principal is not permitted to decide approvals.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The approval request cannot accept this decision.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The approval decision could not be recorded.",
        ) from exc

    return RemediationApprovalResponse.model_validate(approval)
