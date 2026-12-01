from uuid import uuid4

import pytest
from sqlalchemy import delete

from backend.app.db.database import AsyncSessionLocal
from backend.app.db.health_verification import HealthVerificationRecord
from backend.app.db.remediation_execution import RemediationExecutionRecord
from backend.app.telemetry.health_comparison import compare_health_evidence
from backend.app.telemetry.health_verification_persistence import (
    DuplicateHealthVerificationError,
    ExecutionNotEligibleForVerificationError,
    get_health_verification,
    persist_health_verification,
)
from backend.app.telemetry.remediation_execution_service import (
    execute_authorized_remediation,
)
from tests.test_health_comparison import make_collections
from tests.test_remediation_execution_service import (
    create_authorized_execution,
    cleanup_execution,
)
from tests.test_remediation_execution_service import health_test_execution_handler


@pytest.mark.asyncio
async def test_health_verification_persistence_lifecycle():
    approval_id, execution_id = await create_authorized_execution()

    try:
        # A PENDING execution must not accept verification persistence.
        baseline, post = make_collections()

        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            assert execution is not None

            incident_id = execution.incident_id

            result = compare_health_evidence(
                baseline,
                post,
                execution_id=execution_id,
                incident_id=incident_id,
            )

            with pytest.raises(ExecutionNotEligibleForVerificationError):
                await persist_health_verification(db, result=result)

        # Execute only the existing simulated remediation handler.
        async with AsyncSessionLocal() as db:
            execution = await execute_authorized_remediation(
                db,
                execution_id=execution_id,
                handler_registry={"real_service_recovery": health_test_execution_handler},
            )
            assert execution.status == "SUCCEEDED"
            assert execution.completed_at is not None

        # Create the final comparison result for this execution.
        async with AsyncSessionLocal() as db:
            execution = await db.get(
                RemediationExecutionRecord,
                execution_id,
            )
            assert execution is not None

            result = compare_health_evidence(
                baseline,
                post,
                execution_id=execution_id,
                incident_id=execution.incident_id,
            )

            # Persist the verification result.
            record = await persist_health_verification(
                db,
                result=result,
            )

            assert record.verification_id == result.verification_id
            assert record.execution_id == execution_id
            assert record.incident_id == execution.incident_id
            assert record.service_name == "payment-service"
            assert record.status == "HEALTHY"
            assert record.evidence_status == "AVAILABLE"

        # An identical retry must return the existing record.
        async with AsyncSessionLocal() as db:
            retry_record = await persist_health_verification(
                db,
                result=result,
            )

            assert retry_record.verification_id == result.verification_id

        # A different verification result for the same execution must fail.
        conflicting_result = result.model_copy(
            update={"verification_id": uuid4()}
        )

        async with AsyncSessionLocal() as db:
            with pytest.raises(DuplicateHealthVerificationError):
                await persist_health_verification(
                    db,
                    result=conflicting_result,
                )

        # Retrieval by verification ID must return the persisted result.
        async with AsyncSessionLocal() as db:
            retrieved = await get_health_verification(
                db,
                verification_id=result.verification_id,
            )

            assert retrieved.execution_id == execution_id
            assert retrieved.status == result.status
            assert retrieved.primary_comparisons == result.model_dump(
                mode="json"
            )["primary_comparisons"]

    finally:
        # Delete the verification before deleting its linked execution.
        async with AsyncSessionLocal() as db:
            await db.execute(
                delete(HealthVerificationRecord).where(
                    HealthVerificationRecord.execution_id == execution_id
                )
            )
            await db.commit()

        await cleanup_execution(approval_id, execution_id)
