from __future__ import annotations

import httpx
import pytest

from backend.app.telemetry.recovery_service_client import (
    RecoveryServiceClient,
    create_recovery_service_client,
    RecoveryServiceConfigurationError,
    RecoveryServiceHTTPError,
    RecoveryServiceResponseError,
    RecoveryServiceTimeoutError,
    RecoveryServiceUnavailableError,
)


TEST_OPERATIONS = {
    "test_recovery": ("POST", "test/recovery"),
    "health_check": ("GET", "health"),
}


@pytest.mark.asyncio
async def test_client_executes_configured_operation():
    async def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/test/recovery"
        return httpx.Response(200, json={"status": "accepted"})

    async with RecoveryServiceClient(
        "http://127.0.0.1:8002",
        operations=TEST_OPERATIONS,
        transport=httpx.MockTransport(handler),
    ) as client:
        result = await client.request_json(
            "test_recovery",
            json_body={"action": "test"},
        )

    assert result == {"status": "accepted"}


def test_rejects_empty_base_url():
    with pytest.raises(RecoveryServiceConfigurationError):
        RecoveryServiceClient("", operations=TEST_OPERATIONS)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "http://192.168.1.10:8000",
        "ftp://127.0.0.1",
        "http://user:password@127.0.0.1",
        "http://127.0.0.1/path",
        "https://127.0.0.1?token=secret",
    ],
)
def test_rejects_unsafe_base_urls(url):
    with pytest.raises(RecoveryServiceConfigurationError):
        RecoveryServiceClient(url, operations=TEST_OPERATIONS)


@pytest.mark.asyncio
async def test_accepts_https_base_url():
    async with RecoveryServiceClient(
        "https://recovery.example.com",
        operations=TEST_OPERATIONS,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"ok": True})
        ),
    ) as client:
        assert await client.request_json("health_check") == {"ok": True}


@pytest.mark.parametrize(
    "operations",
    [
        {},
        {"bad operation": ("POST", "recover")},
        {"recover": ("DELETE", "recover")},
        {"recover": ("POST", "../admin")},
        {"recover": ("POST", "https://evil.example/action")},
        {"recover": ("POST", "//evil.example/action")},
        {"recover": ("POST", "recover?token=secret")},
        {"recover": ("POST", r"\admin")},
        {"recover": ("POST", "/%2e%2e/admin")},
        {"recover": ("POST", "recover#fragment")},
        {"recover": "POST"},
    ],
)
def test_rejects_invalid_operation_registry(operations):
    with pytest.raises(RecoveryServiceConfigurationError):
        RecoveryServiceClient(
            "http://127.0.0.1:8000",
            operations=operations,
        )


@pytest.mark.asyncio
async def test_rejects_unregistered_operation():
    async with RecoveryServiceClient(
        "http://127.0.0.1:8000",
        operations=TEST_OPERATIONS,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"ok": True})
        ),
    ) as client:
        with pytest.raises(RecoveryServiceConfigurationError):
            await client.request_json("unknown_operation")


@pytest.mark.asyncio
async def test_rejects_body_for_get_operation():
    async with RecoveryServiceClient(
        "http://127.0.0.1:8000",
        operations=TEST_OPERATIONS,
    ) as client:
        with pytest.raises(RecoveryServiceConfigurationError):
            await client.request_json(
                "health_check",
                json_body={"unexpected": True},
            )


