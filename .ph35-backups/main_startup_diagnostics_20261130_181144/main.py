from contextlib import asynccontextmanager
from types import MappingProxyType
import logging

import grpc
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes.dashboard import router as dashboard_router
from .api.routes.rca import router as rca_router
from .api.routes.health import router as health_router
from .api.routes.telemetry import router as telemetry_router
from .api.routes.remediation_approvals import (
    router as remediation_approvals_router,
)
from .api.routes.remediation_executions import (
    router as remediation_executions_router,
)
from .api.routes.remediation_health import (
    router as remediation_health_router,
)
from .api.routes.remediation_rollbacks import (
    router as remediation_rollbacks_router,
)
from .cache.dependencies import redis_client
from .core.config import settings
from .telemetry.real_recovery_composition import create_configured_real_recovery_handler
from .telemetry.real_rollback_composition import create_configured_real_rollback_handler
from .telemetry.recovery_service_client import RecoveryServiceConfigurationError

logger = logging.getLogger(__name__)
from .db.neo4j import neo4j_connection
from .telemetry.otlp_receiver import OtlpTraceReceiver
from .telemetry.tracing import configure_tracing
from opentelemetry.proto.collector.trace.v1 import (
    trace_service_pb2_grpc,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown resources."""
    configure_tracing(settings.otel_service_name)

    # Construct only trusted, fixed service adapters at application startup.
    # Missing or invalid configuration leaves real execution unavailable.
    try:
        real_handler = create_configured_real_recovery_handler(settings)
        app.state.execution_handler_registry = MappingProxyType({
            "real_service_recovery": real_handler,
        })
        logger.info("Real service recovery handler registered.")
    except (
        RecoveryServiceConfigurationError,
        ValueError,
        TypeError,
    ) as exc:
        app.state.execution_handler_registry = MappingProxyType({})
        logger.error(
            "Real service recovery is unavailable; execution is fail-closed (%s).",
            type(exc).__name__,
        )

    rollback_adapters = ()
    app.state.rollback_handler_registry = MappingProxyType({})
    try:
        rollback_handler, rollback_adapters = (
            await create_configured_real_rollback_handler(settings)
        )
        app.state.rollback_handler_registry = MappingProxyType({
            "real_service_recovery": rollback_handler,
        })
        logger.info("Real service rollback handler registered.")
    except (
        RecoveryServiceConfigurationError,
        ValueError,
        TypeError,
    ) as exc:
        app.state.rollback_handler_registry = MappingProxyType({})
        logger.error(
            "Real service rollback is unavailable; execution is fail-closed (%s).",
            type(exc).__name__,
        )

    otlp_server = None

    if settings.otel_receiver_enabled:
        otlp_server = grpc.aio.server()
        trace_service_pb2_grpc.add_TraceServiceServicer_to_server(
            OtlpTraceReceiver(),
            otlp_server,
        )

        port = otlp_server.add_insecure_port("127.0.0.1:4317")
        if port == 0:
            raise RuntimeError(
                "Could not bind OTLP receiver to 127.0.0.1:4317"
            )

    await redis_client.connect()
    await neo4j_connection.connect()

    try:
        if otlp_server is not None:
            await otlp_server.start()
            app.state.otlp_server = otlp_server

        yield
    finally:
        if otlp_server is not None:
            await otlp_server.stop(grace=5)

        for adapter in rollback_adapters:
            await adapter.aclose()

        await neo4j_connection.close()
        await redis_client.close()
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Distributed OpenTelemetry Multi-Layer Causal Inference "
        "& Auto-Healing Engine"
    ),
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(rca_router)
app.include_router(health_router)
app.include_router(telemetry_router)
app.include_router(dashboard_router)
# Remediation APIs
app.include_router(remediation_approvals_router)
app.include_router(remediation_executions_router)
app.include_router(remediation_health_router)
app.include_router(remediation_rollbacks_router)
