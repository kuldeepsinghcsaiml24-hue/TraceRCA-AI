from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.telemetry.rca_api_schemas import RCAAnalysisResponse
from backend.app.telemetry.remediation_approval_persistence import (
    create_approval_request,
)
from backend.app.telemetry.remediation_approval_schemas import (
    RemediationApprovalResponse,
)


DEFAULT_APPROVAL_EXPIRY_MINUTES = 30


def build_authorization_evidence_snapshot(
    *,
    incident_id,
    evidence_status,
    recommendation,
    policy_result,
    validation_status,
) -> dict:
    """Build a server-generated evidence snapshot for execution authorization."""

    if recommendation.recommendation_id != policy_result.recommendation_id:
        raise ValueError("Recommendation and policy result mismatch")

    if recommendation.candidate_id != policy_result.candidate_id:
        raise ValueError("Recommendation and policy candidate mismatch")

    if policy_result.decision != "ELIGIBLE_FOR_APPROVAL":
        raise ValueError("Only eligible policy results can be snapshotted")

    if policy_result.execution_authorized is not False:
        raise ValueError("Unsafe execution authorization in policy result")

    if policy_result.execution_status != "NOT_EXECUTED":
        raise ValueError("Policy result contains an unsafe execution status")

    if policy_result.human_approval_required is not True:
        raise ValueError("Human approval must be required")

    if recommendation.execution_status != "NOT_EXECUTED":
        raise ValueError("Recommendation has an unsafe execution status")

    return {
        "snapshot_version": 1,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "incident_id": str(incident_id),
        "evidence_status": evidence_status,
        "validation_status": validation_status,
        "recommendation": recommendation.model_dump(mode="json"),
        "policy_result": policy_result.model_dump(mode="json"),
    }


async def create_eligible_approval_requests(
    db: AsyncSession,
    rca_response: RCAAnalysisResponse,
    expires_in_minutes: int = DEFAULT_APPROVAL_EXPIRY_MINUTES,
) -> list[RemediationApprovalResponse]:
    """
    Persist approval requests for server-validated eligible recommendations.

    This is an internal orchestration service. It must only be invoked
    from a trusted workflow after appropriate requester authorization.

    Client-supplied recommendation and validation identifiers are never
    accepted by this function.
    """

    if not 1 <= expires_in_minutes <= 10080:
        raise ValueError(
            "Approval expiry must be between 1 and 10080 minutes"
        )

    policy_validation = rca_response.policy_validation
    remediation_plan = rca_response.remediation_plan

    if policy_validation is None or remediation_plan is None:
        return []

    if policy_validation.incident_id != rca_response.incident_id:
        raise ValueError("Policy validation incident mismatch")

    if remediation_plan.incident_id != rca_response.incident_id:
        raise ValueError("Remediation plan incident mismatch")

    recommendations = {
        recommendation.recommendation_id: recommendation
        for recommendation in remediation_plan.plan.recommendations
    }

    if len(recommendations) != len(remediation_plan.plan.recommendations):
        raise ValueError("Duplicate recommendation identifiers in remediation plan")

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=expires_in_minutes)

    approval_responses = []

    for result in policy_validation.recommendation_results:
        if result.decision != "ELIGIBLE_FOR_APPROVAL":
            continue

        if result.human_approval_required is not True:
            continue

        if result.execution_authorized is not False:
            raise ValueError(
                "Policy validation contains an unsafe execution authorization"
            )

        if result.execution_status != "NOT_EXECUTED":
            raise ValueError("Policy validation contains an unsafe execution status")

        recommendation = recommendations.get(result.recommendation_id)

        if recommendation is None:
            raise ValueError(
                "Policy validation references an unknown recommendation"
            )

        if result.policy_version != policy_validation.policy_version:
            raise ValueError("Policy version mismatch")

        snapshot = build_authorization_evidence_snapshot(
            incident_id=rca_response.incident_id,
            evidence_status=remediation_plan.plan.evidence_status,
            recommendation=recommendation,
            policy_result=result,
            validation_status=policy_validation.validation_status,
        )

        approval = await create_approval_request(
            db,
            incident_id=rca_response.incident_id,
            recommendation_id=result.recommendation_id,
            validation_id=result.validation_id,
            policy_version=result.policy_version,
            expires_at=expires_at,
            authorization_evidence=snapshot,
        )

        approval_responses.append(
            RemediationApprovalResponse.model_validate(approval)
        )

    return approval_responses
