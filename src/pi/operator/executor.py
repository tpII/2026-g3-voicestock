"""Apply one confirmed operation, or record why it did not change stock.

Confirmation is one SQLite transaction: read any previous result, apply the
delta, append the movement, store the confirmed result, then commit. A failure
before that commit leaves neither stock nor history behind. Cancellation and
deterministic business rejections are stored in the same table and do not
touch stock. A SQLite error is never rewritten as one of those rejections.
"""

import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path

from pi.inventory import (
    IncompatibleUnitError,
    InsufficientStockError,
    InventoryService,
    RetiredProductError,
    StockNotInitializedError,
    StockStatus,
    UnknownProductError,
)
from pi.movement_history import MovementOrigin, SQLiteMovementRecorder
from pi.operation_contract import ValidatedOperation
from pi.operator.results import find_operation_result, insert_operation_result
from pi.pending_operation.confirmation import (
    ConfirmationRequest,
    OperationOutcome,
    ResendKind,
    StoredOperationResult,
    classify_resend,
    stock_delta,
)
from pi.pending_operation.executor import ExecutionResult, ExecutionStatus
from pi.pending_operation.origin import PendingOperationOrigin
from pi.pending_operation.resolution import ResolvedAction
from pi.storage import connect, transaction

_BUSINESS_ERRORS = (
    InsufficientStockError,
    UnknownProductError,
    RetiredProductError,
    IncompatibleUnitError,
    StockNotInitializedError,
)
_REASONS = {
    InsufficientStockError: "insufficient_stock",
    UnknownProductError: "unknown_product",
    RetiredProductError: "retired_product",
    IncompatibleUnitError: "incompatible_unit",
    StockNotInitializedError: "stock_not_initialized",
}
_MANUAL_REASON = "Ajuste manual desde la aplicación web"


class InventoryExecutor:
    """Confirm, cancel, and replay terminal results in the runtime database."""

    def __init__(
        self,
        database_path: Path,
        *,
        probe: Callable[[str], None] | None = None,
    ) -> None:
        self._database_path = database_path
        self._probe = probe
        self._unresolved: set[str] = set()
        self._guard = threading.Lock()

    def find_result(self, operation_id: str) -> StoredOperationResult | None:
        """Read one terminal result. A SQLite error propagates to the caller."""
        connection = connect(self._database_path)
        try:
            return find_operation_result(connection, operation_id)
        finally:
            connection.close()

    def execute(self, operation: ConfirmationRequest) -> ExecutionResult:
        """Confirm ``operation`` once, or return the result already stored."""
        with self._guard:
            return self._attempt(operation, confirm=True)

    def cancel(self, operation: ConfirmationRequest) -> ExecutionResult:
        """Persist a cancellation without changing stock or history."""
        with self._guard:
            return self._attempt(operation, confirm=False)

    def _attempt(
        self,
        request: ConfirmationRequest,
        *,
        confirm: bool,
    ) -> ExecutionResult:
        action = ResolvedAction.CONFIRM if confirm else ResolvedAction.CANCEL
        if request.operation_id in self._unresolved:
            held = self._reconcile_hold(request, action)
            if held is not None:
                return held
        try:
            if confirm:
                return self._confirm(request)
            return self._cancel(request)
        except sqlite3.Error:
            return self._after_database_error(request, action)

    def _reconcile_hold(
        self,
        request: ConfirmationRequest,
        action: ResolvedAction,
    ) -> ExecutionResult | None:
        try:
            stored = self._recover(request.operation_id)
        except sqlite3.Error:
            return ExecutionResult(status=ExecutionStatus.UNCERTAIN)
        self._unresolved.discard(request.operation_id)
        if stored is None:
            return None
        return self._from_stored(stored, request, action)

    def _after_database_error(
        self,
        request: ConfirmationRequest,
        action: ResolvedAction,
    ) -> ExecutionResult:
        try:
            stored = self._recover(request.operation_id)
        except sqlite3.Error:
            self._unresolved.add(request.operation_id)
            return ExecutionResult(status=ExecutionStatus.UNCERTAIN)
        if stored is None:
            return ExecutionResult(status=ExecutionStatus.FAILED)
        self._unresolved.discard(request.operation_id)
        return self._from_stored(stored, request, action)

    def _recover(self, operation_id: str) -> StoredOperationResult | None:
        """Read the result after a database error. Tests replace this."""
        return self.find_result(operation_id)

    def _confirm(self, request: ConfirmationRequest) -> ExecutionResult:
        connection = connect(self._database_path)
        try:
            with transaction(connection):
                return self._confirm_within(connection, request)
        finally:
            connection.close()

    def _cancel(self, request: ConfirmationRequest) -> ExecutionResult:
        connection = connect(self._database_path)
        try:
            with transaction(connection):
                stored = find_operation_result(connection, request.operation_id)
                if stored is not None:
                    return self._from_stored(stored, request, ResolvedAction.CANCEL)
                result = _stored_result(
                    request,
                    action=ResolvedAction.CANCEL,
                    outcome=OperationOutcome.CANCELLED,
                    movement_id=None,
                    reason=None,
                )
                insert_operation_result(connection, result)
                self._step("after_result")
                return ExecutionResult(
                    status=ExecutionStatus.SUCCESS,
                    resolved_action=ResolvedAction.CANCEL,
                    durable=True,
                )
        finally:
            connection.close()

    def _confirm_within(
        self,
        connection: sqlite3.Connection,
        request: ConfirmationRequest,
    ) -> ExecutionResult:
        stored = find_operation_result(connection, request.operation_id)
        if stored is not None:
            return self._from_stored(stored, request, ResolvedAction.CONFIRM)

        validated = request.validated_operation
        delta = stock_delta(validated.operation, validated.quantity)
        origin = _movement_origin(request.origin)
        recorder = SQLiteMovementRecorder(connection)
        prior = recorder.find_by_causation(origin, request.operation_id)
        if prior is not None:
            if not _same_movement(prior, request, delta):
                return ExecutionResult(
                    status=ExecutionStatus.CONFLICT,
                    resolved_action=ResolvedAction.CONFIRM,
                    durable=True,
                )
            self._store_confirmed(connection, request, prior.movement_id)
            self._step("after_result")
            return ExecutionResult(
                status=ExecutionStatus.ALREADY_RESOLVED,
                resolved_action=ResolvedAction.CONFIRM,
                movement_id=prior.movement_id,
                durable=True,
            )

        inventory = InventoryService(connection)
        lookup = inventory.get_stock(validated.product_id)
        if lookup.status is StockStatus.UNKNOWN_PRODUCT:
            return self._reject(connection, request, "unknown_product")
        if lookup.status is not StockStatus.FOUND or lookup.level is None:
            return self._reject(connection, request, "stock_not_initialized")
        before = lookup.level
        try:
            after = inventory.apply_delta(validated.product_id, delta, validated.unit)
        except _BUSINESS_ERRORS as error:
            return self._reject(connection, request, _reason(error))
        self._step("after_apply")

        recorded = recorder.record(
            product_id=validated.product_id,
            delta=delta,
            unit=validated.unit,
            quantity_before=before.quantity,
            quantity_after=after.quantity,
            origin=origin,
            operation_id=(
                request.operation_id
                if origin is MovementOrigin.VOICE_OPERATION
                else None
            ),
            causation_key=request.operation_id,
            cause=_cause(request),
        )
        self._step("after_record")
        movement_id = recorded.movement.movement_id
        self._store_confirmed(connection, request, movement_id)
        self._step("after_result")
        return ExecutionResult(
            status=ExecutionStatus.SUCCESS,
            resolved_action=ResolvedAction.CONFIRM,
            movement_id=movement_id,
            durable=True,
        )

    def _reject(
        self,
        connection: sqlite3.Connection,
        request: ConfirmationRequest,
        reason: str,
    ) -> ExecutionResult:
        result = _stored_result(
            request,
            action=ResolvedAction.CONFIRM,
            outcome=OperationOutcome.REJECTED,
            movement_id=None,
            reason=reason,
        )
        insert_operation_result(connection, result)
        self._step("after_result")
        return ExecutionResult(
            status=ExecutionStatus.REJECTED,
            resolved_action=ResolvedAction.CONFIRM,
            reason=reason,
            durable=True,
        )

    def _store_confirmed(
        self,
        connection: sqlite3.Connection,
        request: ConfirmationRequest,
        movement_id: str,
    ) -> None:
        insert_operation_result(
            connection,
            _stored_result(
                request,
                action=ResolvedAction.CONFIRM,
                outcome=OperationOutcome.CONFIRMED,
                movement_id=movement_id,
                reason=None,
            ),
        )

    def _from_stored(
        self,
        stored: StoredOperationResult,
        request: ConfirmationRequest,
        action: ResolvedAction,
    ) -> ExecutionResult:
        if classify_resend(stored, request, action) is ResendKind.CONFLICT:
            return ExecutionResult(
                status=ExecutionStatus.CONFLICT,
                resolved_action=stored.action,
                durable=True,
            )
        if stored.outcome is OperationOutcome.REJECTED:
            return ExecutionResult(
                status=ExecutionStatus.REJECTED,
                resolved_action=ResolvedAction.CONFIRM,
                reason=stored.reason,
                durable=True,
            )
        return ExecutionResult(
            status=ExecutionStatus.ALREADY_RESOLVED,
            resolved_action=stored.action,
            movement_id=stored.movement_id,
            durable=True,
        )

    def _step(self, name: str) -> None:
        if self._probe is not None:
            self._probe(name)


