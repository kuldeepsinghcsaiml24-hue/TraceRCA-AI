from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue
from opentelemetry.proto.trace.v1 import trace_pb2, trace_pb2 as trace_data_pb2

from backend.app.telemetry.otlp_receiver import _span_to_ingest_request


def test_span_to_ingest_request_maps_fields():
    span = trace_pb2.Span(
        trace_id=bytes.fromhex("fb2ed1d5261d296951c6a47f8dbdebaf"),
        span_id=bytes.fromhex("fd1e5feba0c902d7"),
        parent_span_id=bytes.fromhex("eff7507fdc20be15"),
        name="process-payment",
        start_time_unix_nano=1792386264477068000,
        end_time_unix_nano=1792386264481087000,
        status=trace_pb2.Status(code=1),
        attributes=[
            KeyValue(
                key="payment.amount",
                value=AnyValue(double_value=999.98),
            )
        ],
    )

    result = _span_to_ingest_request(span, "payment-service")

    assert result.service_name == "payment-service"
    assert result.operation_name == "process-payment"
    assert result.trace_id == "fb2ed1d5261d296951c6a47f8dbdebaf"
    assert result.span_id == "fd1e5feba0c902d7"
    assert result.parent_span_id == "eff7507fdc20be15"
    assert result.duration_ms == 4.019
    assert result.status == "OK"
    assert result.attributes["payment.amount"] == 999.98
    assert result.timestamp.tzinfo is not None


def test_span_to_ingest_request_rejects_missing_service_name():
    span = trace_pb2.Span(
        trace_id=bytes.fromhex("fb2ed1d5261d296951c6a47f8dbdebaf"),
        span_id=bytes.fromhex("fd1e5feba0c902d7"),
        name="process-payment",
        start_time_unix_nano=1792386264477068000,
        end_time_unix_nano=1792386264481087000,
    )

    try:
        _span_to_ingest_request(span, "")
        assert False, "Expected missing service name to be rejected"
    except ValueError as exc:
        assert "service.name" in str(exc)
import pytest
from opentelemetry.proto.collector.trace.v1 import trace_service_pb2
from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue
from opentelemetry.proto.trace.v1 import trace_pb2, trace_pb2 as trace_data_pb2

from backend.app.telemetry.otlp_receiver import OtlpTraceReceiver


class FakeContext:
    pass


def make_otlp_request(service_name="payment-service"):
    span = trace_pb2.Span(
        trace_id=bytes.fromhex("fb2ed1d5261d296951c6a47f8dbdebaf"),
        span_id=bytes.fromhex("fd1e5feba0c902d7"),
        name="process-payment",
        start_time_unix_nano=1792386264477068000,
        end_time_unix_nano=1792386264481087000,
        status=trace_pb2.Status(code=1),
        attributes=[
            KeyValue(
                key="payment.amount",
                value=AnyValue(double_value=999.98),
            )
        ],
    )

    resource_spans = trace_data_pb2.ResourceSpans()
    resource_spans.resource.attributes.add(
        key="service.name",
        value=AnyValue(string_value=service_name),
    )
    resource_spans.scope_spans.add().spans.append(span)

    request = trace_service_pb2.ExportTraceServiceRequest()
    request.resource_spans.append(resource_spans)
    return request


@pytest.mark.asyncio
async def test_export_accepts_valid_span(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock
    import backend.app.telemetry.otlp_receiver as receiver_module

    mock_session = MagicMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    monkeypatch.setattr(
        receiver_module,
        "AsyncSessionLocal",
        MagicMock(return_value=mock_session),
    )
    monkeypatch.setattr(
        receiver_module,
        "ingest_trace",
        AsyncMock(return_value=MagicMock()),
    )

    receiver = OtlpTraceReceiver()
    response = await receiver.Export(make_otlp_request(), FakeContext())

    assert response.partial_success.rejected_spans == 0
    assert response.partial_success.error_message == ""


@pytest.mark.asyncio
async def test_export_reports_span_with_missing_service_name():
    receiver = OtlpTraceReceiver()

    response = await receiver.Export(
        make_otlp_request(service_name=""),
        FakeContext(),
    )

    assert response.partial_success.rejected_spans == 1
    assert response.partial_success.rejected_spans == 1



@pytest.mark.asyncio
async def test_export_persists_valid_span_with_mocked_database(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock

    import backend.app.telemetry.otlp_receiver as receiver_module

    mock_session = MagicMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    mock_session_factory = MagicMock(return_value=mock_session)
    monkeypatch.setattr(
        receiver_module,
        "AsyncSessionLocal",
        mock_session_factory,
    )

    mock_ingest = AsyncMock(return_value=MagicMock())
    monkeypatch.setattr(receiver_module, "ingest_trace", mock_ingest)

    receiver = receiver_module.OtlpTraceReceiver()
    response = await receiver.Export(make_otlp_request(), FakeContext())

    assert response.partial_success.rejected_spans == 0
    mock_session_factory.assert_called_once()
    mock_ingest.assert_awaited_once()
    assert mock_ingest.await_args.args[0] is mock_session
    assert mock_ingest.await_args.args[1].service_name == "payment-service"

