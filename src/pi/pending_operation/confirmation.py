"""What the executor applies, and the durable result of that decision.

The view shown to the operator uses display labels. This request keeps the
validated operation instead, so a confirmation never infers the stock delta
from words such as "agregar" or "unidad".
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from pi.operation_contract import ValidatedOperation
from pi.pending_operation.origin import PendingOperationOrigin
from pi.pending_operation.resolution import ResolvedAction


class OperationOutcome(StrEnum):
    """Terminal state stored for one operation id."""

    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class ResendKind(StrEnum):
    """Whether a later request matches the stored terminal result."""

    MATCH = "match"
    CONFLICT = "conflict"


class OperationResultUnavailable(Exception):
    """SQLite could not be read, so the outcome is not known yet."""

    def __init__(self, operation_id: str) -> None:
        super().__init__(f"operation result for {operation_id!r} could not be read")
        self.operation_id = operation_id


@dataclass(frozen=True)
class ConfirmationRequest:
    """Validated operation plus the metadata needed to persist its outcome."""

    operation_id: str
    origin: PendingOperationOrigin
    recognized_text: str
    validated_operation: ValidatedOperation

    def __post_init__(self) -> None:
        if not isinstance(self.operation_id, str) or not self.operation_id.strip():
            raise ValueError("operation_id must be a non-blank string")
        if not isinstance(self.recognized_text, str):
            raise TypeError("recognized_text must be a string")
        if not isinstance(self.validated_operation, ValidatedOperation):
            raise TypeError("validated_operation must be a ValidatedOperation")
        object.__setattr__(self, "origin", PendingOperationOrigin(self.origin))


@dataclass(frozen=True)
class StoredOperationResult:
    """One terminal confirmation, cancellation, or business rejection."""

    operation_id: str
    origin: PendingOperationOrigin
    action: ResolvedAction
    outcome: OperationOutcome
    product_id: str
    catalog_operation: str
    quantity: int
    unit: str
    delta: int
    movement_id: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.operation_id, str) or not self.operation_id.strip():
            raise ValueError("operation_id must be a non-blank string")
        object.__setattr__(self, "origin", PendingOperationOrigin(self.origin))
        object.__setattr__(self, "action", ResolvedAction(self.action))
        object.__setattr__(self, "outcome", OperationOutcome(self.outcome))
        if self.outcome is OperationOutcome.CONFIRMED:
            if self.action is not ResolvedAction.CONFIRM or not self.movement_id:
                raise ValueError("a confirmed result points at its movement")
            if self.reason is not None:
                raise ValueError("a confirmed result has no rejection reason")
        elif self.outcome is OperationOutcome.REJECTED:
            if self.action is not ResolvedAction.CONFIRM or self.movement_id:
                raise ValueError("a rejection has no movement")
            if not self.reason or not self.reason.strip():
                raise ValueError("a rejection needs a reason")
        elif self.action is not ResolvedAction.CANCEL or self.movement_id:
            raise ValueError("a cancellation has no movement")
        elif self.reason is not None:
            raise ValueError("a cancellation has no rejection reason")
        if self.delta != stock_delta(self.catalog_operation, self.quantity):
            raise ValueError("delta does not match the catalog operation")


class OperationResultLookup(Protocol):
    """Read a terminal result without applying it again."""

    def find_result(self, operation_id: str) -> StoredOperationResult | None:
        """Return the stored result, or None when this id was never resolved."""


def stock_delta(operation: str, quantity: int) -> int:
    """Return the signed stock change of a validated catalog operation."""
    if operation == "add_stock":
        return quantity
    if operation == "remove_stock":
        return -quantity
    raise ValueError(f"unsupported operation {operation!r}")


def classify_resend(
    stored: StoredOperationResult,
    request: ConfirmationRequest | None,
    action: ResolvedAction,
) -> ResendKind:
    """A matching resend replays the stored result. Anything else conflicts.

    Without a request, only the id and the action are known. That is a lost
    response asking again. When the request is still available, the origin and
    the validated effect have to match too, so a voice operation is not
    accepted as the manual operation that happens to reuse its id.
    """
    if stored.action is not action:
        return ResendKind.CONFLICT
    if request is None:
        return ResendKind.MATCH
    validated = request.validated_operation
    same_effect = (
        stored.origin is request.origin
        and stored.product_id == validated.product_id
        and stored.catalog_operation == validated.operation
        and stored.quantity == validated.quantity
        and stored.unit == validated.unit
        and stored.delta == stock_delta(validated.operation, validated.quantity)
    )
    if same_effect:
        return ResendKind.MATCH
    return ResendKind.CONFLICT
