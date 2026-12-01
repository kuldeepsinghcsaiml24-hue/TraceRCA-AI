"""Service-to-capability registry for generic recovery orchestration."""

from threading import RLock

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .recovery_domain_schemas import RecoveryCapability


class ServiceCapabilityRegistration(BaseModel):
    """Immutable declaration of a service and its supported capabilities."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    service_name: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )
    capabilities: tuple[RecoveryCapability, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_capabilities(self):
        capability_ids = [
            capability.capability_id for capability in self.capabilities
        ]
        if len(capability_ids) != len(set(capability_ids)):
            raise ValueError(
                "A service cannot register duplicate capability identifiers"
            )
        return self


class RecoveryCapabilityRegistryError(Exception):
    """Base exception for capability registry failures."""


class DuplicateServiceRegistrationError(RecoveryCapabilityRegistryError):
    """Raised when a service is registered more than once."""


class UnsupportedRecoveryServiceError(RecoveryCapabilityRegistryError):
    """Raised when a service has no capability registration."""


class UnsupportedRecoveryCapabilityError(RecoveryCapabilityRegistryError):
    """Raised when a service does not expose a requested capability."""


class RecoveryCapabilityRegistry:
    """Thread-safe, deterministic registry of service capabilities.

    This registry only declares and resolves technical capabilities.
    It does not authorize or execute recovery operations.
    """

    def __init__(self) -> None:
        self._registrations: dict[
            str, ServiceCapabilityRegistration
        ] = {}
        self._lock = RLock()

    def register_service(
        self, registration: ServiceCapabilityRegistration
    ) -> None:
        """Register a service atomically; existing registrations are immutable."""

        if not isinstance(registration, ServiceCapabilityRegistration):
            raise TypeError("A valid service capability registration is required")

        with self._lock:
            if registration.service_name in self._registrations:
                raise DuplicateServiceRegistrationError(
                    "Service is already registered: "
                    f"{registration.service_name}"
                )

            # The complete registration is validated before this single mutation.
            self._registrations[registration.service_name] = registration

    def get_capability(
        self, service_name: str, capability_id: str
    ) -> RecoveryCapability:
        """Resolve one capability for an explicitly registered service."""

        with self._lock:
            registration = self._get_registration(service_name)

            for capability in registration.capabilities:
                if capability.capability_id == capability_id:
                    return capability

        raise UnsupportedRecoveryCapabilityError(
            f"Capability '{capability_id}' is not supported by "
            f"service '{service_name}'."
        )

    def get_service_capabilities(
        self, service_name: str
    ) -> tuple[RecoveryCapability, ...]:
        """Return all capabilities for a service in registration order."""

        with self._lock:
            return self._get_registration(service_name).capabilities

    def supports_service(self, service_name: str) -> bool:
        """Return whether a service has a registration."""

        with self._lock:
            return service_name in self._registrations

    def supports_capability(
        self, service_name: str, capability_id: str
    ) -> bool:
        """Return whether a service exposes a particular capability."""

        try:
            self.get_capability(service_name, capability_id)
        except (
            UnsupportedRecoveryServiceError,
            UnsupportedRecoveryCapabilityError,
        ):
            return False
        return True

    def list_services(self) -> tuple[str, ...]:
        """Return registered service names in deterministic sorted order."""

        with self._lock:
            return tuple(sorted(self._registrations))

    def _get_registration(
        self, service_name: str
    ) -> ServiceCapabilityRegistration:
        """Resolve a registration while the caller holds the registry lock."""

        if not isinstance(service_name, str) or not service_name.strip():
            raise UnsupportedRecoveryServiceError(
                "Service identity is invalid or unsupported."
            )

        registration = self._registrations.get(service_name)
        if registration is None:
            raise UnsupportedRecoveryServiceError(
                f"Service is not registered: {service_name}"
            )

        return registration