@pytest.mark.asyncio
async def test_http_error_does_not_expose_response_body():
    async def handler(request):
        return httpx.Response(
            503,
            json={"secret": "must-not-appear-in-error"},
        )

    async with RecoveryServiceClient(
        "http://127.0.0.1:8000",
        operations=TEST_OPERATIONS,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(RecoveryServiceHTTPError) as exc_info:
            await client.request_json("test_recovery")

    assert exc_info.value.status_code == 503
    assert "must-not-appear" not in str(exc_info.value)


@pytest.mark.asyncio
async def test_redirect_is_not_followed():
    requests = []

    async def handler(request):
        requests.append(request)
        return httpx.Response(
            307,
            headers={"Location": "https://evil.example/redirect"},
        )

    async with RecoveryServiceClient(
        "http://127.0.0.1:8000",
        operations=TEST_OPERATIONS,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(RecoveryServiceHTTPError) as exc_info:
            await client.request_json("test_recovery")

    assert exc_info.value.status_code == 307
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_rejects_non_json_response():
    async def handler(request):
        return httpx.Response(200, text="not-json")

    async with RecoveryServiceClient(
        "http://127.0.0.1:8000",
        operations=TEST_OPERATIONS,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(RecoveryServiceResponseError):
            await client.request_json("health_check")


@pytest.mark.asyncio
async def test_rejects_non_object_json_response():
    async def handler(request):
        return httpx.Response(200, json=["unexpected", "list"])

    async with RecoveryServiceClient(
        "http://127.0.0.1:8000",
        operations=TEST_OPERATIONS,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(RecoveryServiceResponseError):
            await client.request_json("health_check")


@pytest.mark.asyncio
async def test_timeout_is_marked_as_ambiguous():
    async def handler(request):
        raise httpx.ReadTimeout("internal timeout detail")

    async with RecoveryServiceClient(
        "http://127.0.0.1:8000",
        operations=TEST_OPERATIONS,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(RecoveryServiceTimeoutError) as exc_info:
            await client.request_json("test_recovery")

    assert exc_info.value.outcome_unknown is True
    assert "internal timeout detail" not in str(exc_info.value)


@pytest.mark.asyncio
async def test_connection_failure_is_marked_as_ambiguous():
    async def handler(request):
        raise httpx.ConnectError("internal connection detail")

    async with RecoveryServiceClient(
        "http://127.0.0.1:8000",
        operations=TEST_OPERATIONS,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(RecoveryServiceUnavailableError) as exc_info:
            await client.request_json("test_recovery")

    assert exc_info.value.outcome_unknown is True
    assert "internal connection detail" not in str(exc_info.value)


@pytest.mark.asyncio
async def test_client_rejects_requests_after_close():
    client = RecoveryServiceClient(
        "http://127.0.0.1:8000",
        operations=TEST_OPERATIONS,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"ok": True})
        ),
    )

    await client.aclose()

    with pytest.raises(RecoveryServiceConfigurationError):
        await client.request_json("health_check")



def make_recovery_settings(**overrides):
    from types import SimpleNamespace

    values = {
        "order_service_base_url": "http://127.0.0.1:8001",
        "payment_service_base_url": "http://127.0.0.1:8002",
        "recovery_service_connect_timeout_seconds": 1.25,
        "recovery_service_read_timeout_seconds": 4.5,
        "recovery_service_write_timeout_seconds": 5.5,
        "recovery_service_pool_timeout_seconds": 2.25,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("service", "expected_port"),
    [
        ("order", 8001),
        ("payment", 8002),
    ],
)
async def test_factory_selects_configured_service_url(service, expected_port):
    async def handler(request):
        assert request.url.port == expected_port
        return httpx.Response(200, json={"ok": True})

    async with create_recovery_service_client(
        make_recovery_settings(),
        service,
        operations={"health_check": ("GET", "health")},
        transport=httpx.MockTransport(handler),
    ) as client:
        assert await client.request_json("health_check") == {"ok": True}


def test_factory_propagates_configured_timeouts():
    client = create_recovery_service_client(
        make_recovery_settings(),
        "order",
        operations={"health_check": ("GET", "health")},
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"ok": True})
        ),
    )

    try:
        assert client._client.timeout.connect == 1.25
        assert client._client.timeout.read == 4.5
        assert client._client.timeout.write == 5.5
        assert client._client.timeout.pool == 2.25
    finally:
        import asyncio
        asyncio.run(client.aclose())


def test_factory_rejects_missing_service_url():
    settings = make_recovery_settings(order_service_base_url=None)

    with pytest.raises(RecoveryServiceConfigurationError):
        create_recovery_service_client(
            settings,
            "order",
            operations={"health_check": ("GET", "health")},
        )


def test_factory_rejects_unknown_service():
    with pytest.raises(RecoveryServiceConfigurationError):
        create_recovery_service_client(
            make_recovery_settings(),
            "inventory",
            operations={"health_check": ("GET", "health")},
        )


def test_factory_rejects_incomplete_timeout_settings():
    settings = make_recovery_settings()
    del settings.recovery_service_write_timeout_seconds

    with pytest.raises(RecoveryServiceConfigurationError):
        create_recovery_service_client(
            settings,
            "order",
            operations={"health_check": ("GET", "health")},
        )



@pytest.mark.parametrize(
    "url",
    [
        " http://127.0.0.1:8000",
        "http://127.0.0.1:8000 ",
    ],
)
def test_rejects_base_url_with_surrounding_whitespace(url):
    with pytest.raises(RecoveryServiceConfigurationError):
        RecoveryServiceClient(url, operations=TEST_OPERATIONS)


@pytest.mark.parametrize(
    "timeout",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_rejects_non_finite_timeout_values(timeout):
    with pytest.raises(RecoveryServiceConfigurationError):
        RecoveryServiceClient(
            "http://127.0.0.1:8000",
            operations=TEST_OPERATIONS,
            connect_timeout_seconds=timeout,
        )


@pytest.mark.parametrize(
    "path",
    [
        "%252e%252e/admin",
        "%25252e%25252e/admin",
    ],
)
def test_rejects_double_encoded_path_traversal(path):
    with pytest.raises(RecoveryServiceConfigurationError):
        RecoveryServiceClient(
            "http://127.0.0.1:8000",
            operations={"unsafe": ("POST", path)},
        )


def test_factory_rejects_non_string_service_name():
    with pytest.raises(RecoveryServiceConfigurationError):
        create_recovery_service_client(
            make_recovery_settings(),
            None,
            operations={"health_check": ("GET", "health")},
        )
