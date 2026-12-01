import pytest

from backend.app.telemetry.service_compensation_adapters import (
    CompensationAdapterError,
    OrderServiceCompensationAdapter,
    PaymentServiceCompensationAdapter,
    ORDER_COMPENSATION_OPERATION,
    PAYMENT_COMPENSATION_OPERATION,
)

OPERATION_ID = "12345678-1234-4234-8234-123456789abc"


class FakeClient:
    def __init__(self, payload=None, error=None):
        self.payload = payload or {}
        self.error = error
        self.calls = []

    async def request_json(self, operation, *, json_body, idempotency_key):
        self.calls.append({
            "operation": operation,
            "json_body": json_body,
            "idempotency_key": idempotency_key,
        })
        if self.error:
            raise self.error
        return self.payload

    async def aclose(self):
        pass


def order_payload(restored_url="http://payment-service:8002"):
    return {
        "operation_id": "compensation-order-001",
        "service": "order-service",
        "action": f"compensate-restore-payment-dependency:{OPERATION_ID}",
        "status": "succeeded",
        "compensation_of": OPERATION_ID,
        "state_before_compensation": {
            "payment_service_url": "http://localhost:8002"
        },
        "restored_state": {
            "payment_service_url": restored_url
        },
        "verified": True,
    }


def payment_payload(restored_mode=False):
    return {
        "operation_id": "compensation-payment-001",
        "service": "payment-service",
        "action": f"compensate-restore-normal-mode:{OPERATION_ID}",
        "status": "succeeded",
        "compensation_of": OPERATION_ID,
        "state_before_compensation": {"payment_fail_mode": False},
        "restored_state": {"payment_fail_mode": restored_mode},
        "verified": True,
    }


@pytest.mark.asyncio
async def test_order_compensation_uses_fixed_operation_and_idempotency():
    client = FakeClient(order_payload())
    adapter = OrderServiceCompensationAdapter(client)

    result = await adapter.compensate(
        original_operation_id=OPERATION_ID,
        expected_restored_state={
            "payment_service_url": "http://payment-service:8002"
        },
        idempotency_key="rollback-order-001",
    )

    assert client.calls == [{
        "operation": ORDER_COMPENSATION_OPERATION,
        "json_body": {"operation_id": OPERATION_ID},
        "idempotency_key": "rollback-order-001",
    }]
    assert result["status"] == "succeeded"
    assert result["compensation_of"] == OPERATION_ID
    assert result["restored_state"]["payment_service_url"] == (
        "http://payment-service:8002"
    )
    assert result["verified"] is True


@pytest.mark.asyncio
async def test_order_compensation_rejects_invalid_operation_id():
    client = FakeClient(order_payload())
    adapter = OrderServiceCompensationAdapter(client)

    with pytest.raises(CompensationAdapterError):
        await adapter.compensate(
            original_operation_id="not-a-uuid",
            expected_restored_state={
                "payment_service_url": "http://payment-service:8002"
            },
            idempotency_key="rollback-order-002",
        )

    assert client.calls == []


@pytest.mark.asyncio
async def test_order_compensation_rejects_restored_state_mismatch():
    client = FakeClient(order_payload("http://unexpected:8002"))
    adapter = OrderServiceCompensationAdapter(client)

    with pytest.raises(CompensationAdapterError):
        await adapter.compensate(
            original_operation_id=OPERATION_ID,
            expected_restored_state={
                "payment_service_url": "http://payment-service:8002"
            },
            idempotency_key="rollback-order-003",
        )


@pytest.mark.asyncio
async def test_order_compensation_rejects_unverified_response():
    payload = order_payload()
    payload["verified"] = False
    adapter = OrderServiceCompensationAdapter(FakeClient(payload))

    with pytest.raises(CompensationAdapterError):
        await adapter.compensate(
            original_operation_id=OPERATION_ID,
            expected_restored_state={
                "payment_service_url": "http://payment-service:8002"
            },
            idempotency_key="rollback-order-004",
        )


@pytest.mark.asyncio
async def test_payment_compensation_uses_fixed_operation_and_idempotency():
    client = FakeClient(payment_payload())
    adapter = PaymentServiceCompensationAdapter(client)

    result = await adapter.compensate(
        original_operation_id=OPERATION_ID,
        expected_restored_state={"payment_fail_mode": False},
        idempotency_key="rollback-payment-001",
    )

    assert client.calls == [{
        "operation": PAYMENT_COMPENSATION_OPERATION,
        "json_body": {"operation_id": OPERATION_ID},
        "idempotency_key": "rollback-payment-001",
    }]
    assert result["status"] == "succeeded"
    assert result["compensation_of"] == OPERATION_ID
    assert result["restored_state"]["payment_fail_mode"] is False
    assert result["verified"] is True


@pytest.mark.asyncio
async def test_payment_compensation_rejects_state_mismatch():
    adapter = PaymentServiceCompensationAdapter(
        FakeClient(payment_payload(restored_mode=True))
    )

    with pytest.raises(CompensationAdapterError):
        await adapter.compensate(
            original_operation_id=OPERATION_ID,
            expected_restored_state={"payment_fail_mode": False},
            idempotency_key="rollback-payment-002",
        )


@pytest.mark.asyncio
async def test_payment_compensation_rejects_missing_expected_state():
    adapter = PaymentServiceCompensationAdapter(
        FakeClient(payment_payload())
    )

    with pytest.raises(CompensationAdapterError):
        await adapter.compensate(
            original_operation_id=OPERATION_ID,
            expected_restored_state={},
            idempotency_key="rollback-payment-003",
        )
