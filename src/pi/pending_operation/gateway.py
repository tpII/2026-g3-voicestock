"""Query and resolution policy for the single in-process pending operation.

``PendingOperationFlow`` owns the FSM and supplies the slot. This gateway is
the policy the flow uses. One lock covers a whole resolution because
VoiceStock has one pending operation.

A durable result wins over the in-memory note. The note remains only for the
provisional executor, which does not write SQLite. Confirm and cancel of the
same id stay serialized by that lock.
"""

import sqlite3
import threading
from dataclasses import dataclass

from pi.pending_operation.confirmation import (
    ConfirmationRequest,
    OperationOutcome,
    OperationResultUnavailable,
    ResendKind,
    StoredOperationResult,
    classify_resend,
)
from pi.pending_operation.executor import (
    ExecutionResult,
    ExecutionStatus,
    OperationExecutor,
)
from pi.pending_operation.resolution import (
    ResolutionResult,
    ResolutionStatus,
    ResolvedAction,
)
from pi.pending_operation.slot import PendingOperationSlot
from pi.pending_operation.view import PendingOperationView, copy_view


@dataclass(frozen=True)
class _LastResolution:
    """Previous resolution kept in this process when nothing was stored.

    The provisional executor has no database row. This note stops one lost
    response from running that stand-in twice. It disappears with the process.
    """

    operation_id: str
    action: ResolvedAction
    outcome: ResolutionStatus = ResolutionStatus.SUCCESS
    reason: str | None = None


