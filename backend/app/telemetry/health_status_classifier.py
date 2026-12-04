"""Evidence-based span classification for health verification."""


def classify_health_status(status, attributes):
    normalized = (status or "").upper()

    if normalized in ("OK", "ERROR"):
        return normalized

    if normalized != "UNSET":
        return "UNSET"

    attrs = attributes or {}

    # Infer HTTP outcomes only for server spans.
    if attrs.get("otel.span_kind") != 2:
        return "UNSET"

    codes = []

    for key in ("http.response.status_code", "http.status_code"):
        value = attrs.get(key)

        if value is None:
            continue

        if type(value) is int:
            code = value
        elif isinstance(value, str) and len(value) == 3 and value.isascii() and value.isdigit():
            code = int(value)
        else:
            return "UNSET"

        if not 100 <= code <= 599:
            return "UNSET"

        codes.append(code)

    if not codes or len(set(codes)) != 1:
        return "UNSET"

    code = codes[0]

    if 200 <= code < 300:
        return "OK"

    if 500 <= code < 600:
        return "ERROR"

    return "UNSET"