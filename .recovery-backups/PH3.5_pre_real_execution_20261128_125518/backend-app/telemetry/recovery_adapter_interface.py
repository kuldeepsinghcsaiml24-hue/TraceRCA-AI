"""Common asynchronous interface for generic recovery adapters."""

from abc import ABC, abstractmethod
import re

from .recovery_domain_schemas import (
    RecoveryCapability,
    RecoveryExecutionContext,
    RecoveryRequest,
    RecoveryResult,
)


class RecoveryAdapterError(Exception):
    """Base exception for recovery adapter contract failures."""


class RecoveryAdapterValidationError(RecoveryAdapterError):
    """Raised when an adapter rejects a structured recovery request."""


class RecoveryPreconditionFailedError(RecoveryAdapterError):
    """Raised when recovery preconditions are not satisfied."""


class RecoveryDependencyUnavailableError(RecoveryAdapterError):
    """Raised when the target service or a required dependency is unavailable."""


class RecoveryAdapterContractError(RecoveryAdapterError):
    """Raised when an adapter violates its declared interface contract."""


class RecoveryAdapter(ABC):
    """Abstract contract implemented by service-specific recovery adapters.

    Implementations must not bypass trusted authorization or policy controls.
    The interface itself does not execute or authorize infrastructure changes.
    """

    @property
    @abstractmethod
    def adapter_id(self) -> str:
        """Return a stable, unique adapter identifier."""

    @property
    @abstractmethod
    def supported_capabilities(self) -> tuple[RecoveryCapability, ...]:
        """Declare the capabilities implemented by this adapter."""

    @abstractmethod
    def validate_request(
        self,
        request: RecoveryRequest,
        capability: RecoveryCapability,
    ) -> None:
        """Validate structured request parameters for the selected capability.

        Raise RecoveryAdapterValidationError when the request is invalid.
        Natural-language recommendation text must not become executable input.
        """

    @abstractmethod
    async def validate_preconditions(
        self,
        request: RecoveryRequest,
        context: RecoveryExecutionContext,
    ) -> None:
        """Check whether the operation's safety preconditions are satisfied.

        Raise RecoveryPreconditionFailedError when execution must not proceed.
        """

    @abstractmethod
    async def execute(
        self,
        request: RecoveryRequest,
        context: RecoveryExecutionContext,
    ) -> RecoveryResult:
        """Execute the declared operation and return a standardized result."""

    def validate_adapter_declaration(self) -> None:
        """Validate stable identity and capability declarations."""

        adapter_id = self.adapter_id

        if (
            not isinstance(adapter_id, str)
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", adapter_id)
            is None
        ):
            raise RecoveryAdapterContractError(
                "Adapter identifier is invalid."
            )

        capabilities = self.supported_capabilities

        if not isinstance(capabilities, tuple) or not capabilities:
            raise RecoveryAdapterContractError(
                "Adapter must declare a non-empty capability tuple."
            )

        if any(
            not isinstance(item, RecoveryCapability)
            for item in capabilities
        ):
            raise RecoveryAdapterContractError(
                "Adapter capabilities must use RecoveryCapability contracts."
            )

        capability_ids = [item.capability_id for item in capabilities]

        if len(capability_ids) != len(set(capability_ids)):
            raise RecoveryAdapterContractError(
                "Adapter capability identifiers must be unique."
            )

    def supports_capability(self, capability_id: str) -> bool:
        """Return whether this adapter declares the requested capability."""

        return any(
            capability.capability_id == capability_id
            for capability in self.supported_capabilities
        )

    def validate_result(
        self,
        result: RecoveryResult,
        request: RecoveryRequest,
    ) -> RecoveryResult:
        """Verify that a result matches this adapter and its recovery request."""

        self.validate_adapter_declaration()

        if not isinstance(result, RecoveryResult):
            raise RecoveryAdapterContractError(
                "Adapter must return a RecoveryResult."
            )

        if result.adapter_id != self.adapter_id:
            raise RecoveryAdapterContractError(
                "Recovery result adapter identifier does not match."
            )

        if (
            result.service_name != request.service_name
            or result.capability_id != request.capability_id
            or result.request_id != request.request_id
        ):
            raise RecoveryAdapterContractError(
                "Recovery result identity does not match its request."
            )

        return result
