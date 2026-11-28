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
from pi.operation_contract import OperationValidator
from pi.operator.inventory import InventoryReader
from pi.operator.manual import ManualOperationCreator
from pi.operator.movements import MovementReader
from pi.pending_operation import (
    ManualOperationResult,
    OperationCycleQueryPort,
    PendingOperationFlow,
    PendingOperationQueryPort,
    PendingOperationResolutionPort,
)
from pi.product_catalog import ProductCatalog
from pi.web.api import register_exception_handlers, router

STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_FILE = STATIC_DIR / "index.html"


class DemoOrderPort(Protocol):
    """Test-only action made available by the local demo composition."""

    def generate_order(self) -> bool:
        """Create the canned order when the operation flow is idle."""


class OperatorCatalogPort(Protocol):
    """Read catalog rows for the operator interface."""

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
        """Return operator product identity fields."""


class OperatorInventoryPort(Protocol):
    """Read current balances for the operator interface."""

    def list_inventory(
        self,
        search: str | None = None,
        minimum: int | None = None,
        maximum: int | None = None,
    ) -> list[dict[str, str | int]]:
        """Return current stock values."""


class OperatorMovementPort(Protocol):
    """Read movement history for the operator interface."""

    def list_movements(
        self,
        product_id: str | None = None,
        movement_type: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict[str, str | int | None]]:
        """Return recorded movements, newest first."""


class ManualOperationPort(Protocol):
    """Create a validated manual operation through the pending flow."""

    def create_manual_operation(
        self, product_id: str, operation: str, quantity: int, unit: str
    ) -> ManualOperationResult:
        """Return whether a manual operation was accepted for confirmation."""


class ManualOperationRequest(BaseModel):
    """Strict JSON body for the operator's manual stock adjustment."""

    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1)
    operation: Literal["add_stock", "remove_stock"]
    quantity: StrictInt = Field(gt=0)
    unit: Literal["unit"]


def create_inventory_app(
    flow: PendingOperationFlow,
    validator: OperationValidator,
    database_path: Path,
    *,
    catalog_port: CatalogSnapshotReader | None = None,
    demo_order_port: DemoOrderPort | None = None,
) -> FastAPI:
    """Attach the operator routes to the same SQLite file as the runtime."""
    catalog = ProductCatalog(database_path)
    return create_app(
        query_port=flow.query_port,
        resolution_port=flow.resolution_port,
        status_port=flow,
        catalog_port=catalog_port,
        demo_order_port=demo_order_port,
        operator_catalog_port=catalog,
        inventory_port=InventoryReader(database_path),
        movement_port=MovementReader(database_path),
        manual_operation_port=ManualOperationCreator(flow, validator, catalog),
    )


def create_app(
    query_port: PendingOperationQueryPort | None = None,
    resolution_port: PendingOperationResolutionPort | None = None,
    status_port: OperationCycleQueryPort | None = None,
    catalog_port: CatalogSnapshotReader | None = None,
    demo_order_port: DemoOrderPort | None = None,
    operator_catalog_port: OperatorCatalogPort | None = None,
    inventory_port: OperatorInventoryPort | None = None,
    movement_port: OperatorMovementPort | None = None,
    manual_operation_port: ManualOperationPort | None = None,
) -> FastAPI:
    """Build the web app and keep the ports for the versioned API."""
    if not INDEX_FILE.is_file():
        raise FileNotFoundError(f"web index was not found at {INDEX_FILE}")

    app = FastAPI(title="VoiceStock Web", version="0.5.0")
    app.state.query_port = query_port
    app.state.resolution_port = resolution_port
    app.state.status_port = status_port
    app.state.demo_order_port = demo_order_port
    app.state.operator_catalog_port = operator_catalog_port
    app.state.inventory_port = inventory_port
    app.state.movement_port = movement_port
    app.state.manual_operation_port = manual_operation_port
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

    @app.get("/api/v1/demo-mode", include_in_schema=False)
    @app.get("/api/v1/operator/capabilities")
    def read_operator_capabilities() -> dict[str, bool]:
        """Report the available operator features and demo controls."""
        return {
            "enabled": demo_order_port is not None,
            "catalog_enabled": operator_catalog_port is not None,
            "inventory_enabled": inventory_port is not None,
            "movements_enabled": movement_port is not None,
            "manual_operation_enabled": manual_operation_port is not None,
        }

    if manual_operation_port is not None:

        @app.post("/api/v1/operator/manual-operation")
        def create_manual_operation(
            request: ManualOperationRequest,
        ) -> JSONResponse:
            """Queue a manual adjustment for the usual operator confirmation."""
            result = manual_operation_port.create_manual_operation(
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
            app.add_api_route(
                "/api/v1/demo/manual-operation",
                create_manual_operation,
                methods=["POST"],
                include_in_schema=False,
            )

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

    if operator_catalog_port is not None:

        @app.get("/api/v1/operator/catalog")
        def read_operator_catalog(
            search: str | None = None,
            name: str | None = None,
            brand: str | None = None,
            category: str | None = None,
            variant: str | None = None,
            presentation: str | None = None,
        ) -> dict[str, list[dict[str, str | None]]]:
            """Read the catalog of the selected runtime."""
            return {
                "products": operator_catalog_port.list_products(
                    search,
                    name=name,
                    brand=brand,
                    category=category,
                    variant=variant,
                    presentation=presentation,
                )
            }

        if demo_order_port is not None:
            app.add_api_route(
                "/api/v1/demo/catalog",
                read_operator_catalog,
                methods=["GET"],
                include_in_schema=False,
            )

    if inventory_port is not None:

        @app.get("/api/v1/operator/inventory")
        def read_inventory(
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
                "inventory": inventory_port.list_inventory(
                    search,
                    minimum,
                    maximum,
                )
            }

        if demo_order_port is not None:
            app.add_api_route(
                "/api/v1/demo/inventory",
                read_inventory,
                methods=["GET"],
                include_in_schema=False,
            )

    if movement_port is not None:

        @app.get("/api/v1/operator/movements")
        def read_movements(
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
                "movements": movement_port.list_movements(
                    product_id,
                    movement_type,
                    date_from,
                    date_to,
                )
            }

        if demo_order_port is not None:
            app.add_api_route(
                "/api/v1/demo/movements",
                read_movements,
                methods=["GET"],
                include_in_schema=False,
            )

    app.mount(
        "/static",
        StaticFiles(directory=STATIC_DIR),
        name="static",
    )
    return app
