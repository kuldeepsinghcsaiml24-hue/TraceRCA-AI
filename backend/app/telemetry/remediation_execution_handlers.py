"""Contracts and deterministic simulated remediation handlers."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ExecutionHandlerContext:
    """Read-only context supplied to a remediation handler."""

    execution_id: UUID
    incident_id: UUID
    recommendation_id: UUID
    service_name: str
    idempotency_key: str
    approval_id: UUID | None = None
    authorized_by: str | None = None
    authorized_at: datetime | None = None
    authorization_policy_version: str | None = None


async def simulated_service_recovery(
    context: ExecutionHandlerContext,
) -> dict[str, Any]:
    """
    Simulate service recovery without contacting or modifying infrastructure.

    This handler performs no network, shell, process, or infrastructure action.
    """

    if not context.service_name or not context.service_name.strip():
        raise ValueError("A valid service name is required.")

    return {
        "mode": "simulation",
        "handler_id": "simulated_service_recovery",
        "outcome": "success",
        "service_name": context.service_name,
        "message": (
            "Simulated service recovery completed. "
            "No real service or infrastructure was modified."
        ),
    }
