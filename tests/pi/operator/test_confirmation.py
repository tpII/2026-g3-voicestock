"""Durable confirmation, cancellation, rejection, and replay."""

import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pi.catalog import CatalogService, Category, Product
from pi.demo.order import DemoInterpretationClient
from pi.inventory import InventoryService
from pi.movement_history import MovementOrigin, SQLiteMovementRecorder
from pi.operation_contract import (
    CatalogProduct,
    InMemoryProductResolver,
    OperationValidator,
    ValidatedOperation,
)
from pi.operator.executor import InventoryExecutor
from pi.pending_operation import PendingOperationFlow
from pi.pending_operation.confirmation import ConfirmationRequest
from pi.pending_operation.origin import PendingOperationOrigin
from pi.pending_operation.resolution import ResolutionStatus, ResolvedAction
from pi.storage import apply_migrations, connect, transaction
from pi.web.app import create_app

PRODUCT = CatalogProduct("cola", "Cola")


def database(tmp_path: Path, quantity: int = 8) -> Path:
    path = tmp_path / "voicestock.sqlite3"
    with closing(connect(path)) as connection:
        apply_migrations(connection)
        catalog = CatalogService(connection)
        catalog.add_category(Category("gaseosas", "Gaseosas"))
        catalog.add_product(Product("cola", "Cola", "gaseosas"))
        connection.execute(
            "INSERT INTO inventory_stock (product_id, quantity, unit) "
            "VALUES (?, ?, 'unit')",
            ("cola", quantity),
        )
    return path


def request(
    *,
    operation_id: str = "op-1",
    origin: PendingOperationOrigin = PendingOperationOrigin.VOICE,
    operation: str = "add_stock",
    quantity: int = 2,
    recognized_text: str = "sumá dos",
) -> ConfirmationRequest:
    return ConfirmationRequest(
        operation_id=operation_id,
        origin=origin,
        recognized_text=recognized_text,
        validated_operation=ValidatedOperation(
            operation=operation,
            product_id="cola",
            product_name="Cola",
            quantity=quantity,
            unit="unit",
        ),
    )


def snapshot(path: Path) -> tuple[int, list[tuple], list[tuple]]:
    with closing(connect(path)) as connection:
        stock = connection.execute(
            "SELECT quantity FROM inventory_stock WHERE product_id = 'cola'"
        ).fetchone()[0]
        movements = connection.execute(
            "SELECT origin, operation_id, causation_key, delta FROM inventory_movements"
        ).fetchall()
        results = connection.execute(
            "SELECT operation_id, origin, action, status, movement_id, reason "
            "FROM operation_results"
        ).fetchall()
    return stock, movements, results


def flow_for(
    path: Path,
    *,
    ids: list[str] | None = None,
    executor: InventoryExecutor | None = None,
) -> PendingOperationFlow:
    remaining = list(ids or ["voice-1"])
    chosen = executor or InventoryExecutor(path)
    return PendingOperationFlow(
        DemoInterpretationClient(PRODUCT),
        OperationValidator(InMemoryProductResolver((PRODUCT,))),
        chosen,
        operation_id_factory=lambda: remaining.pop(0),
        result_lookup=chosen,
    )


def queue_manual(
    flow: PendingOperationFlow,
    *,
    operation: str = "add_stock",
    quantity: int = 2,
) -> str:
    assert flow.try_create_manual_pending(
        ValidatedOperation(
            operation=operation,
            product_id="cola",
            product_name="Cola",
            quantity=quantity,
            unit="unit",
        )
    )
    current = flow.query_port.get_current()
    assert current is not None
    return current.operation_id


def test_confirm_applies_one_delta_and_stores_the_movement(tmp_path: Path) -> None:
    path = database(tmp_path)
    executor = InventoryExecutor(path)

    result = executor.execute(request())

    stock, movements, results = snapshot(path)
    assert result.status.value == "success"
    assert result.movement_id
    assert stock == 10
    assert movements == [("voice_operation", "op-1", "op-1", 2)]
    assert results == [
        ("op-1", "voice", "confirm", "confirmed", result.movement_id, None)
    ]


def test_confirm_resend_does_not_apply_another_delta(tmp_path: Path) -> None:
    path = database(tmp_path)
    executor = InventoryExecutor(path)
    first = executor.execute(request())

    second = executor.execute(request())

    stock, movements, results = snapshot(path)
    assert first.status.value == "success"
    assert second.status.value == "already_resolved"
    assert second.movement_id == first.movement_id
    assert stock == 10
    assert len(movements) == 1
    assert len(results) == 1