def _stored_result(
    request: ConfirmationRequest,
    *,
    action: ResolvedAction,
    outcome: OperationOutcome,
    movement_id: str | None,
    reason: str | None,
) -> StoredOperationResult:
    validated = request.validated_operation
    return StoredOperationResult(
        operation_id=request.operation_id,
        origin=request.origin,
        action=action,
        outcome=outcome,
        product_id=validated.product_id,
        catalog_operation=validated.operation,
        quantity=validated.quantity,
        unit=validated.unit,
        delta=stock_delta(validated.operation, validated.quantity),
        movement_id=movement_id,
        reason=reason,
    )


def _movement_origin(origin: PendingOperationOrigin) -> MovementOrigin:
    if origin is PendingOperationOrigin.MANUAL:
        return MovementOrigin.MANUAL_ADJUSTMENT
    return MovementOrigin.VOICE_OPERATION


def _cause(request: ConfirmationRequest) -> dict[str, str]:
    if request.origin is PendingOperationOrigin.MANUAL:
        return {"reason": _MANUAL_REASON}
    return {"recognized_text": request.recognized_text}


def _same_movement(movement: object, request: ConfirmationRequest, delta: int) -> bool:
    validated: ValidatedOperation = request.validated_operation
    product_id = movement.product_id
    movement_delta = movement.delta
    unit = movement.unit
    operation_id = movement.operation_id
    if (
        product_id != validated.product_id
        or movement_delta != delta
        or unit != validated.unit
    ):
        return False
    if request.origin is PendingOperationOrigin.MANUAL:
        return operation_id is None
    return operation_id == request.operation_id


def _reason(error: Exception) -> str:
    for error_type, reason in _REASONS.items():
        if isinstance(error, error_type):
            return reason
    raise AssertionError(f"unexpected business error {error!r}")
