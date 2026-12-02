"""Operation cycle of the Raspberry Pi: capture, PC response, confirm, cancel.

The flow owns the only pending operation and the phase that exposes it.
Confirm and cancel go through ``PendingOperationGateway``. Sending audio and
validating the contract stay in their own objects; this module only orders
them and keeps the phase consistent.
"""

import logging
import sqlite3
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from pi.audio.errors import AudioCaptureError
from pi.communication import AudioInterpretationClient
from pi.operation_contract import OperationValidator, ValidatedOperation
from pi.pending_operation.confirmation import (
    ConfirmationRequest,
    OperationResultLookup,
    ResendKind,
    classify_resend,
)
from pi.pending_operation.executor import (
    OperationExecutor,
    ProvisionalOperationExecutor,
)
from pi.pending_operation.failure import (
    OperationFailure,
    OperationFailureCategory,
    category_for_outcome,
)
from pi.pending_operation.gateway import PendingOperationGateway
from pi.pending_operation.operation import PendingOperation
from pi.pending_operation.origin import PendingOperationOrigin
from pi.pending_operation.ports import (
    PendingOperationQueryPort,
    PendingOperationResolutionPort,
)
from pi.pending_operation.response import PcResponseInterpreter
from pi.pending_operation.status import (
    OperationCycleStatus,
    OperationPhase,
    describe_phase,
)
from pi.pending_operation.view import PendingOperationView
from pi.push_to_talk import RecordingSender
from pi.push_to_talk.result import AudioCaptureResult
from shared.communication import TransportEnvelope

logger = logging.getLogger(__name__)


