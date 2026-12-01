import logging
import os
import threading
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import JSONResponse
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.trace import Status, StatusCode
from pydantic import BaseModel, Field

from tracing import configure_tracing, get_tracer
from tracerca_logging import TraceRCAHandler
from tracerca_metrics import TraceRCAMetricReporter
from tracerca_recovery import RecoveryStore, RecoveryStoreError, verify_bearer_token

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("order-service")
logger.addHandler(TraceRCAHandler("order-service"))
metrics = TraceRCAMetricReporter("order-service")

configure_tracing("order-service")
tracer = get_tracer("order-service")

HTTPXClientInstrumentor().instrument()

app = FastAPI(
    title="TraceRCA Order Service",
    description="Instrumented order microservice for TraceRCA testing",
    version="0.1.0",
)

FastAPIInstrumentor.instrument_app(app)

def _validate_payment_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost"}
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise RuntimeError(
            "Payment URL must be a local HTTP origin without credentials, path, query, or fragment."
        )
    try:
        parsed.port
    except ValueError as exc:
        raise RuntimeError("Payment URL contains an invalid port.") from exc
    return value.strip().rstrip("/")


PAYMENT_SERVICE_URL_BASELINE = _validate_payment_url(
    os.getenv("PAYMENT_SERVICE_URL_BASELINE", "http://127.0.0.1:8002")
)
_payment_service_url = _validate_payment_url(
    os.getenv("PAYMENT_SERVICE_URL", PAYMENT_SERVICE_URL_BASELINE)
)
_payment_config_lock = threading.RLock()
_recovery_store = RecoveryStore()
_order_recovery_token = os.getenv("ORDER_SERVICE_RECOVERY_TOKEN")


def get_payment_service_url() -> str:
    with _payment_config_lock:
        return _payment_service_url


class OrderRequest(BaseModel):
    product_id: str = Field(min_length=1)
    quantity: int = Field(gt=0)


@app.get("/health")
async def health_check():
    logger.info("Health check requested")
    return {
        "service": "order-service",
        "status": "healthy",
    }


@app.get("/ready")
async def readiness_check():
    target = get_payment_service_url()
    try:
        async with httpx.AsyncClient(timeout=1.5, trust_env=False) as client:
            response = await client.get(f"{target}/health")
            response.raise_for_status()
        return {"service": "order-service", "status": "ready", "payment_dependency": "reachable"}
    except httpx.HTTPError:
        return JSONResponse(
            status_code=503,
            content={
                "service": "order-service",
                "status": "not_ready",
                "payment_dependency": "unreachable",
            },
        )


@app.post("/internal/recovery/restore-payment-dependency")
async def restore_payment_dependency(
    authorization: str | None = Header(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    global _payment_service_url

    try:
        verify_bearer_token(authorization, _order_recovery_token)

        def apply_restore():
            global _payment_service_url
            with _payment_config_lock:
                previous = _payment_service_url
                _payment_service_url = PAYMENT_SERVICE_URL_BASELINE
                return {
                    "status": "applied",
                    "config_revision": int(uuid4().int % (2**31)),
                    "changed": previous != _payment_service_url,
                }

        return _recovery_store.execute(
            service="order-service",
            action="restore_payment_dependency",
            idempotency_key=idempotency_key,
            apply=apply_restore,
        )
    except RecoveryStoreError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/orders")
async def create_order(order: OrderRequest):
    metrics.report("orders.requests", 1, {"stage": "received"})
    order_id = str(uuid4())
    amount = 499.99 * order.quantity

    logger.info(
        "Order request received product_id=%s quantity=%s order_id=%s",
        order.product_id,
        order.quantity,
        order_id,
    )

    with tracer.start_as_current_span("create-order") as span:
        span.set_attribute("order.id", order_id)
        span.set_attribute("order.quantity", order.quantity)

        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.post(
                    f"{get_payment_service_url()}/payments",
                    json={
                        "order_id": order_id,
                        "amount": amount,
                    },
                )
                response.raise_for_status()
                payment = response.json()

            logger.info(
                "Payment completed order_id=%s payment_id=%s",
                order_id,
                payment.get("payment_id", "unknown"),
            )

        except httpx.HTTPError as exc:
            metrics.report("orders.failures", 1, {"stage": "payment_request"})
            logger.exception(
                "Payment service request failed order_id=%s",
                order_id,
            )
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR))
            raise HTTPException(
                status_code=502,
                detail="Payment service request failed",
            ) from exc

    logger.info("Order created successfully order_id=%s", order_id)
    metrics.report("orders.success", 1, {"status": "created"})

    return {
        "order_id": order_id,
        "product_id": order.product_id,
        "quantity": order.quantity,
        "amount": amount,
        "status": "created",
        "payment": payment,
    }









