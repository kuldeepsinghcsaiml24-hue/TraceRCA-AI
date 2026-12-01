"""Explicit allowlist of controlled remediation execution handlers."""

from types import MappingProxyType
from typing import Awaitable, Callable, Mapping, Any

from .remediation_execution_handlers import (
    ExecutionHandlerContext,
    simulated_service_recovery,
)


ExecutionHandler = Callable[
    [ExecutionHandlerContext],
    Awaitable[dict[str, Any]],
]


class ExecutionHandlerNotFoundError(LookupError):
    """Raised when a handler is not present in the trusted registry."""


_HANDLER_REGISTRY: Mapping[str, ExecutionHandler] = MappingProxyType({
    "simulated_service_recovery": simulated_service_recovery,
})


def get_execution_handler(handler_id: str) -> ExecutionHandler:
    """Return an explicitly registered handler by exact identifier."""

    if not isinstance(handler_id, str) or not handler_id.strip():
        raise ExecutionHandlerNotFoundError("Handler ID is invalid.")

    handler = _HANDLER_REGISTRY.get(handler_id)

    if handler is None:
        raise ExecutionHandlerNotFoundError(
            f"Execution handler is not registered: {handler_id}"
        )

    return handler


def list_execution_handler_ids() -> tuple[str, ...]:
    """Return registered handler identifiers in deterministic order."""

    return tuple(_HANDLER_REGISTRY.keys())