class PendingOperationFlow:
    """Single in-process cycle from an idle device back to an idle device.

    Push-to-talk callbacks return as soon as the phase changes. The PC request
    runs on a worker so a GPIO notification and a status read are not stuck
    behind the network timeout. The gateway is the only object that clears a
    pending operation.
    """

    def __init__(
        self,
        client: AudioInterpretationClient,
        validator: OperationValidator,
        executor: OperationExecutor | None = None,
        *,
        delete_after_send: bool = True,
        operation_id_factory: Callable[[], str] | None = None,
        result_lookup: OperationResultLookup | None = None,
    ) -> None:
        self._interpreter = PcResponseInterpreter(validator)
        self._delete_after_send = delete_after_send
        self._sender = RecordingSender(
            client,
            self._on_sent,
            delete_after_send=delete_after_send,
        )
        self._operation_ids = operation_id_factory or (lambda: str(uuid.uuid4()))
        chosen = executor if executor is not None else ProvisionalOperationExecutor()
        self._result_lookup = result_lookup if result_lookup is not None else chosen
        self._jobs_pool = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="voicestock-operation-cycle",
        )
        self._phase = OperationPhase.IDLE
        self._pending: PendingOperation | None = None
        self._failure: OperationFailure | None = None
        self._attempt = 0
        self._inflight_attempt = 0
        self._jobs = 0
        self._closed = False
        self._lock = threading.Condition()
        self._gateway = PendingOperationGateway(self, chosen)

    @property
    def query_port(self) -> PendingOperationQueryPort:
        """Read the current pending operation through the gateway."""
        return self._gateway

    @property
    def resolution_port(self) -> PendingOperationResolutionPort:
        """Confirm or cancel through the gateway, without a second policy."""
        return self._gateway

    def try_begin_recording(self) -> bool:
        """Move from idle to recording. Return False when a cycle is already open."""
        with self._lock:
            if (
                self._closed
                or self._phase is not OperationPhase.IDLE
                or self._pending is not None
            ):
                return False
            self._attempt += 1
            self._phase = OperationPhase.RECORDING
            self._failure = None
            return True

    def try_create_manual_pending(
        self, validated_operation: ValidatedOperation
    ) -> bool:
        """Place one validated manual operation in the same confirmation slot."""
        if not isinstance(validated_operation, ValidatedOperation):
            raise TypeError("validated_operation must be a ValidatedOperation")
        operation_id = self._allocate_operation_id()
        if operation_id is None:
            logger.error(
                "manual operation was not published; its id could not be checked"
            )
            return False
        with self._lock:
            if (
                self._closed
                or self._phase is not OperationPhase.IDLE
                or self._pending is not None
            ):
                return False
            self._pending = PendingOperation.from_validated(
                validated_operation,
                recognized_text="",
                operation_id=operation_id,
                origin=PendingOperationOrigin.MANUAL,
            )
            self._phase = OperationPhase.WAIT_CONFIRMATION
            self._failure = None
            return True

    def on_capture_completed(self, result: AudioCaptureResult) -> None:
        """Accept one finished recording and process it away from the caller."""
        with self._lock:
            accepted = self._accept_recording()
            attempt = self._attempt
            if accepted:
                self._jobs += 1
        if not accepted:
            self._discard(result)
            return
        try:
            self._jobs_pool.submit(self._process, result, attempt)
        except RuntimeError:
            logger.exception("operation cycle could not be scheduled")
            self._fail(OperationFailureCategory.UNEXPECTED, attempt)
            with self._lock:
                self._jobs -= 1
                self._lock.notify_all()
            self._discard(result)

    def on_capture_error(self, error: AudioCaptureError) -> None:
        """Drop a failed capture and return to idle. No operation is created."""
        logger.warning("audio capture failed: %s", type(error).__name__)
        with self._lock:
            if self._phase is not OperationPhase.RECORDING or self._pending is not None:
                return
            self._phase = OperationPhase.IDLE
            self._failure = OperationFailure.for_category(
                OperationFailureCategory.CAPTURE_FAILED
            )

    def get_status(self) -> OperationCycleStatus:
        """Return the phase and the text the operator UI should show."""
        self._release_terminal_result()
        with self._lock:
            phase = self._phase
            failure = self._failure
            pending = None if self._pending is None else self._pending.to_view()
        headline, detail = describe_phase(phase)
        return OperationCycleStatus(
            phase=phase,
            headline=headline,
            detail=detail,
            operator_message=None if failure is None else failure.message,
            pending_operation=pending,
            failure=failure,
        )

    def current(self) -> PendingOperationView | None:
        """Slot read used by the gateway. Returns a view, not the domain object."""
        self._release_terminal_result()
        with self._lock:
            if self._pending is None:
                return None
            return self._pending.to_view()

    def confirmation_request(self) -> ConfirmationRequest | None:
        """Validated operation and metadata for the executor. Not a display view."""
        with self._lock:
            pending = self._pending
            if pending is None:
                return None
            return ConfirmationRequest(
                operation_id=pending.operation_id,
                origin=pending.origin,
                recognized_text=pending.recognized_text,
                validated_operation=pending.validated_operation,
            )

    def clear(self, operation_id: str) -> bool:
        """Drop the pending operation when the gateway resolved this id.

        A successful clear returns the cycle to idle. A technical failure
        does not call clear, so that operation stays pending.
        """
        with self._lock:
            pending = self._pending
            if pending is None or pending.operation_id != operation_id:
                return False
            if self._phase is not OperationPhase.WAIT_CONFIRMATION:
                return False
            self._pending = None
            self._phase = OperationPhase.IDLE
            self._failure = None
            return True

    def wait_until_settled(self, timeout: float = 2.0) -> None:
        """Block until the current PC request has finished. For tests and shutdown."""
        with self._lock:
            finished = self._lock.wait_for(lambda: self._jobs == 0, timeout)
        if not finished:
            raise TimeoutError("operation cycle did not settle")

    def close(self) -> None:
        """Stop accepting work and wait for the current PC request to finish."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self._jobs_pool.shutdown(wait=True)

    def _allocate_operation_id(self) -> str | None:
        """Return an id with no terminal row.

        The factory is used once. If that id already belongs to another
        operation, a new id is minted. An unreadable database refuses the
        publication instead of risking the occupied id.
        """
        candidates = [self._operation_ids()]
        candidates.extend(str(uuid.uuid4()) for _ in range(7))
        for candidate in candidates:
            try:
                occupied = self._result_lookup.find_result(candidate) is not None
            except sqlite3.Error:
                logger.exception("operation id %s could not be checked", candidate)
                return None
            if not occupied:
                return candidate
        logger.error("no free operation id could be allocated")
        return None

    def _release_terminal_result(self) -> None:
        """Drop a pending operation that SQLite already resolved as itself.

        A terminal row for the same id is not enough: a different origin or
        effect must stay pending. Startup never calls this with a pending
        operation. A failed read leaves the in-memory operation alone.
        """
        with self._lock:
            pending = self._pending
            if pending is None or self._phase is not OperationPhase.WAIT_CONFIRMATION:
                return
            request = ConfirmationRequest(
                operation_id=pending.operation_id,
                origin=pending.origin,
                recognized_text=pending.recognized_text,
                validated_operation=pending.validated_operation,
            )
        try:
            stored = self._result_lookup.find_result(request.operation_id)
        except sqlite3.Error:
            return
        if stored is None:
            return
        if classify_resend(stored, request, stored.action) is not ResendKind.MATCH:
            return
        with self._lock:
            pending = self._pending
            if pending is None or pending.operation_id != request.operation_id:
                return
            if self._phase is not OperationPhase.WAIT_CONFIRMATION:
                return
            self._pending = None
            self._phase = OperationPhase.IDLE
            self._failure = None

    def _accept_recording(self) -> bool:
        if self._closed or self._phase is not OperationPhase.RECORDING:
            return False
        if self._pending is not None:
            return False
        self._phase = OperationPhase.PROCESSING
        self._failure = None
        return True

    def _process(self, result: AudioCaptureResult, attempt: int) -> None:
        try:
            try:
                self._inflight_attempt = attempt
                self._sender(result)
            except Exception:
                logger.exception("operation cycle failed while sending the recording")
                self._fail(OperationFailureCategory.UNEXPECTED, attempt)
        finally:
            with self._lock:
                self._jobs -= 1
                self._lock.notify_all()

    def _on_sent(
        self,
        result: AudioCaptureResult,
        envelope: TransportEnvelope,
        attempt: int | None = None,
    ) -> None:
        del result
        if attempt is None:
            attempt = self._inflight_attempt
        with self._lock:
            if not self._attempt_is_processing(attempt):
                return
        try:
            outcome = self._interpreter.interpret(envelope)
        except Exception:
            logger.exception("operation cycle failed while reading the PC response")
            self._fail(OperationFailureCategory.UNEXPECTED, attempt)
            return
        if outcome.validated_operation is None:
            category = category_for_outcome(outcome)
            logger.warning(
                "operation cycle ended without a pending operation: %s",
                category,
            )
            self._fail(category, attempt)
            return
        operation_id = self._allocate_operation_id()
        if operation_id is None:
            self._fail(OperationFailureCategory.UNEXPECTED, attempt)
            return
        try:
            pending = PendingOperation.from_validated(
                outcome.validated_operation,
                outcome.recognized_text,
                operation_id=operation_id,
            )
        except (TypeError, ValueError):
            logger.exception("validated operation could not become a pending operation")
            self._fail(OperationFailureCategory.UNEXPECTED, attempt)
            return
        with self._lock:
            if not self._attempt_is_processing(attempt):
                logger.error("refusing to replace the current operation")
                return
            if self._closed:
                self._phase = OperationPhase.IDLE
                self._failure = None
                return
            self._pending = pending
            self._phase = OperationPhase.WAIT_CONFIRMATION
            self._failure = None

    def _fail(self, category: OperationFailureCategory, attempt: int) -> None:
        """Return this attempt to idle when it is still the active one.

        A late result from an earlier attempt cannot clear a newer pending
        operation or replace that cycle's failure. The HTTP client already
        bounds the PC request, so this method does not start another timer.
        """
        with self._lock:
            if not self._attempt_is_processing(attempt):
                return
            self._phase = OperationPhase.IDLE
            self._failure = OperationFailure.for_category(category)

    def _attempt_is_processing(self, attempt: int) -> bool:
        return (
            attempt == self._attempt
            and self._phase is OperationPhase.PROCESSING
            and self._pending is None
        )

    def _discard(self, result: AudioCaptureResult) -> None:
        if self._delete_after_send:
            result.artifact.cleanup()
