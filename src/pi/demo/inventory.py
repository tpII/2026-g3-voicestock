"""Read current stock through InventoryService for the local web demo."""

from pathlib import Path

from pi.inventory import InventoryService
from pi.product_catalog import ProductCatalog
from pi.storage import connect


class DemoInventoryReader:
    """Open a short-lived connection for each demo stock query."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path
        self._catalog = ProductCatalog(database_path)

    def list_inventory(
        self,
        search: str | None = None,
        minimum: int | None = None,
        maximum: int | None = None,
    ) -> list[dict[str, str | int]]:
        """Return balances matching product and quantity filters."""
        connection = connect(self._database_path)
        try:
            levels = InventoryService(connection).list_stock()
            matching_ids = (
                {row["product_id"] for row in self._catalog.list_products(search)}
                if search and search.strip()
                else None
            )
            return [
                {
                    "product_id": level.product_id,
                    "quantity": level.quantity,
                    "unit": level.unit,
                }
                for level in levels
                if (matching_ids is None or level.product_id in matching_ids)
                and (minimum is None or level.quantity >= minimum)
                and (maximum is None or level.quantity <= maximum)
            ]
        finally:
            connection.close()
