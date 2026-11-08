"""FastAPI application for the Raspberry Pi operator UI.

This module builds the app. Pending-operation routes live in ``pi.web.api``
and only call application ports. Health and static files do not need those
ports, so the temporary ``voicestock-pi-web`` command can still start.
"""

from pathlib import Path
from typing import Protocol

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from pi.pending_operation import (
    OperationCycleQueryPort,
    PendingOperationQueryPort,
    PendingOperationResolutionPort,
)
from pi.web.api import register_exception_handlers, router

STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_FILE = STATIC_DIR / "index.html"


class DemoOrderPort(Protocol):
    """Test-only action made available by the local demo composition."""

    def generate_order(self) -> bool:
        """Create the canned order when the operation flow is idle."""


class DemoCatalogPort(Protocol):
    """Read catalog rows for the local demonstration page."""

    def list_products(self) -> list[dict[str, str | int]]:
        """Return demo products and their stock values."""


class DemoMovementPort(Protocol):
    """Read movement history for the isolated local demonstration."""

    def list_movements(self) -> list[dict[str, str | int | None]]:
        """Return recorded movements, newest first."""


def create_app(
    query_port: PendingOperationQueryPort | None = None,
    resolution_port: PendingOperationResolutionPort | None = None,
    status_port: OperationCycleQueryPort | None = None,
    demo_order_port: DemoOrderPort | None = None,
    demo_catalog_port: DemoCatalogPort | None = None,
    demo_movement_port: DemoMovementPort | None = None,
) -> FastAPI:
    """Build the web app and keep the ports for the versioned API."""
    if not INDEX_FILE.is_file():
        raise FileNotFoundError(f"web index was not found at {INDEX_FILE}")

    app = FastAPI(title="VoiceStock Web", version="0.5.0")
    app.state.query_port = query_port
    app.state.resolution_port = resolution_port
    app.state.status_port = status_port
    app.state.demo_order_port = demo_order_port
    app.state.demo_catalog_port = demo_catalog_port
    app.state.demo_movement_port = demo_movement_port
    register_exception_handlers(app)
    app.include_router(router)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Report that this HTTP server can answer. Not a readiness check."""
        return {"status": "ok"}

    @app.get("/")
    def index() -> FileResponse:
        """Serve the operator page. It talks to the HTTP API only."""
        return FileResponse(INDEX_FILE)

    @app.get("/api/v1/demo-mode")
    def read_demo_mode() -> dict[str, bool]:
        """Tell the shared page whether its local test control is available."""
        return {
            "enabled": demo_order_port is not None,
            "catalog_enabled": demo_catalog_port is not None,
            "movements_enabled": demo_movement_port is not None,
        }

    if demo_order_port is not None:

        @app.post("/api/v1/demo-order")
        def generate_demo_order() -> JSONResponse:
            """Generate the fixed order through the demo's real operation flow."""
            created = demo_order_port.generate_order()
            if not created:
                return JSONResponse(
                    status_code=409,
                    content={"status": "operation_in_progress"},
                )
            return JSONResponse(status_code=201, content={"status": "created"})

    if demo_catalog_port is not None:

        @app.get("/api/v1/demo/catalog")
        def read_demo_catalog() -> dict[str, list[dict[str, str | int]]]:
            """Read the local demo catalog from its SQLite database."""
            return {"products": demo_catalog_port.list_products()}

    if demo_movement_port is not None:

        @app.get("/api/v1/demo/movements")
        def read_demo_movements() -> dict[str, list[dict[str, str | int | None]]]:
            """Read the movement history without changing the database."""
            return {"movements": demo_movement_port.list_movements()}

    app.mount(
        "/static",
        StaticFiles(directory=STATIC_DIR),
        name="static",
    )
    return app