def test_incompatible_confirm_conflicts_without_a_second_delta(tmp_path: Path) -> None:
    path = database(tmp_path)
    executor = InventoryExecutor(path)
    executor.execute(request())

    conflict = executor.execute(request(quantity=4))

    stock, movements, _results = snapshot(path)
    assert conflict.status.value == "conflict"
    assert conflict.resolved_action == ResolvedAction.CONFIRM
    assert stock == 10
    assert len(movements) == 1


def test_voice_and_manual_ids_are_not_the_same_operation(tmp_path: Path) -> None:
    path = database(tmp_path)
    executor = InventoryExecutor(path)
    executor.execute(request(operation_id="shared"))

    conflict = executor.execute(
        request(operation_id="shared", origin=PendingOperationOrigin.MANUAL, quantity=1)
    )

    stock, movements, results = snapshot(path)
    assert conflict.status.value == "conflict"
    assert stock == 10
    assert movements == [("voice_operation", "shared", "shared", 2)]
    assert [row[1] for row in results] == ["voice"]


def test_cancel_persists_without_stock_or_history(tmp_path: Path) -> None:
    path = database(tmp_path)
    operation = flow_for(path, ids=["manual-1"])
    try:
        operation_id = queue_manual(operation)
        cancelled = operation.resolution_port.cancel(operation_id)
        confirmed = operation.resolution_port.confirm(operation_id)
    finally:
        operation.close()

    stock, movements, results = snapshot(path)
    assert cancelled.status is ResolutionStatus.SUCCESS
    assert cancelled.resolved_action is ResolvedAction.CANCEL
    assert confirmed.status is ResolutionStatus.CONFLICT
    assert confirmed.resolved_action is ResolvedAction.CANCEL
    assert stock == 8
    assert movements == []
    assert results == [("manual-1", "manual", "cancel", "cancelled", None, None)]


def test_cancel_resend_returns_the_stored_cancellation(tmp_path: Path) -> None:
    path = database(tmp_path)
    operation = flow_for(path, ids=["manual-1"])
    try:
        operation_id = queue_manual(operation)
        operation.resolution_port.cancel(operation_id)
        again = operation.resolution_port.cancel(operation_id)
    finally:
        operation.close()

    assert again.status is ResolutionStatus.ALREADY_RESOLVED
    assert again.resolved_action is ResolvedAction.CANCEL
    assert snapshot(path)[0] == 8


def test_insufficient_stock_rejects_without_a_movement_and_releases_the_flow(
    tmp_path: Path,
) -> None:
    path = database(tmp_path, quantity=1)
    operation = flow_for(path, ids=["manual-1", "manual-2"])
    try:
        operation_id = queue_manual(operation, operation="remove_stock", quantity=5)
        rejected = operation.resolution_port.confirm(operation_id)
        assert operation.query_port.get_current() is None
        assert operation.get_status().pending_operation is None
        assert queue_manual(operation, quantity=1)
    finally:
        operation.close()

    stock, movements, results = snapshot(path)
    assert rejected.status is ResolutionStatus.REJECTED
    assert rejected.reason == "insufficient_stock"
    assert stock == 1
    assert movements == []
    assert results == [
        ("manual-1", "manual", "confirm", "rejected", None, "insufficient_stock")
    ]


def test_rejected_resend_stays_rejected(tmp_path: Path) -> None:
    path = database(tmp_path, quantity=1)
    executor = InventoryExecutor(path)
    removal = request(operation="remove_stock", quantity=5, recognized_text="")

    first = executor.execute(removal)
    second = executor.execute(removal)

    assert first.status.value == "rejected"
    assert second.status.value == "rejected"
    assert second.reason == "insufficient_stock"
    assert snapshot(path)[0] == 1
    assert snapshot(path)[1] == []


def test_stale_id_does_not_change_stock(tmp_path: Path) -> None:
    path = database(tmp_path)
    operation = flow_for(path, ids=["current-id"])
    try:
        current_id = queue_manual(operation)
        stale = operation.resolution_port.confirm("old-id")
        current = operation.query_port.get_current()
    finally:
        operation.close()

    assert stale.status is ResolutionStatus.STALE_OPERATION
    assert stale.operation_id == "old-id"
    assert current is not None
    assert current.operation_id == current_id
    assert snapshot(path) == (8, [], [])


