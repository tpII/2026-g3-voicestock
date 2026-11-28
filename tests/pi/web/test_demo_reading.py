"""Exercise the demo catalog and stock API against an isolated database."""

from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from pi.catalog import CatalogService, Category, Product
from pi.movement_history import SQLiteMovementRecorder
from pi.operation_contract import ProductQuery, ResolutionStatus
from pi.operator.inventory import InventoryReader
from pi.operator.movements import MovementReader
from pi.product_catalog import ProductCatalog
from pi.storage import apply_migrations, connect, transaction
from pi.web.app import create_app

pytestmark = pytest.mark.anyio


def test_movement_filters_combine_in_history_and_preserve_all_matches(
    database: Path,
) -> None:
    with closing(connect(database)) as connection, transaction(connection):
        latest_id = None
        for product_id, delta, day in [
            ("zero", -1, 1),
            ("zero", -1, 3),
            ("original", -1, 2),
            ("zero", 1, 2),
            *[("zero", -1, 2)] * 51,
        ]:
            recorded_at = datetime(2026, 1, day, 23, 59, tzinfo=UTC)
            recorder = SQLiteMovementRecorder(
                connection, clock=lambda moment=recorded_at: moment
            )
            latest_id = recorder.record(
                product_id=product_id,
                delta=delta,
                unit="unit",
                quantity_before=8,
                quantity_after=8 + delta,
                origin="manual_adjustment",
                cause={"reason": "Test"},
            ).movement.movement_id

    reader = MovementReader(database)
    matches = reader.list_movements("zero", "remove", "2026-01-02", "2026-01-02")
    assert len({row["movement_id"] for row in matches}) == len(matches) == 51
    assert matches[0]["movement_id"] == latest_id
    assert all(
        row["product_id"] == "zero"
        and row["variant"] == "Zero"
        and row["delta"] == -1
        and str(row["recorded_at"]).startswith("2026-01-02")
        for row in matches
    )
    assert reader.list_movements("original", "add") == []


def test_movement_keeps_retired_product_details_and_original_operation_id(
    database: Path,
) -> None:
    with closing(connect(database)) as connection, transaction(connection):
        SQLiteMovementRecorder(connection).record(
            product_id="retired",
            delta=-1,
            unit="unit",
            quantity_before=6,
            quantity_after=5,
            origin="voice_operation",
            operation_id="original-operation",
            cause={"recognized_text": "Quitá un agua"},
        )

    assert ProductCatalog(database).list_products(name="agua") == []
    [movement] = MovementReader(database).list_movements(product_id="retired")
    assert movement["product"] == "Agua"
    assert movement["brand"] == "Marca B"
    assert movement["variant"] == "Sin gas"
    assert movement["presentation"] == "1 L"
    assert movement["operation_id"] == "original-operation"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "demo.sqlite3"
    connection = connect(path)
    apply_migrations(connection)
    catalog = CatalogService(connection)
    catalog.add_category(Category("gaseosas", "Gaseosas"))
    catalog.add_category(Category("agua", "Agua"))
    for product in (
        Product(
            "zero",
            "Cola",
            "gaseosas",
            brand="Marca A",
            variant="Zero",
            presentation="2 L",
        ),
        Product(
            "original",
            "Cola",
            "gaseosas",
            brand="Marca A",
            variant="Original",
            presentation="1 L",
        ),
        Product(
            "retired",
            "Agua",
            "agua",
            brand="Marca B",
            variant="Sin gas",
            presentation="1 L",
        ),
    ):
        catalog.add_product(product)
    connection.executemany(
        "INSERT INTO inventory_stock (product_id, quantity, unit) "
        "VALUES (?, ?, 'unit')",
        [("zero", 8), ("original", 2), ("retired", 0)],
    )
    catalog.retire_product("retired")
    connection.close()
    return path


