from types import SimpleNamespace

import pytest

from backend.app.telemetry.real_service_rollback_handler import (
    RealServiceRollbackError,
    create_real_service_rollback_handler,
)

OPERATION_ID = "12345678-1234-4234-8234-123456789abc"


class FakeAdapter:
    def __init__(self, result=None, error=None):
        self.result = result or {
            "status": "succeeded",
            "compensation_of": OPERATION_ID,
            "verified": True,
        }
        self.error = error
        self.calls = []

    async def compensate(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.result


def make_context(service="order-service", **overrides):
    result_data = {
        "operation_id": OPERATION_ID,
        "previous_state": {
            "payment_service_url": "http://payment-service:8002"
        } if service == "order-service" else {
            "payment_fail_mode": True
        },
    }

    execution_result = {
        "mode": "real",
        "handler_id": "real_service_recovery",
        "service_name": service,
        "result_data": result_data,
    }

    values = {
        "execution_result": execution_result,
        "rollback_id": "rollback-001",
        "idempotency_key": "rollback-idempotency-001",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


@pytest.mark.asyncio
async def test_order_service_uses_order_compensation_adapter():
    order = FakeAdapter()
    payment = FakeAdapter()

    handler = create_real_service_rollback_handler(
        order_adapter=order,
        payment_adapter=payment,
    )

    result = await handler(make_context())

    assert len(order.calls) == 1
    assert payment.calls == []
    assert order.calls[0]["original_operation_id"] == OPERATION_ID
    assert order.calls[0]["expected_restored_state"] == {
        "payment_service_url": "http://payment-service:8002"
    }
    assert result["mode"] == "real"
    assert result["infrastructure_modified"] is True
    assert result["outcome"] == "success"


@pytest.mark.asyncio
async def test_payment_service_uses_payment_compensation_adapter():
    order = FakeAdapter()
    payment = FakeAdapter()

    handler = create_real_service_rollback_handler(
        order_adapter=order,
        payment_adapter=payment,
    )

    result = await handler(make_context(service="payment-service"))

    assert order.calls == []
    assert len(payment.calls) == 1
    assert payment.calls[0]["expected_restored_state"] == {
        "payment_fail_mode": True
    }
    assert result["service_name"] == "payment-service"


@pytest.mark.asyncio
async def test_rollback_rejects_non_real_original_execution():
    order = FakeAdapter()
    payment = FakeAdapter()
    handler = create_real_service_rollback_handler(
        order_adapter=order,
        payment_adapter=payment,
    )

    context = make_context(
        execution_result={
            "mode": "simulation",
            "handler_id": "real_service_recovery",
            "service_name": "order-service",
            "result_data": {},
        }
    )

    with pytest.raises(RealServiceRollbackError):
        await handler(context)

    assert order.calls == []
    assert payment.calls == []


@pytest.mark.asyncio
async def test_rollback_rejects_unsupported_service():
    handler = create_real_service_rollback_handler(
        order_adapter=FakeAdapter(),
        payment_adapter=FakeAdapter(),
    )

    with pytest.raises(RealServiceRollbackError):
        await handler(make_context(service="unknown-service"))


@pytest.mark.asyncio
async def test_rollback_rejects_missing_original_state():
    handler = create_real_service_rollback_handler(
        order_adapter=FakeAdapter(),
        payment_adapter=FakeAdapter(),
    )

    context = make_context()
    context.execution_result["result_data"] = {
        "operation_id": OPERATION_ID
    }

    with pytest.raises(RealServiceRollbackError):
        await handler(context)


@pytest.mark.asyncio
async def test_rollback_wraps_compensation_failure():
    order = FakeAdapter(error=RuntimeError("simulated adapter failure"))
    handler = create_real_service_rollback_handler(
        order_adapter=order,
        payment_adapter=FakeAdapter(),
    )

    with pytest.raises(RealServiceRollbackError):
        await handler(make_context())


@pytest.mark.asyncio
async def test_rollback_rejects_unverified_compensation_result():
    order = FakeAdapter(result={
        "status": "succeeded",
        "compensation_of": OPERATION_ID,
        "verified": False,
    })
    handler = create_real_service_rollback_handler(
        order_adapter=order,
        payment_adapter=FakeAdapter(),
    )

    with pytest.raises(RealServiceRollbackError):
        await handler(make_context())
