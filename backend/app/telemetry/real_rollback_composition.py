"""Trusted composition of real service compensation adapters."""

from typing import Any

from .service_compensation_adapters import (
    create_order_service_compensation_adapter,
    create_payment_service_compensation_adapter,
)
from .real_service_rollback_handler import (
    create_real_service_rollback_handler,
)


async def create_configured_real_rollback_handler(settings: Any):
    """Build the fixed real rollback handler and return owned resources."""
    order_adapter = create_order_service_compensation_adapter(settings)

    try:
        payment_adapter = create_payment_service_compensation_adapter(settings)
    except Exception:
        await order_adapter.aclose()
        raise

    try:
        handler = create_real_service_rollback_handler(
            order_adapter=order_adapter,
            payment_adapter=payment_adapter,
        )
    except Exception:
        await order_adapter.aclose()
        await payment_adapter.aclose()
        raise

    return handler, (order_adapter, payment_adapter)
