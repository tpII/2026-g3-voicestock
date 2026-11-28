"""FastAPI application for the Raspberry Pi operator UI.

This module builds the app. Pending-operation routes live in ``pi.web.api``
and only call application ports. Health and static files do not need those
ports, so the temporary ``voicestock-pi-web`` command can still start.
"""

from datetime import date
from pathlib import Path
from typing import Literal, Protocol

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from pi.catalog import CatalogSnapshotReader
from pi.pending_operation import (
    ManualOperationResult,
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

    def list_products(
        self,
        search: str | None = None,
        *,
        name: str | None = None,
        brand: str | None = None,
        category: str | None = None,
        variant: str | None = None,
        presentation: str | None = None,
    ) -> list[dict[str, str | None]]:
        """Return demo product identity fields."""


class DemoInventoryPort(Protocol):
    """Read current balances for the local demonstration."""

    def list_inventory(
        self,
        search: str | None = None,
        minimum: int | None = None,
        maximum: int | None = None,
    ) -> list[dict[str, str | int]]:
        """Return current stock values."""


class DemoMovementPort(Protocol):
    """Read movement history for the isolated local demonstration."""

    def list_movements(
        self,
        product_id: str | None = None,
        movement_type: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict[str, str | int | None]]:
        """Return recorded movements, newest first."""


class DemoManualOperationPort(Protocol):
    """Create a validated manual operation through the pending flow."""

    def create_manual_operation(
        self, product_id: str, operation: str, quantity: int, unit: str
    ) -> ManualOperationResult:
        """Return whether a manual operation was accepted for confirmation."""


class ManualOperationRequest(BaseModel):
    """Strict JSON body for the local demo's manual stock adjustment."""

    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1)
    operation: Literal["add_stock", "remove_stock"]
    quantity: StrictInt = Field(gt=0)
    unit: Literal["unit"]


def create_app(
    query_port: PendingOperationQueryPort | None = None,
    resolution_port: PendingOperationResolutionPort | None = None,
    status_port: OperationCycleQueryPort | None = None,
    catalog_port: CatalogSnapshotReader | None = None,
    demo_order_port: DemoOrderPort | None = None,
    demo_catalog_port: DemoCatalogPort | None = None,
    demo_inventory_port: DemoInventoryPort | None = None,
    demo_movement_port: DemoMovementPort | None = None,
    demo_manual_operation_port: DemoManualOperationPort | None = None,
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
    app.state.demo_inventory_port = demo_inventory_port
    app.state.demo_movement_port = demo_movement_port
    app.state.demo_manual_operation_port = demo_manual_operation_port
    app.state.catalog_port = catalog_port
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
            "inventory_enabled": demo_inventory_port is not None,
            "movements_enabled": demo_movement_port is not None,
            "manual_operation_enabled": demo_manual_operation_port is not None,
        }

    if demo_manual_operation_port is not None:

        @app.post("/api/v1/demo/manual-operation")
        def create_demo_manual_operation(
            request: ManualOperationRequest,
        ) -> JSONResponse:
            """Queue a manual adjustment for the usual operator confirmation."""
            result = demo_manual_operation_port.create_manual_operation(
                request.product_id,
                request.operation,
                request.quantity,
                request.unit,
            )
            if result.status == "operation_in_progress":
                return JSONResponse(status_code=409, content={"status": result.status})
            if result.status == "invalid_operation":
                return JSONResponse(
                    status_code=422,
                    content={"status": result.status, "detail": result.detail},
                )
            return JSONResponse(status_code=201, content={"status": result.status})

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
        def read_demo_catalog(
            search: str | None = None,
            name: str | None = None,
            brand: str | None = None,
            category: str | None = None,
            variant: str | None = None,
            presentation: str | None = None,
        ) -> dict[str, list[dict[str, str | None]]]:
            """Read the local demo catalog from its SQLite database."""
            return {
                "products": demo_catalog_port.list_products(
                    search,
                    name=name,
                    brand=brand,
                    category=category,
                    variant=variant,
                    presentation=presentation,
                )
            }

    if demo_inventory_port is not None:

        @app.get("/api/v1/demo/inventory")
        def read_demo_inventory(
            search: str | None = None,
            minimum: int | None = Query(default=None, ge=0),
            maximum: int | None = Query(default=None, ge=0),
        ) -> dict[str, list[dict[str, str | int]]]:
            """Read current stock through the inventory service."""
            if minimum is not None and maximum is not None and minimum > maximum:
                raise HTTPException(
                    status_code=422,
                    detail="minimum stock cannot exceed maximum stock",
                )
            return {
                "inventory": demo_inventory_port.list_inventory(
                    search,
                    minimum,
                    maximum,
                )
            }

    if demo_movement_port is not None:

        @app.get("/api/v1/demo/movements")
        def read_demo_movements(
            product_id: str | None = None,
            movement_type: str | None = None,
            date_from: str | None = None,
            date_to: str | None = None,
        ) -> dict[str, list[dict[str, str | int | None]]]:
            """Read the movement history without changing the database."""
            if movement_type not in (None, "add", "remove"):
                raise HTTPException(
                    status_code=422,
                    detail="movement_type must be 'add' or 'remove'",
                )
            try:
                start = None if date_from is None else date.fromisoformat(date_from)
                end = None if date_to is None else date.fromisoformat(date_to)
            except ValueError:
                raise HTTPException(
                    status_code=422,
                    detail="movement dates must use YYYY-MM-DD",
                ) from None
            if (start is not None and start.isoformat() != date_from) or (
                end is not None and end.isoformat() != date_to
            ):
                raise HTTPException(
                    status_code=422,
                    detail="movement dates must use YYYY-MM-DD",
                )
            if start is not None and end is not None and start > end:
                raise HTTPException(
                    status_code=422,
                    detail="date_from cannot be after date_to",
                )
            return {
                "movements": demo_movement_port.list_movements(
                    product_id,
                    movement_type,
                    date_from,
                    date_to,
                )
            }

    app.mount(
        "/static",
        StaticFiles(directory=STATIC_DIR),
        name="static",
    )
    return app