class PendingOperationGateway:
    """Implements the query and resolution ports against a slot and an executor.

    A terminal result is returned even if clearing the in-memory slot fails.
    The read path drops that slot once the row can be read, so the operation
    does not stay pending after a lost response.
    """

    def __init__(
        self,
        slot: PendingOperationSlot,
        executor: OperationExecutor,
    ) -> None:
        self._slot = slot
        self._executor = executor
        self._lock = threading.Lock()
        self._last_resolution: _LastResolution | None = None

    def get_current(self) -> PendingOperationView | None:
        """Return a copy of the public snapshot, or None."""
        with self._lock:
            current = self._slot.current()
            if current is None:
                return None
            return copy_view(current)

    def get_result(self, operation_id: str) -> StoredOperationResult | None:
        """Return the durable result, releasing a pending copy of that id."""
        operation_id = _require_operation_id(operation_id)
        with self._lock:
            try:
                found = self._executor.find_result(operation_id)
            except sqlite3.Error as error:
                raise OperationResultUnavailable(operation_id) from error
            if found is not None:
                self._slot.current()
            return found

    def confirm(self, operation_id: str) -> ResolutionResult:
        """Validate, execute, and clear the pending operation once it is terminal."""
        operation_id = _require_operation_id(operation_id)
        with self._lock:
            return self._resolve(operation_id, ResolvedAction.CONFIRM)

    def cancel(self, operation_id: str) -> ResolutionResult:
        """Persist a cancellation when this executor stores one."""
        operation_id = _require_operation_id(operation_id)
        with self._lock:
            return self._resolve(operation_id, ResolvedAction.CANCEL)

    def _resolve(self, operation_id: str, action: ResolvedAction) -> ResolutionResult:
        stored = self._read_stored(operation_id)
        if isinstance(stored, ResolutionResult):
            return stored
        if stored is not None:
            request = self._request_if_current(operation_id)
            if (
                request is not None
                and classify_resend(stored, request, stored.action)
                is not ResendKind.MATCH
            ):
                if action is ResolvedAction.CANCEL and not self._slot.clear(
                    operation_id
                ):
                    return _stale(operation_id)
                return ResolutionResult(
                    status=ResolutionStatus.CONFLICT,
                    operation_id=operation_id,
                    resolved_action=stored.action,
                )
            return self._settle(
                operation_id,
                self._from_stored(stored, request, action),
                requested=action,
            )
        remembered = self._remembered(operation_id, action)
        if remembered is not None:
            return remembered
        current = self._current_if_matches(operation_id)
        if isinstance(current, ResolutionResult):
            return current
        request = self._slot.confirmation_request()
        if request is None or request.operation_id != operation_id:
            return _stale(operation_id)
        try:
            if action is ResolvedAction.CONFIRM:
                execution = self._executor.execute(request)
            else:
                execution = self._executor.cancel(request)
        except Exception:
            return _execution_failed(operation_id)
        if (
            execution.status is ExecutionStatus.SUCCESS
            and execution.resolved_action is None
        ):
            execution = ExecutionResult(
                status=execution.status,
                resolved_action=action,
                movement_id=execution.movement_id,
                reason=execution.reason,
                durable=execution.durable,
            )
        return self._settle(operation_id, execution, requested=action)

    def _read_stored(
        self,
        operation_id: str,
    ) -> StoredOperationResult | ResolutionResult | None:
        try:
            return self._executor.find_result(operation_id)
        except sqlite3.Error:
            return _outcome_unknown(operation_id)

    def _request_if_current(self, operation_id: str) -> ConfirmationRequest | None:
        request = self._slot.confirmation_request()
        if request is None or request.operation_id != operation_id:
            return None
        return request

    def _current_if_matches(
        self,
        operation_id: str,
    ) -> PendingOperationView | ResolutionResult:
        current = self._slot.current()
        if current is None:
            return ResolutionResult(status=ResolutionStatus.NO_PENDING)
        if current.operation_id != operation_id:
            return _stale(operation_id)
        return current

    def _from_stored(
        self,
        stored: StoredOperationResult,
        request: ConfirmationRequest | None,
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

    def _settle(
        self,
        operation_id: str,
        execution: ExecutionResult,
        *,
        requested: ResolvedAction,
    ) -> ResolutionResult:
        status = execution.status
        if status is ExecutionStatus.FAILED:
            return _execution_failed(operation_id)
        if status is ExecutionStatus.UNCERTAIN:
            return _outcome_unknown(operation_id)
        if status is ExecutionStatus.CONFLICT:
            return ResolutionResult(
                status=ResolutionStatus.CONFLICT,
                operation_id=operation_id,
                resolved_action=_as_action(execution.resolved_action) or requested,
            )
        action = _as_action(execution.resolved_action) or requested
        cleared = self._slot.clear(operation_id)
        if not cleared and not execution.durable:
            return _stale(operation_id)
        if status is ExecutionStatus.SUCCESS:
            self._remember(operation_id, action, ResolutionStatus.SUCCESS)
            return _success(operation_id, action)
        if status is ExecutionStatus.REJECTED:
            self._remember(
                operation_id,
                ResolvedAction.CONFIRM,
                ResolutionStatus.REJECTED,
                execution.reason,
            )
            return ResolutionResult(
                status=ResolutionStatus.REJECTED,
                operation_id=operation_id,
                resolved_action=ResolvedAction.CONFIRM,
                reason=execution.reason,
            )
        if status is ExecutionStatus.ALREADY_RESOLVED:
            self._remember(operation_id, action, ResolutionStatus.SUCCESS)
            return ResolutionResult(
                status=ResolutionStatus.ALREADY_RESOLVED,
                operation_id=operation_id,
                resolved_action=action,
            )
        return _execution_failed(operation_id)

    def _remembered(
        self,
        operation_id: str,
        requested: ResolvedAction,
    ) -> ResolutionResult | None:
        last = self._last_resolution
        if last is None or last.operation_id != operation_id:
            return None
        if last.action is not requested:
            return ResolutionResult(
                status=ResolutionStatus.CONFLICT,
                operation_id=operation_id,
                resolved_action=last.action,
            )
        if last.outcome is ResolutionStatus.REJECTED:
            return ResolutionResult(
                status=ResolutionStatus.REJECTED,
                operation_id=operation_id,
                resolved_action=last.action,
                reason=last.reason,
            )
        return ResolutionResult(
            status=ResolutionStatus.ALREADY_RESOLVED,
            operation_id=operation_id,
            resolved_action=last.action,
        )

    def _remember(
        self,
        operation_id: str,
        action: ResolvedAction,
        outcome: ResolutionStatus,
        reason: str | None = None,
    ) -> None:
        self._last_resolution = _LastResolution(
            operation_id=operation_id,
            action=action,
            outcome=outcome,
            reason=reason,
        )


def _require_operation_id(operation_id: str) -> str:
    if not isinstance(operation_id, str) or not operation_id.strip():
        raise ValueError("operation_id must be a non-blank string")
    return operation_id


def _as_action(value: str | None) -> ResolvedAction | None:
    if value is None:
        return None
    return ResolvedAction(value)


def _success(operation_id: str, action: ResolvedAction) -> ResolutionResult:
    return ResolutionResult(
        status=ResolutionStatus.SUCCESS,
        operation_id=operation_id,
        resolved_action=action,
    )


def _stale(operation_id: str) -> ResolutionResult:
    return ResolutionResult(
        status=ResolutionStatus.STALE_OPERATION,
        operation_id=operation_id,
    )


def _execution_failed(operation_id: str) -> ResolutionResult:
    return ResolutionResult(
        status=ResolutionStatus.EXECUTION_FAILED,
        operation_id=operation_id,
    )


def _outcome_unknown(operation_id: str) -> ResolutionResult:
    return ResolutionResult(
        status=ResolutionStatus.OUTCOME_UNKNOWN,
        operation_id=operation_id,
    )
