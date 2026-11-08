"""Apply confirmed demo operations to the isolated SQLite database."""

import sqlite3
from pathlib import Path

from pi.inventory import InventoryService, StockStatus
from pi.movement_history import MovementOrigin, SQLiteMovementRecorder
from pi.pending_operation.executor import ExecutionResult, ExecutionStatus
from pi.pending_operation.view import PendingOperationView
from pi.storage import connect, transaction

_DELTA_SIGN = {"agregar": 1, "quitar": -1}
_DISPLAY_UNITS = {"unidad": "unit", "unidades": "unit"}


class DemoInventoryExecutor:
    """Use the regular inventory and movement services for demo confirmations."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path

    def execute(self, operation: PendingOperationView) -> ExecutionResult:
        """Change the demo stock and append its movement atomically."""
        sign = _DELTA_SIGN.get(operation.operation)
        if sign is None:
            raise ValueError(f"unsupported demo operation {operation.operation!r}")
        delta = sign * operation.quantity
        unit = _DISPLAY_UNITS.get(operation.unit, operation.unit)

        connection = connect(self._database_path)
        try:
            with transaction(connection):
                product_id = _product_id_for_name(connection, operation.product)
                recorder = SQLiteMovementRecorder(connection)
                existing = recorder.find_by_causation(
                    MovementOrigin.VOICE_OPERATION,
                    operation.operation_id,
                )
                if existing is not None:
                    if (
                        existing.product_id != product_id
                        or existing.delta != delta
                        or existing.unit != unit
                    ):
                        raise ValueError(
                            "demo operation id was already recorded with another change"
                        )
                    return ExecutionResult(ExecutionStatus.SUCCESS)

                inventory = InventoryService(connection)
                lookup = inventory.get_stock(product_id)
                if lookup.status is not StockStatus.FOUND or lookup.level is None:
                    raise ValueError(f"stock is not initialized for {product_id!r}")

                before = lookup.level
                after = inventory.apply_delta(product_id, delta, unit)
                recorder.record(
                    product_id=product_id,
                    delta=delta,
                    unit=unit,
                    quantity_before=before.quantity,
                    quantity_after=after.quantity,
                    origin=MovementOrigin.VOICE_OPERATION,
                    operation_id=operation.operation_id,
                    causation_key=operation.operation_id,
                    cause={"recognized_text": operation.recognized_text},
                )
        finally:
            connection.close()

        return ExecutionResult(ExecutionStatus.SUCCESS)


def _product_id_for_name(connection: sqlite3.Connection, name: str) -> str:
    rows = connection.execute(
        "SELECT product_id FROM catalog_products WHERE name = ? AND retired = 0",
        (name,),
    ).fetchall()
    if len(rows) != 1:
        raise ValueError(f"demo product name {name!r} is not uniquely identified")
    return rows[0][0]
