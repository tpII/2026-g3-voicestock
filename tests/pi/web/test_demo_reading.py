"""Exercise the demo catalog and stock API against an isolated database."""

from pathlib import Path

import httpx
import pytest

from pi.demo.catalog import DemoCatalogReader
from pi.demo.inventory import DemoInventoryReader
from pi.demo.movements import DemoMovementReader
from pi.storage import apply_migrations, connect
from pi.web.app import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "demo.sqlite3"
    connection = connect(path)
    apply_migrations(connection)
    connection.executemany(
        "INSERT INTO catalog_products "
        "(product_id, name, brand, category, variant, presentation, "
        "stock_unit, retired) "
        "VALUES (?, ?, ?, ?, ?, ?, 'unit', ?)",
        [
            ("zero", "Cola", "Marca A", "Gaseosas", "Zero", "2 L", 0),
            ("original", "Cola", "Marca A", "Gaseosas", "Original", "1 L", 0),
            ("retired", "Agua", "Marca B", "Agua", "Sin gas", "1 L", 0),
        ],
    )
    connection.executemany(
        "INSERT INTO inventory_stock (product_id, quantity, unit) "
        "VALUES (?, ?, 'unit')",
        [("zero", 8), ("original", 2), ("retired", 5)],
    )
    connection.execute(
        "UPDATE catalog_products SET retired = 1 WHERE product_id = 'retired'"
    )
    connection.close()
    return path


@pytest.fixture
async def client(database: Path):
    app = create_app(
        demo_catalog_port=DemoCatalogReader(database),
        demo_inventory_port=DemoInventoryReader(database),
        demo_movement_port=DemoMovementReader(database),
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        yield client


async def test_catalog_search_and_empty_results(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/demo/catalog", params={"search": "zero"})
    assert response.status_code == 200
    assert [product["product_id"] for product in response.json()["products"]] == [
        "zero"
    ]
    assert response.json()["products"][0]["presentation"] == "2 L"
    empty = await client.get("/api/v1/demo/catalog", params={"search": "missing"})
    assert empty.json() == {"products": []}
    literal = await client.get("/api/v1/demo/catalog", params={"search": "%"})
    assert literal.json() == {"products": []}
    combined = await client.get(
        "/api/v1/demo/catalog",
        params={"name": "cola", "brand": "Marca A", "variant": "zero"},
    )
    assert [row["product_id"] for row in combined.json()["products"]] == ["zero"]
    no_match = await client.get(
        "/api/v1/demo/catalog", params={"brand": "Marca A", "variant": "sin gas"}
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
        "/api/v1/demo/inventory",
        params={"search": "cola", "minimum": 10, "maximum": 12},
    )
    assert response.status_code == 200
    assert response.json() == {
        "inventory": [{"product_id": "zero", "quantity": 11, "unit": "unit"}]
    }
    empty = await client.get("/api/v1/demo/inventory", params={"minimum": 100})
    assert empty.json() == {"inventory": []}
    invalid = await client.get(
        "/api/v1/demo/inventory", params={"minimum": 10, "maximum": 2}
    )
    assert invalid.status_code == 422


async def test_reading_and_filtering_leave_stock_and_history_unchanged(
    client: httpx.AsyncClient, database: Path
) -> None:
    connection = connect(database)
    before = connection.execute(
        "SELECT product_id, quantity FROM inventory_stock ORDER BY product_id"
    ).fetchall()
    await client.get("/api/v1/demo/catalog", params={"search": "Marca A"})
    await client.get("/api/v1/demo/inventory", params={"minimum": 1, "maximum": 9})
    await client.get(
        "/api/v1/demo/movements",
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


def test_demo_readers_filter_without_changing_inventory(database: Path) -> None:
    catalog = DemoCatalogReader(database)
    inventory = DemoInventoryReader(database)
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
    ).fetchone() == (15,)
    assert connection.execute(
        "SELECT COUNT(*) FROM inventory_movements"
    ).fetchone() == (0,)
    connection.close()


def test_catalog_route_combines_product_filters(database: Path) -> None:
    app = create_app(demo_catalog_port=DemoCatalogReader(database))
    endpoint = next(
        route.endpoint for route in app.routes if route.path == "/api/v1/demo/catalog"
    )
    result = endpoint(name="cola", brand="marca a", variant="zero")
    assert [product["product_id"] for product in result["products"]] == ["zero"]
    assert endpoint(brand="marca a", presentation="9 L") == {"products": []}