@pytest.fixture
async def client(database: Path):
    app = create_app(
        operator_catalog_port=ProductCatalog(database),
        inventory_port=InventoryReader(database),
        movement_port=MovementReader(database),
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        yield client


async def test_catalog_search_and_empty_results(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/operator/catalog", params={"search": "zero"})
    assert response.status_code == 200
    assert [product["product_id"] for product in response.json()["products"]] == [
        "zero"
    ]
    assert response.json()["products"][0]["presentation"] == "2 L"
    empty = await client.get("/api/v1/operator/catalog", params={"search": "missing"})
    assert empty.json() == {"products": []}
    literal = await client.get("/api/v1/operator/catalog", params={"search": "%"})
    assert literal.json() == {"products": []}
    combined = await client.get(
        "/api/v1/operator/catalog",
        params={"name": "cola", "brand": "Marca A", "variant": "zero"},
    )
    assert combined.status_code == 200
    assert combined.json() == {
        "products": [
            {
                "product_id": "zero",
                "name": "Cola",
                "brand": "Marca A",
                "category": "Gaseosas",
                "variant": "Zero",
                "presentation": "2 L",
                "stock_unit": "unit",
            }
        ]
    }
    no_match = await client.get(
        "/api/v1/operator/catalog", params={"brand": "Marca A", "variant": "sin gas"}
    )
    assert no_match.json() == {"products": []}


async def test_inventory_filters_use_current_stock_and_reject_bad_range(
    client: httpx.AsyncClient, database: Path
) -> None:
    connection = connect(database)
    connection.execute(
        "UPDATE inventory_stock SET quantity = 11 WHERE product_id = 'zero'"
    )
    connection.close()
    response = await client.get(
        "/api/v1/operator/inventory",
        params={"search": "cola", "minimum": 10, "maximum": 12},
    )
    assert response.status_code == 200
    assert response.json() == {
        "inventory": [{"product_id": "zero", "quantity": 11, "unit": "unit"}]
    }
    empty = await client.get("/api/v1/operator/inventory", params={"minimum": 100})
    assert empty.json() == {"inventory": []}
    invalid = await client.get(
        "/api/v1/operator/inventory", params={"minimum": 10, "maximum": 2}
    )
    assert invalid.status_code == 422


async def test_reading_and_filtering_leave_stock_and_history_unchanged(
    client: httpx.AsyncClient, database: Path
) -> None:
    connection = connect(database)
    before = connection.execute(
        "SELECT product_id, quantity FROM inventory_stock ORDER BY product_id"
    ).fetchall()
    await client.get("/api/v1/operator/catalog", params={"search": "Marca A"})
    await client.get("/api/v1/operator/inventory", params={"minimum": 1, "maximum": 9})
    await client.get(
        "/api/v1/operator/movements",
        params={"product_id": "zero", "movement_type": "add"},
    )
    after = connection.execute(
        "SELECT product_id, quantity FROM inventory_stock ORDER BY product_id"
    ).fetchall()
    assert after == before
    assert connection.execute(
        "SELECT COUNT(*) FROM inventory_movements"
    ).fetchone() == (0,)
    connection.close()


async def test_movement_endpoint_preserves_history_and_returns_historical_balance(
    client: httpx.AsyncClient, database: Path
) -> None:
    with closing(connect(database)) as connection:
        with transaction(connection):
            movement = (
                SQLiteMovementRecorder(connection)
                .record(
                    product_id="zero",
                    delta=2,
                    unit="unit",
                    quantity_before=6,
                    quantity_after=8,
                    origin="manual_adjustment",
                    cause={"reason": "Test"},
                )
                .movement
            )
            connection.execute(
                "UPDATE inventory_stock SET quantity = 11 WHERE product_id = 'zero'"
            )
        before = connection.execute("SELECT * FROM inventory_movements").fetchall()
        response = await client.get(
            "/api/v1/operator/movements", params={"product_id": "zero"}
        )

        assert response.status_code == 200
        [row] = response.json()["movements"]
        assert row["movement_id"] == movement.movement_id
        assert row["quantity_after"] == 8
        assert (
            connection.execute("SELECT * FROM inventory_movements").fetchall() == before
        )
        assert connection.execute(
            "SELECT quantity FROM inventory_stock WHERE product_id = 'zero'"
        ).fetchone() == (11,)


def test_demo_readers_filter_without_changing_inventory(database: Path) -> None:
    catalog = ProductCatalog(database)
    inventory = InventoryReader(database)
    assert [row["product_id"] for row in catalog.list_products("zero")] == ["zero"]
    assert catalog.list_products("%") == []
    assert [
        row["product_id"]
        for row in catalog.list_products(
            name="cola",
            brand="marca a",
            category="gaseosas",
            variant="zero",
            presentation="2 L",
        )
    ] == ["zero"]
    assert catalog.list_products(brand="Marca A", presentation="9 L") == []
    assert catalog.list_products(name="%") == []
    assert inventory.list_inventory("cola", minimum=5, maximum=10) == [
        {"product_id": "zero", "quantity": 8, "unit": "unit"}
    ]
    assert inventory.list_inventory(minimum=50) == []
    connection = connect(database)
    assert connection.execute(
        "SELECT SUM(quantity) FROM inventory_stock"
    ).fetchone() == (10,)
    assert connection.execute(
        "SELECT COUNT(*) FROM inventory_movements"
    ).fetchone() == (0,)
    connection.close()


def test_catalog_listing_and_resolution_agree_on_active_products(
    database: Path,
) -> None:
    catalog = ProductCatalog(database)
    resolved = catalog.resolve(ProductQuery(name="cola", variant="zero"))
    assert resolved.status is ResolutionStatus.IDENTIFIED
    assert resolved.product == catalog.get_product("zero")
    assert resolved.product is not None
    assert [row["product_id"] for row in catalog.list_products(variant="zero")] == [
        resolved.product.product_id
    ]
    assert catalog.resolve(ProductQuery(name="cola")).status is (
        ResolutionStatus.AMBIGUOUS
    )
    assert catalog.list_products(name="agua") == []
    assert catalog.get_product("retired") is None
    assert catalog.resolve(ProductQuery(name="agua")).status is ResolutionStatus.UNKNOWN


def test_catalog_route_combines_product_filters(database: Path) -> None:
    app = create_app(operator_catalog_port=ProductCatalog(database))
    endpoint = next(
        route.endpoint
        for route in app.routes
        if getattr(route, "path", None) == "/api/v1/operator/catalog"
    )
    result = endpoint(name="cola", brand="marca a", variant="zero")
    assert [product["product_id"] for product in result["products"]] == ["zero"]
    assert endpoint(brand="marca a", presentation="9 L") == {"products": []}
