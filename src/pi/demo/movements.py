"""Read the movement history for the isolated local web demo."""

from contextlib import closing
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from pi.movement_history.queries import MovementQuery, SQLiteMovementHistory
from pi.product_catalog import ProductCatalog
from pi.storage import connect


class DemoMovementReader:
    """Open a short-lived connection for each demo history query."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path
        self._catalog = ProductCatalog(database_path)

    def list_movements(
        self,
        product_id: str | None = None,
        movement_type: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict[str, str | int | None]]:
        """Return filtered stored movements, newest first."""
        start = date.fromisoformat(date_from) if date_from else None
        end = date.fromisoformat(date_to) if date_to else None
        query = MovementQuery(
            product_id=product_id if product_id and product_id.strip() else None,
            movement_type=movement_type,
            recorded_from=datetime.combine(start, time.min, UTC) if start else None,
            # The web dates are inclusive; history uses an exclusive upper bound.
            recorded_to=(
                datetime.combine(end + timedelta(days=1), time.min, UTC)
                if end and end < date.max
                else None
            ),
            newest_first=True,
        )
        movements = []
        with closing(connect(self._database_path)) as connection:
            history = SQLiteMovementHistory(connection)
            while True:
                page = history.find_movements(query)
                product_ids = tuple(dict.fromkeys(m.product_id for m in page.movements))
                products = self._catalog.get_products_by_ids(product_ids)
                for movement in page.movements:
                    product = products.get(movement.product_id, {})
                    movements.append(
                        {
                            "movement_id": movement.movement_id,
                            "product_id": movement.product_id,
                            "product": product.get("name"),
                            "brand": product.get("brand"),
                            "variant": product.get("variant"),
                            "presentation": product.get("presentation"),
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
                if page.next_cursor is None:
                    break
                query = replace(query, cursor=page.next_cursor)
        return movements
