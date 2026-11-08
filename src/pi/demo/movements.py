"""Read the movement history for the isolated local web demo."""

from pathlib import Path

from pi.movement_history import MOVEMENT_COLUMNS, movement_from_row
from pi.storage import connect


class DemoMovementReader:
    """Open a short-lived connection for each demo history query."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path

    def list_movements(self) -> list[dict[str, str | int | None]]:
        """Return all stored movements, newest first, with product labels."""
        connection = connect(self._database_path)
        try:
            rows = connection.execute(
                f"""
                SELECT {", ".join(f"movement.{column}" for column in MOVEMENT_COLUMNS)},
                       product.name, product.brand, product.variant,
                       product.presentation
                FROM inventory_movements AS movement
                JOIN catalog_products AS product USING (product_id)
                ORDER BY movement.sequence DESC
                """
            ).fetchall()
        finally:
            connection.close()

        movements = []
        for row in rows:
            movement = movement_from_row(row[: len(MOVEMENT_COLUMNS)])
            product_name = row[len(MOVEMENT_COLUMNS)]
            brand = row[len(MOVEMENT_COLUMNS) + 1]
            variant = row[len(MOVEMENT_COLUMNS) + 2]
            presentation = row[len(MOVEMENT_COLUMNS) + 3]
            movements.append(
                {
                    "movement_id": movement.movement_id,
                    "product_id": movement.product_id,
                    "product": product_name,
                    "brand": brand,
                    "variant": variant,
                    "presentation": presentation,
                    "delta": movement.delta,
                    "unit": movement.unit,
                    "quantity_before": movement.quantity_before,
                    "quantity_after": movement.quantity_after,
                    "origin": movement.origin.value,
                    "recorded_at": movement.recorded_at.isoformat(),
                    "recognized_text": movement.cause.get("recognized_text"),
                }
            )
        return movements
