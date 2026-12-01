from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from backend.app.telemetry.payment_service_recovery_adapter import (
    PAYMENT_RECOVERY_CAPABILITY,
    PAYMENT_RECOVERY_CAPABILITY_DECLARATION,
    PAYMENT_RECOVERY_OPERATION,
    PAYMENT_SERVICE_NAME,
    create_payment_service_recovery_adapter,
    register_payment_service_recovery_adapter,
)
from backend.app.telemetry.recovery_adapter_interface import (
    RecoveryAdapterContractError,
    RecoveryAdapterValidationError,
    RecoveryPreconditionFailedError,
)
from backend.app.telemetry.recovery_adapter_registry import RecoveryAdapterRegistry
from backend.app.telemetry.recovery_capability_registry import (
    RecoveryCapabilityRegistry,
)
from backend.app.telemetry.recovery_domain_schemas import (
    RecoveryExecutionContext,
    RecoveryRequest,
)
from backend.app.telemetry.recovery_service_client import (
    RecoveryServiceConfigurationError,
)


def make_settings(**overrides):
    values = {
        "payment_service_base_url": "http://127.0.0.1:8002",
        "payment_service_recovery_token": SecretStr("test-payment-recovery-token"),
        "recovery_service_connect_timeout_seconds": 1.0,
        "recovery_service_read_timeout_seconds": 2.0,
        "recovery_service_write_timeout_seconds": 2.0,
        "recovery_service_pool_timeout_seconds": 1.0,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_request(**overrides):
    values = {
        "service_name": PAYMENT_SERVICE_NAME,
        "capability_id": PAYMENT_RECOVERY_CAPABILITY,
        "incident_id": uuid4(),
        "recommendation_id": uuid4(),
        "idempotency_key": "payment-recovery-key-0001",
        "parameters": {},
    }
    values.update(overrides)
    return RecoveryRequest(**values)


def make_context(request, **overrides):
    values = {
        "execution_id": uuid4(),
        "request_id": request.request_id,
        "approval_id": uuid4(),
        "incident_id": request.incident_id,
        "recommendation_id": request.recommendation_id,
        "service_name": request.service_name,
        "capability_id": request.capability_id,
        "idempotency_key": request.idempotency_key,
        "authorized_by": "test-operator",
        "authorized_at": request.requested_at,
        "policy_version": "test-policy-v1",
    }
    values.update(overrides)
    return RecoveryExecutionContext(**values)


def successful_payload():
    return {
        "operation_id": str(uuid4()),
        "service": "payment-service",
        "action": "restore-normal-mode",
        "status": "succeeded",
        "previous_state": {"payment_fail_mode": True},
        "current_state": {"payment_fail_mode": False},
        "changed": True,
        "verified": True,
    }


@pytest.mark.asyncio
async def test_adapter_executes_authenticated_idempotent_operation():
    async def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/internal/recovery/restore-normal-mode"
        assert request.headers["Authorization"] == (
            "Bearer test-payment-recovery-token"
        )
        assert request.headers["Idempotency-Key"] == (
            "payment-recovery-key-0001"
        )
        return httpx.Response(200, json=successful_payload())

    adapter = create_payment_service_recovery_adapter(
        make_settings(),
        transport=httpx.MockTransport(handler),
    )
    request = make_request()
    context = make_context(request)

    try:
        adapter.validate_request(
            request,
            PAYMENT_RECOVERY_CAPABILITY_DECLARATION,
        )
        await adapter.validate_preconditions(request, context)
        result = await adapter.execute(request, context)
    finally:
        await adapter.aclose()

    assert result.outcome == "SUCCEEDED"
    assert result.adapter_id == "payment-service-recovery-adapter"
    assert result.result_data["verified"] is True
    assert result.result_data["current_state"]["payment_fail_mode"] is False


def test_adapter_rejects_arbitrary_parameters():
    adapter = create_payment_service_recovery_adapter(make_settings())
    request = make_request(parameters={"target": "arbitrary"})

    try:
        with pytest.raises(RecoveryAdapterValidationError):
            adapter.validate_request(
                request,
                PAYMENT_RECOVERY_CAPABILITY_DECLARATION,
            )
    finally:
        asyncio.run(adapter.aclose())


@pytest.mark.asyncio
async def test_adapter_rejects_mismatched_trusted_context():
    adapter = create_payment_service_recovery_adapter(
        make_settings(),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=successful_payload())
        ),
    )
    request = make_request()
    context = make_context(request, incident_id=uuid4())

    try:
        with pytest.raises(RecoveryPreconditionFailedError):
            await adapter.validate_preconditions(request, context)
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
async def test_adapter_rejects_unverified_external_response():
    payload = successful_payload()
    payload["verified"] = False

    adapter = create_payment_service_recovery_adapter(
        make_settings(),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=payload)
        ),
    )
    request = make_request()
    context = make_context(request)

    try:
        with pytest.raises(RecoveryAdapterContractError):
            await adapter.execute(request, context)
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
async def test_adapter_rejects_wrong_service_response():
    payload = successful_payload()
    payload["service"] = "order-service"

    adapter = create_payment_service_recovery_adapter(
        make_settings(),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=payload)
        ),
    )
    request = make_request()
    context = make_context(request)

    try:
        with pytest.raises(RecoveryAdapterContractError):
            await adapter.execute(request, context)
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
async def test_timeout_is_reported_as_ambiguous_execution():
    async def handler(request):
        raise httpx.ReadTimeout("private transport detail")

    adapter = create_payment_service_recovery_adapter(
        make_settings(),
        transport=httpx.MockTransport(handler),
    )
    request = make_request()
    context = make_context(request)

    try:
        with pytest.raises(asyncio.TimeoutError):
            await adapter.execute(request, context)
    finally:
        await adapter.aclose()


def test_factory_requires_payment_recovery_token():
    with pytest.raises(RecoveryServiceConfigurationError):
        create_payment_service_recovery_adapter(
            make_settings(payment_service_recovery_token=None)
        )


def test_registry_registers_exact_payment_capability():
    capability_registry = RecoveryCapabilityRegistry()
    adapter_registry = RecoveryAdapterRegistry(capability_registry)
    adapter = create_payment_service_recovery_adapter(make_settings())

    try:
        register_payment_service_recovery_adapter(
            capability_registry,
            adapter_registry,
            adapter,
        )

        resolved = adapter_registry.get_adapter(
            PAYMENT_SERVICE_NAME,
            PAYMENT_RECOVERY_CAPABILITY,
        )
        assert resolved is adapter
    finally:
        asyncio.run(adapter.aclose())
