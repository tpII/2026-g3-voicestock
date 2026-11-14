"""Read the movement history for the isolated local web demo."""

from pathlib import Path

from pi.movement_history import MOVEMENT_COLUMNS, movement_from_row
from pi.storage import connect


class DemoMovementReader:
    """Open a short-lived connection for each demo history query."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path

    def list_movements(
        self,
        product_id: str | None = None,
        movement_type: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict[str, str | int | None]]:
        """Return filtered stored movements, newest first."""
        connection = connect(self._database_path)
        try:
            predicates = []
            parameters: list[str | int] = []
            if product_id:
                predicates.append("movement.product_id = ?")
                parameters.append(product_id)
            if movement_type == "add":
                predicates.append("movement.delta > 0")
            elif movement_type == "remove":
                predicates.append("movement.delta < 0")
            if date_from:
                predicates.append("substr(movement.recorded_at, 1, 10) >= ?")
                parameters.append(date_from)
            if date_to:
                predicates.append("substr(movement.recorded_at, 1, 10) <= ?")
                parameters.append(date_to)
            where = f"WHERE {' AND '.join(predicates)}" if predicates else ""
            rows = connection.execute(
                f"""
                SELECT {", ".join(f"movement.{column}" for column in MOVEMENT_COLUMNS)},
                       product.name, product.brand, product.variant,
                       product.presentation
                FROM inventory_movements AS movement
                JOIN catalog_products AS product USING (product_id)
                {where}
                ORDER BY movement.sequence DESC
                """,
                parameters,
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
                    "operation_id": movement.operation_id,
                    "recorded_at": movement.recorded_at.isoformat(),
                    "recognized_text": movement.cause.get("recognized_text"),
                }
            )
        return movements
