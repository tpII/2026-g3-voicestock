"""Local web demo with SQLite beverages and a fixed test-order button."""

import os

from pi.demo.catalog import DemoCatalogReader
from pi.demo.database import (
    COCA_COLA_ZERO_ID,
    default_demo_database_path,
    load_demo_products,
    open_demo_database,
)
from pi.demo.executor import DemoInventoryExecutor
from pi.demo.inventory import DemoInventoryReader
from pi.demo.manual import DemoManualOperationCreator
from pi.demo.movements import DemoMovementReader
from pi.demo.order import DemoInterpretationClient, DemoOrderGenerator
from pi.operation_contract import InMemoryProductResolver, OperationValidator
from pi.pending_operation import PendingOperationFlow
from pi.web.app import create_app
from pi.web.server import run_server
from pi.web.settings import WebServerSettings

DEFAULT_DEMO_HOST = "127.0.0.1"
DEFAULT_DEMO_PORT = 8124


def main() -> None:
    """Start the isolated local database demo without GPIO, microphone or PC."""
    database_path = default_demo_database_path()
    connection = open_demo_database(database_path)
    flow: PendingOperationFlow | None = None
    try:
        products = load_demo_products(connection)
        resolver = InMemoryProductResolver(products)
        validator = OperationValidator(resolver)
        coca_zero = next(
            product for product in products if product.product_id == COCA_COLA_ZERO_ID
        )
        flow = PendingOperationFlow(
            DemoInterpretationClient(coca_zero),
            validator,
            executor=DemoInventoryExecutor(database_path),
        )
        app = create_app(
            query_port=flow.query_port,
            resolution_port=flow.resolution_port,
            status_port=flow,
            demo_order_port=DemoOrderGenerator(flow),
            demo_catalog_port=DemoCatalogReader(database_path),
            demo_inventory_port=DemoInventoryReader(database_path),
            demo_movement_port=DemoMovementReader(database_path),
            demo_manual_operation_port=DemoManualOperationCreator(
                flow,
                validator,
                products,
            ),
        )
        settings = WebServerSettings(
            host=os.getenv("VOICESTOCK_DEMO_WEB_HOST", DEFAULT_DEMO_HOST),
            port=int(os.getenv("VOICESTOCK_DEMO_WEB_PORT", str(DEFAULT_DEMO_PORT))),
        )
        database_path = connection.execute("PRAGMA database_list").fetchone()[2]
        print(f"SQLite demo database: {database_path}")
        print(f"Web UI: http://{settings.host}:{settings.port}/", flush=True)
        run_server(settings, app=app)
    finally:
        if flow is not None:
            flow.close()
        connection.close()


if __name__ == "__main__":
    main()
