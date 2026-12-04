import pytest

from backend.app.telemetry.health_status_classifier import (
    classify_health_status,
)


@pytest.mark.parametrize("status,attributes,expected", [
    ("OK", {}, "OK"),
    ("ERROR", {}, "ERROR"),
    ("UNSET", {}, "UNSET"),
    ("UNSET", {"otel.span_kind": 2,
               "http.status_code": 200}, "OK"),
    ("UNSET", {"otel.span_kind": 2,
               "http.response.status_code": 201}, "OK"),
    ("UNSET", {"otel.span_kind": 2,
               "http.status_code": 503}, "ERROR"),
    ("UNSET", {"otel.span_kind": 1,
               "http.status_code": 200}, "UNSET"),
    ("UNSET", {"otel.span_kind": 2,
               "http.status_code": 404}, "UNSET"),
    ("UNSET", {"otel.span_kind": 2,
               "http.status_code": "invalid"}, "UNSET"),
    ("ERROR", {"otel.span_kind": 2,
               "http.status_code": 200}, "ERROR"),
    ("UNSET", {"otel.span_kind": 2,
               "http.status_code": 200,
               "http.response.status_code": 503}, "UNSET"),
])
def test_health_status_classification(
    status, attributes, expected
):
    assert classify_health_status(
        status, attributes
    ) == expected