"""Exercise the manual form route and shared resolution against SQLite."""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from threading import Barrier

import pytest

from pi.catalog import CatalogService, Category, Product
from pi.demo.executor import DemoInventoryExecutor
from pi.demo.manual import DemoManualOperationCreator
from pi.demo.order import DemoInterpretationClient
from pi.operation_contract import (
    CatalogProduct,
    InMemoryProductResolver,
    OperationValidator,
)
from pi.pending_operation import PendingOperationFlow
from pi.product_catalog import ProductCatalog
from pi.storage import apply_migrations, connect
from pi.web.api import cancel_pending_operation, confirm_pending_operation
from pi.web.app import ManualOperationRequest, create_app

PRODUCT = CatalogProduct("cola", "Cola", brand="Marca A")


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "manual.sqlite3"
    with closing(connect(path)) as connection:
        apply_migrations(connection)
        catalog = CatalogService(connection)
        catalog.add_category(Category("gaseosas", "Gaseosas"))
        catalog.add_product(
            Product(PRODUCT.product_id, PRODUCT.name, "gaseosas", brand=PRODUCT.brand)
        )
        connection.execute(
            "INSERT INTO inventory_stock (product_id, quantity, unit) "
            "VALUES (?, 8, 'unit')",
            (PRODUCT.product_id,),
        )
    return path


@contextmanager
def manual_form(database: Path, catalog_product: CatalogProduct = PRODUCT):
    catalog = ProductCatalog(database)
    resolver = (
        catalog
        if catalog_product == PRODUCT
        else InMemoryProductResolver((catalog_product,))
    )
    validator = OperationValidator(resolver)
    flow = PendingOperationFlow(
        DemoInterpretationClient(PRODUCT),
        validator,
        executor=DemoInventoryExecutor(database),
    )
    try:
        app = create_app(
            query_port=flow.query_port,
            resolution_port=flow.resolution_port,
            status_port=flow,
            demo_manual_operation_port=DemoManualOperationCreator(
                flow, validator, catalog
            ),
        )
        route = next(
            route
            for route in app.routes
            if getattr(route, "path", None) == "/api/v1/demo/manual-operation"
        )

        def submit(quantity: int = 2):
            return route.endpoint(
                ManualOperationRequest(
                    product_id=PRODUCT.product_id,
                    operation="add_stock",
                    quantity=quantity,
                    unit="unit",
                )
            )

        yield flow, submit
    finally:
        flow.close()


@pytest.fixture
def form(database: Path) -> Iterator:
    with manual_form(database) as form:
        yield form


def read_inventory(database: Path) -> tuple[int, list[tuple]]:
    with closing(connect(database)) as connection:
        stock = connection.execute(
            "SELECT quantity FROM inventory_stock WHERE product_id = ?",
            (PRODUCT.product_id,),
        ).fetchone()[0]
        movements = connection.execute(
            "SELECT origin, operation_id, causation_key, delta FROM inventory_movements"
        ).fetchall()
    return stock, movements


def test_manual_form_rejects_unit_incompatible_with_catalog(database: Path) -> None:
    # The request is valid for the HTTP schema, but the catalog rejects this unit.
    with manual_form(database, replace(PRODUCT, units=("box",))) as (flow, submit):
        response = submit()

        assert response.status_code == 422
        body = json.loads(response.body)
        assert body["status"] == "invalid_operation"
        assert "not counted in 'unit'" in body["detail"]
        assert flow.query_port.get_current() is None
        assert read_inventory(database) == (8, [])


def test_confirmed_manual_operation_preserves_origin(database: Path, form) -> None:
    flow, submit = form
    assert submit().status_code == 201
    pending = flow.query_port.get_current()
    assert pending is not None

    response = confirm_pending_operation(pending.operation_id, flow.resolution_port)

    assert response.status_code == 200
    assert flow.query_port.get_current() is None
    assert read_inventory(database) == (
        10,
        [("manual_adjustment", None, pending.operation_id, 2)],
    )


def test_simultaneous_manual_requests_create_only_one_pending(
    database: Path, form
) -> None:
    flow, submit = form
    start = Barrier(2, timeout=5)

    def request(quantity: int) -> tuple[int, int]:
        start.wait()
        return quantity, submit(quantity).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = dict(pool.map(request, (2, 3)))

    assert sorted(outcomes.values()) == [201, 409]
    pending = flow.query_port.get_current()
    assert pending is not None
    assert outcomes[pending.quantity] == 201
    assert read_inventory(database) == (8, [])


def test_preparing_and_canceling_leave_inventory_unchanged(
    database: Path, form
) -> None:
    flow, submit = form
    assert submit().status_code == 201
    pending = flow.query_port.get_current()
    assert pending is not None
    assert read_inventory(database) == (8, [])

    response = cancel_pending_operation(pending.operation_id, flow.resolution_port)

    assert response.status_code == 200
    assert flow.query_port.get_current() is None
    assert read_inventory(database) == (8, [])