def test_runtime_error_between_steps_rolls_the_transaction_back(tmp_path: Path) -> None:
    path = database(tmp_path)

    def fail_after_apply(step: str) -> None:
        if step == "after_apply":
            raise RuntimeError("history write failed")

    executor = InventoryExecutor(path, probe=fail_after_apply)
    operation = flow_for(path, ids=["manual-1"], executor=executor)
    try:
        operation_id = queue_manual(operation)
        failed = operation.resolution_port.confirm(operation_id)
        pending = operation.query_port.get_current()
    finally:
        operation.close()

    assert failed.status is ResolutionStatus.EXECUTION_FAILED
    assert pending is not None
    assert snapshot(path) == (8, [], [])


def test_sqlite_error_is_not_stored_as_a_business_rejection(tmp_path: Path) -> None:
    path = database(tmp_path)
    state = {"raised": False}

    def fail_once(step: str) -> None:
        if step == "after_record" and not state["raised"]:
            state["raised"] = True
            raise sqlite3.OperationalError("disk I/O error")

    executor = InventoryExecutor(path, probe=fail_once)
    operation = flow_for(path, ids=["manual-1"], executor=executor)
    try:
        operation_id = queue_manual(operation)
        failed = operation.resolution_port.confirm(operation_id)
        assert snapshot(path) == (8, [], [])
        retried = operation.resolution_port.confirm(operation_id)
    finally:
        operation.close()

    assert failed.status is ResolutionStatus.EXECUTION_FAILED
    assert retried.status is ResolutionStatus.SUCCESS
    assert snapshot(path)[0] == 10
    assert len(snapshot(path)[1]) == 1
    assert snapshot(path)[2][0][3] == "confirmed"


def test_unreadable_sqlite_blocks_a_second_execution_until_reconciled(
    tmp_path: Path,
) -> None:
    path = database(tmp_path)

    class Unreadable(InventoryExecutor):
        def __init__(self, database_path: Path) -> None:
            super().__init__(database_path, probe=self._fail_once)
            self.failures = 0
            self.recoveries = 0

        def _fail_once(self, step: str) -> None:
            if step == "after_apply" and self.failures == 0:
                self.failures += 1
                raise sqlite3.OperationalError("commit failed")

        def _recover(self, operation_id: str):
            self.recoveries += 1
            if self.recoveries < 3:
                raise sqlite3.OperationalError("unable to read operation result")
            return super()._recover(operation_id)

    executor = Unreadable(path)
    operation = flow_for(path, ids=["manual-1"], executor=executor)
    try:
        operation_id = queue_manual(operation)
        unknown = operation.resolution_port.confirm(operation_id)
        blocked = operation.resolution_port.confirm(operation_id)
        assert snapshot(path) == (8, [], [])
        reconciled = operation.resolution_port.confirm(operation_id)
        pending = operation.query_port.get_current()
    finally:
        operation.close()

    assert unknown.status is ResolutionStatus.OUTCOME_UNKNOWN
    assert blocked.status is ResolutionStatus.OUTCOME_UNKNOWN
    assert executor.failures == 1
    assert reconciled.status is ResolutionStatus.SUCCESS
    assert pending is None
    assert snapshot(path)[0] == 10


def test_concurrent_executors_apply_one_delta(tmp_path: Path) -> None:
    path = database(tmp_path)
    started = threading.Event()
    release = threading.Event()

    def block_after_apply(step: str) -> None:
        if step == "after_apply":
            started.set()
            assert release.wait(2)

    first = InventoryExecutor(path, probe=block_after_apply)
    second = InventoryExecutor(path)
    results: list[str] = []

    def run(executor: InventoryExecutor) -> None:
        results.append(executor.execute(request()).status.value)

    earlier = threading.Thread(target=run, args=(first,))
    later = threading.Thread(target=run, args=(second,))
    earlier.start()
    assert started.wait(2)
    later.start()
    later.join(0.2)
    release.set()
    earlier.join(3)
    later.join(3)

    assert not earlier.is_alive()
    assert not later.is_alive()
    assert sorted(results) == ["already_resolved", "success"]
    stock, movements, results_rows = snapshot(path)
    assert stock == 10
    assert len(movements) == 1
    assert len(results_rows) == 1


