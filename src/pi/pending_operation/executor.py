"""Inventory effect of a confirmed operation, behind a replaceable executor."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from pi.pending_operation.confirmation import (
    ConfirmationRequest,
    StoredOperationResult,
)


class ExecutionStatus(StrEnum):
    """How one call to the executor finished."""

    SUCCESS = "success"
    FAILED = "failed"
    REJECTED = "rejected"
    ALREADY_RESOLVED = "already_resolved"
    CONFLICT = "conflict"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True)
class ExecutionResult:
    """Result of confirming or cancelling through ``OperationExecutor``.

    ``failed`` means the attempt did not commit and may be retried. ``uncertain``
    means SQLite could not show whether it committed, so it must not run again
    until a later read can. ``durable`` means a terminal row already exists, so
    the gateway must not turn a failed in-memory cleanup into a stale id.
    """

    status: ExecutionStatus
    resolved_action: str | None = None
    movement_id: str | None = None
    reason: str | None = None
    durable: bool = False


class OperationExecutor(Protocol):
    """Runs the inventory effect for a confirmation.

    Implementations must not clear the pending operation or call back into the
    gateway. ``execute`` receives the validated operation, not the labels the
    page shows. ``ProvisionalOperationExecutor`` still reports success and
    writes nothing; ``InventoryExecutor`` is the SQLite implementation.
    """

    def execute(self, operation: ConfirmationRequest) -> ExecutionResult:
        """Apply ``operation`` or return the terminal result already stored."""

    def cancel(self, operation: ConfirmationRequest) -> ExecutionResult:
        """Record a cancellation without changing stock."""

    def find_result(self, operation_id: str) -> StoredOperationResult | None:
        """Return the durable result for ``operation_id``, if one exists."""


class ProvisionalOperationExecutor:
    """Stand-in that reports success and changes nothing.

    It does not modify inventory, write history, or persist the resolution.
    A flow without a database, including tests that do not inject an executor,
    keeps this behavior.
    """

    def execute(self, operation: ConfirmationRequest) -> ExecutionResult:
        """Accept the request and report success without applying it."""
        del operation
        return ExecutionResult(status=ExecutionStatus.SUCCESS)

    def cancel(self, operation: ConfirmationRequest) -> ExecutionResult:
        """Report a cancellation without writing it."""
        del operation
        return ExecutionResult(status=ExecutionStatus.SUCCESS)

    def find_result(self, operation_id: str) -> StoredOperationResult | None:
        """Provisional resolutions are not durable."""
        del operation_id
        return None
