"""Local web demo with SQLite beverages and a fixed test-order button."""

import os

from pi.demo.database import (
    COCA_COLA_ZERO_ID,
    default_demo_database_path,
    open_demo_database,
)
from pi.demo.order import DemoInterpretationClient, DemoOrderGenerator
from pi.operation_contract import OperationValidator
from pi.operator.executor import InventoryExecutor
from pi.pending_operation import PendingOperationFlow
from pi.product_catalog import ProductCatalog
from pi.web.app import create_inventory_app
from pi.web.server import run_server
from pi.web.settings import WebServerSettings

DEFAULT_DEMO_HOST = "127.0.0.1"
DEFAULT_DEMO_PORT = 8124


def run_demo() -> None:
    """Start the isolated local database demo without GPIO, microphone or PC."""
    database_path = default_demo_database_path()
    connection = open_demo_database(database_path)
    flow: PendingOperationFlow | None = None
    try:
        catalog = ProductCatalog(database_path)
        validator = OperationValidator(catalog)
        coca_zero = catalog.get_product(COCA_COLA_ZERO_ID)
        if coca_zero is None:
            raise RuntimeError("the demo catalog is missing the test product")
        executor = InventoryExecutor(database_path)
        flow = PendingOperationFlow(
            DemoInterpretationClient(coca_zero),
            validator,
            executor=executor,
            result_lookup=executor,
        )
        app = create_inventory_app(
            flow,
            validator,
            database_path,
            demo_order_port=DemoOrderGenerator(flow),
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


def main() -> int:
    """Keep the original command name as an alias of voicestock-pi."""
    from pi.runtime import main as run

    return run()


if __name__ == "__main__":
    raise SystemExit(main())