def test_gateway_serializes_overlapping_confirms(tmp_path: Path) -> None:
    path = database(tmp_path)
    operation = flow_for(path, ids=["manual-1"])
    try:
        operation_id = queue_manual(operation)
        barrier = threading.Barrier(2)
        outcomes: list[ResolutionStatus] = []

        def confirm() -> None:
            barrier.wait(2)
            outcomes.append(operation.resolution_port.confirm(operation_id).status)

        threads = [threading.Thread(target=confirm) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(3)
            assert not thread.is_alive()
    finally:
        operation.close()

    assert sorted(status.value for status in outcomes) == [
        "already_resolved",
        "success",
    ]
    assert snapshot(path)[0] == 10
    assert len(snapshot(path)[1]) == 1


def test_lost_response_after_commit_is_recovered_without_a_second_delta(
    tmp_path: Path,
) -> None:
    path = database(tmp_path)
    operation = flow_for(path, ids=["manual-1"])
    try:
        operation_id = queue_manual(operation)
        operation.clear = lambda _operation_id: False  # type: ignore[method-assign]
        confirmed = operation.resolution_port.confirm(operation_id)
        ignored = confirmed
        del ignored
        stored = operation.resolution_port.get_result(operation_id)
        status = operation.get_status()
        replay = operation.resolution_port.confirm(operation_id)
    finally:
        operation.close()

    assert confirmed.status is ResolutionStatus.SUCCESS
    assert stored is not None
    assert stored.outcome.value == "confirmed"
    assert status.pending_operation is None
    assert status.phase.value == "idle"
    assert replay.status is ResolutionStatus.ALREADY_RESOLVED
    assert snapshot(path)[0] == 10
    assert len(snapshot(path)[1]) == 1


def test_result_survives_a_process_restart_and_startup_does_not_execute(
    tmp_path: Path,
) -> None:
    path = database(tmp_path)
    first = flow_for(path, ids=["manual-1"])
    try:
        operation_id = queue_manual(first)
        assert first.resolution_port.confirm(operation_id).status is (
            ResolutionStatus.SUCCESS
        )
    finally:
        first.close()
    stock_after_confirm = snapshot(path)[0]

    restarted = flow_for(path, ids=["manual-2"])
    try:
        assert snapshot(path)[0] == stock_after_confirm
        assert restarted.get_status().pending_operation is None
        stored = restarted.resolution_port.get_result(operation_id)
        replay = restarted.resolution_port.confirm(operation_id)
    finally:
        restarted.close()

    assert stored is not None
    assert stored.outcome.value == "confirmed"
    assert replay.status is ResolutionStatus.ALREADY_RESOLVED
    assert snapshot(path)[0] == stock_after_confirm


def test_a_previous_movement_is_not_applied_again(tmp_path: Path) -> None:
    path = database(tmp_path)
    with closing(connect(path)) as connection:
        with transaction(connection):
            inventory = InventoryService(connection)
            before = inventory.get_stock("cola").level
            assert before is not None
            after = inventory.apply_delta("cola", 2, "unit")
            SQLiteMovementRecorder(connection).record(
                product_id="cola",
                delta=2,
                unit="unit",
                quantity_before=before.quantity,
                quantity_after=after.quantity,
                origin=MovementOrigin.VOICE_OPERATION,
                operation_id="legacy",
                causation_key="legacy",
                cause={"recognized_text": "sumá dos"},
            )

    replay = InventoryExecutor(path).execute(request(operation_id="legacy"))

    stock, movements, results = snapshot(path)
    with closing(connect(path)) as connection:
        movement_id = connection.execute(
            "SELECT movement_id FROM inventory_movements"
        ).fetchone()[0]
    assert replay.status.value == "already_resolved"
    assert replay.movement_id == movement_id
    assert stock == 10
    assert len(movements) == 1
    assert results == [("legacy", "voice", "confirm", "confirmed", movement_id, None)]


def test_operation_results_are_append_only(tmp_path: Path) -> None:
    path = database(tmp_path)
    InventoryExecutor(path).execute(request())
    with closing(connect(path)) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("DELETE FROM operation_results")
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("UPDATE operation_results SET status = 'cancelled'")


def test_api_reports_confirmation_rejection_and_a_missing_result(
    tmp_path: Path,
) -> None:
    path = database(tmp_path, quantity=4)
    operation = flow_for(path, ids=["manual-1", "manual-2"])
    try:
        app = create_app(
            query_port=operation.query_port,
            resolution_port=operation.resolution_port,
            status_port=operation,
        )
        with TestClient(app) as client:
            missing = client.get("/api/v1/pending-operation/absent/result")
            added = queue_manual(operation, quantity=2)
            confirmed = client.post(f"/api/v1/pending-operation/{added}/confirm")
            replay = client.get(f"/api/v1/pending-operation/{added}/result")
            removed = queue_manual(operation, operation="remove_stock", quantity=9)
            rejected = client.post(f"/api/v1/pending-operation/{removed}/confirm")
            idle = client.get("/api/v1/system-status")
    finally:
        operation.close()

    assert missing.status_code == 404
    assert missing.json()["status"] == "not_found"
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "success"
    assert confirmed.json()["resolved_action"] == "confirm"
    assert replay.status_code == 200
    assert replay.json()["outcome"] == "confirmed"
    assert replay.json()["origin"] == "manual"
    assert replay.json()["movement_id"]
    assert rejected.status_code == 409
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["reason"] == "insufficient_stock"
    assert idle.status_code == 200
    assert idle.json()["pending_operation"] is None
    assert snapshot(path)[0] == 6


def _flow_with_fixed_id(
    path: Path, executor: InventoryExecutor
) -> PendingOperationFlow:
    return PendingOperationFlow(
        DemoInterpretationClient(PRODUCT),
        OperationValidator(InMemoryProductResolver((PRODUCT,))),
        executor,
        operation_id_factory=lambda: "shared",
        result_lookup=executor,
    )


def test_an_occupied_id_is_not_reused_for_a_different_pending(tmp_path: Path) -> None:
    path = database(tmp_path)
    executor = InventoryExecutor(path)
    assert executor.execute(request(operation_id="shared")).status.value == "success"
    operation = _flow_with_fixed_id(path, executor)
    try:
        assert operation.try_create_manual_pending(
            ValidatedOperation(
                operation="remove_stock",
                product_id="cola",
                product_name="Cola",
                quantity=1,
                unit="unit",
            )
        )
        status = operation.get_status()
        pending = status.pending_operation
        assert pending is not None
        assert pending.operation_id != "shared"
        assert pending.quantity == 1
        assert pending.operation == "quitar"
        assert status.phase.value == "wait_confirmation"
        assert status.operator_message is None
        stored = operation.resolution_port.get_result("shared")
        assert stored is not None
        assert stored.outcome.value == "confirmed"
        replay = operation.resolution_port.confirm("shared")
        assert replay.status is ResolutionStatus.ALREADY_RESOLVED
        assert replay.resolved_action is ResolvedAction.CONFIRM
        still = operation.get_status().pending_operation
        assert still is not None
        assert still.operation_id == pending.operation_id
        assert snapshot(path)[0] == 10
        assert len(snapshot(path)[1]) == 1
    finally:
        operation.close()


def test_confirming_a_colliding_pending_conflicts_and_keeps_it(
    tmp_path: Path,
) -> None:
    path = database(tmp_path)
    executor = InventoryExecutor(path)
    operation = _flow_with_fixed_id(path, executor)
    try:
        assert operation.try_create_manual_pending(
            ValidatedOperation(
                operation="add_stock",
                product_id="cola",
                product_name="Cola",
                quantity=3,
                unit="unit",
            )
        )
        created = operation.get_status().pending_operation
        assert created is not None
        assert created.operation_id == "shared"
        voice = executor.execute(request(operation_id="shared", quantity=2))
        assert voice.status.value == "success"

        still = operation.get_status()
        assert still.phase.value == "wait_confirmation"
        assert still.pending_operation is not None
        assert still.pending_operation.quantity == 3
        conflict = operation.resolution_port.confirm("shared")
        assert conflict.status is ResolutionStatus.CONFLICT
        assert conflict.resolved_action is ResolvedAction.CONFIRM
        after = operation.get_status()
        assert after.phase.value == "wait_confirmation"
        assert after.pending_operation is not None
        assert after.pending_operation.quantity == 3
        assert after.operator_message is None
        stock, movements, results = snapshot(path)
        assert stock == 10
        assert len(movements) == 1
        assert results == [
            ("shared", "voice", "confirm", "confirmed", voice.movement_id, None)
        ]
        cancelled = operation.resolution_port.cancel("shared")
        assert cancelled.status is ResolutionStatus.CONFLICT
        assert operation.get_status().pending_operation is None
        assert snapshot(path)[0] == 10
        assert len(snapshot(path)[2]) == 1
    finally:
        operation.close()
