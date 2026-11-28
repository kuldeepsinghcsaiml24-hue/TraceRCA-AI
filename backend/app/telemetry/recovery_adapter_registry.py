"""Deterministic registry for service-specific recovery adapters."""

from dataclasses import dataclass
from threading import RLock

from .recovery_domain_schemas import RecoveryCapability

from .recovery_adapter_interface import (
    RecoveryAdapter,
    RecoveryAdapterContractError,
)
from .recovery_capability_registry import (
    RecoveryCapabilityRegistry,
)


class RecoveryAdapterRegistryError(Exception):
    """Base exception for adapter registry failures."""


class DuplicateRecoveryAdapterError(RecoveryAdapterRegistryError):
    """Raised when an adapter identifier is registered more than once."""


class RecoveryAdapterNotFoundError(RecoveryAdapterRegistryError):
    """Raised when no adapter supports a requested service capability."""


class AmbiguousRecoveryAdapterError(RecoveryAdapterRegistryError):
    """Raised when multiple adapters match the same service capability."""


class AdapterCapabilityMismatchError(RecoveryAdapterRegistryError):
    """Raised when an adapter declares an incompatible service capability."""


class AdapterRegistrationConflictError(RecoveryAdapterRegistryError):
    """Raised when an adapter declaration changes after registration."""


@dataclass(frozen=True, slots=True)
class _AdapterEntry:
    """Immutable registration snapshot for one adapter."""

    service_name: str
    adapter_id: str
    capability_ids: tuple[str, ...]
    capabilities: tuple[RecoveryCapability, ...]
    adapter: RecoveryAdapter


class RecoveryAdapterRegistry:
    """Thread-safe registry resolving adapters by service and capability.

    This registry performs technical adapter resolution only.
    It does not authorize, approve, or execute recovery operations.
    """

    def __init__(
        self,
        capability_registry: RecoveryCapabilityRegistry,
    ) -> None:
        if not isinstance(
            capability_registry, RecoveryCapabilityRegistry
        ):
            raise TypeError(
                "A valid RecoveryCapabilityRegistry is required."
            )

        self._capability_registry = capability_registry
        self._adapters: dict[str, _AdapterEntry] = {}
        self._lock = RLock()

    def register_adapter(
        self,
        service_name: str,
        adapter: RecoveryAdapter,
    ) -> None:
        """Register an adapter after validating its service capabilities."""

        if not isinstance(adapter, RecoveryAdapter):
            raise TypeError("A valid RecoveryAdapter instance is required.")

        if not isinstance(service_name, str) or not service_name.strip():
            raise ValueError("A valid service identity is required.")

        adapter.validate_adapter_declaration()

        adapter_id = adapter.adapter_id
        capabilities = adapter.supported_capabilities

        # Every adapter capability must exactly match the service declaration.
        for declared_capability in capabilities:
            registered_capability = (
                self._capability_registry.get_capability(
                    service_name,
                    declared_capability.capability_id,
                )
            )

            if registered_capability != declared_capability:
                raise AdapterCapabilityMismatchError(
                    "Adapter capability declaration does not match "
                    "the registered service capability."
                )

        entry = _AdapterEntry(
            service_name=service_name,
            adapter_id=adapter_id,
            capability_ids=tuple(
                capability.capability_id
                for capability in capabilities
            ),
            capabilities=capabilities,
            adapter=adapter,
        )

        with self._lock:
            if adapter_id in self._adapters:
                raise DuplicateRecoveryAdapterError(
                    f"Adapter identifier is already registered: {adapter_id}"
                )

            self._adapters[adapter_id] = entry

    def get_adapter(
        self,
        service_name: str,
        capability_id: str,
    ) -> RecoveryAdapter:
        """Resolve exactly one adapter for a registered service capability.

        Missing and ambiguous matches fail closed. Registration order
        never determines which adapter is selected.
        """

        # Confirm the service and capability are independently registered.
        self._capability_registry.get_capability(
            service_name,
            capability_id,
        )

        with self._lock:
            candidates = [
                entry
                for entry in self._adapters.values()
                if entry.service_name == service_name
                and capability_id in entry.capability_ids
            ]

        if not candidates:
            raise RecoveryAdapterNotFoundError(
                "No adapter is registered for the requested "
                "service and capability."
            )

        if len(candidates) > 1:
            raise AmbiguousRecoveryAdapterError(
                "Multiple adapters support the requested "
                "service and capability."
            )

        entry = candidates[0]
        self._validate_registered_declaration(entry)

        return entry.adapter

    def supports_adapter(self, adapter_id: str) -> bool:
        """Return whether an adapter identifier is registered."""

        if not isinstance(adapter_id, str) or not adapter_id.strip():
            return False

        with self._lock:
            return adapter_id in self._adapters

    def list_adapters(
        self,
        service_name: str | None = None,
    ) -> tuple[RecoveryAdapter, ...]:
        """Return adapters in deterministic service and ID order."""

        with self._lock:
            entries = tuple(self._adapters.values())

        if service_name is not None:
            entries = tuple(
                entry
                for entry in entries
                if entry.service_name == service_name
            )

        ordered = sorted(
            entries,
            key=lambda entry: (
                entry.service_name,
                entry.adapter_id,
            ),
        )

        return tuple(entry.adapter for entry in ordered)

    def _validate_registered_declaration(
        self,
        entry: _AdapterEntry,
    ) -> None:
        """Reject adapters whose declarations changed after registration."""

        try:
            entry.adapter.validate_adapter_declaration()
        except RecoveryAdapterContractError:
            raise

        if (
            entry.adapter.adapter_id != entry.adapter_id
            or entry.adapter.supported_capabilities != entry.capabilities
        ):
            raise AdapterRegistrationConflictError(
                "Adapter declaration changed after registration."
            )

