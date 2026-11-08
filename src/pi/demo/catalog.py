"""Read catalog and stock rows for the local demo's catalog page."""

from pathlib import Path

from pi.storage import connect


class DemoCatalogReader:
    """Open a short-lived SQLite connection for each local demo catalog query."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path

    def list_products(self) -> list[dict[str, str | int]]:
        """Return active demo beverages and their current stored quantities."""
        connection = connect(self._database_path)
        try:
            rows = connection.execute(
                """
                SELECT product.product_id, product.name, product.brand,
                       product.category, product.variant, product.presentation,
                       product.stock_unit, stock.quantity
                FROM catalog_products AS product
                JOIN inventory_stock AS stock USING (product_id)
                WHERE product.retired = 0
                ORDER BY product.category, product.brand, product.variant,
                         product.presentation
                """
            ).fetchall()
        finally:
            connection.close()

        return [
            {
                "product_id": row[0],
                "name": row[1],
                "brand": row[2],
                "category": row[3],
                "variant": row[4],
                "presentation": row[5],
                "stock_unit": row[6],
                "quantity": row[7],
            }
            for row in rows
        ]
