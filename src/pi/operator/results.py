"""Read and insert terminal operation results inside the caller's transaction.

Inserts never commit. The confirmation executor opens the unit of work, and a
result is committed or rolled back together with the stock change it describes.
"""

import sqlite3

from pi.pending_operation.confirmation import StoredOperationResult
from pi.pending_operation.origin import PendingOperationOrigin
from pi.pending_operation.resolution import ResolvedAction

_COLUMNS = (
    "operation_id",
    "origin",
    "action",
    "status",
    "product_id",
    "catalog_operation",
    "quantity",
    "unit",
    "delta",
    "movement_id",
    "reason",
)


class ResultNotInTransaction(RuntimeError):
    """A terminal result was written outside the caller's unit of work."""


def find_operation_result(
    connection: sqlite3.Connection,
    operation_id: str,
) -> StoredOperationResult | None:
    """Return the terminal result stored for ``operation_id``, if any."""
    row = connection.execute(
        f"SELECT {', '.join(_COLUMNS)} FROM operation_results WHERE operation_id = ?",
        (operation_id,),
    ).fetchone()
    if row is None:
        return None
    values = dict(zip(_COLUMNS, row, strict=True))
    return StoredOperationResult(
        operation_id=values["operation_id"],
        origin=PendingOperationOrigin(values["origin"]),
        action=ResolvedAction(values["action"]),
        outcome=values["status"],
        product_id=values["product_id"],
        catalog_operation=values["catalog_operation"],
        quantity=values["quantity"],
        unit=values["unit"],
        delta=values["delta"],
        movement_id=values["movement_id"],
        reason=values["reason"],
    )


def insert_operation_result(
    connection: sqlite3.Connection,
    result: StoredOperationResult,
) -> None:
    """Insert one terminal result. The caller commits or rolls it back."""
    if not connection.in_transaction:
        raise ResultNotInTransaction(
            "store an operation result inside the caller's transaction"
        )
    connection.execute(
        f"INSERT INTO operation_results ({', '.join(_COLUMNS)}) "
        f"VALUES ({', '.join('?' for _ in _COLUMNS)})",
        (
            result.operation_id,
            result.origin.value,
            result.action.value,
            result.outcome.value,
            result.product_id,
            result.catalog_operation,
            result.quantity,
            result.unit,
            result.delta,
            result.movement_id,
            result.reason,
        ),
    )
