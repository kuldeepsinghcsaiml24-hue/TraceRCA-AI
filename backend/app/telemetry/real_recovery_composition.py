"""Trusted composition of real Order and Payment recovery adapters."""

import math
from typing import Any

from .recovery_domain_schemas import RecoveryTimeoutConfig
from .recovery_capability_registry import RecoveryCapabilityRegistry
from .recovery_adapter_registry import RecoveryAdapterRegistry
from .recovery_orchestration_service import RecoveryOrchestrationService
from .order_service_recovery_adapter import (
    create_order_service_recovery_adapter,
    register_order_service_recovery_adapter,
)
from .payment_service_recovery_adapter import (
    create_payment_service_recovery_adapter,
    register_payment_service_recovery_adapter,
)
from .real_service_recovery_handler import (
    create_real_service_recovery_handler,
)


def create_configured_real_recovery_handler(
    settings: Any,
    *,
    order_transport: Any = None,
    payment_transport: Any = None,
):
    """Build the fixed, allowlisted real recovery execution handler.

    This function must be called only from trusted application composition.
    It does not itself authorize or execute a remediation.
    """

    capability_registry = RecoveryCapabilityRegistry()
    adapter_registry = RecoveryAdapterRegistry(capability_registry)

    order_adapter = create_order_service_recovery_adapter(
        settings,
        transport=order_transport,
    )
    payment_adapter = create_payment_service_recovery_adapter(
        settings,
        transport=payment_transport,
    )

    register_order_service_recovery_adapter(
        capability_registry,
        adapter_registry,
        order_adapter,
    )
    register_payment_service_recovery_adapter(
        capability_registry,
        adapter_registry,
        payment_adapter,
    )

    connection_timeout = math.ceil(
        settings.recovery_service_connect_timeout_seconds
    )
    read_timeout = math.ceil(
        settings.recovery_service_read_timeout_seconds
    )
    total_timeout = connection_timeout + read_timeout

    timeout_config = RecoveryTimeoutConfig(
        timeout_seconds=total_timeout,
        connection_timeout_seconds=connection_timeout,
        max_execution_seconds=total_timeout,
    )

    orchestration = RecoveryOrchestrationService(
        capability_registry=capability_registry,
        adapter_registry=adapter_registry,
        timeout_config=timeout_config,
    )

    return create_real_service_recovery_handler(orchestration)
