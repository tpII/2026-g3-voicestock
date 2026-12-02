"""HTTP bodies for the pending-operation API.

These models are the web contract. They are not the application dataclasses.
"""

from pydantic import BaseModel, ConfigDict, model_validator

from pi.catalog import CatalogSnapshot
from pi.pending_operation import (
    OperationCycleStatus,
    OperationFailure,
    OperationFailureCategory,
    OperationPhase,
    PendingOperationView,
    ResolutionResult,
)
from pi.pending_operation.confirmation import OperationOutcome, StoredOperationResult
from pi.pending_operation.origin import PendingOperationOrigin
from pi.pending_operation.resolution import ResolutionStatus, ResolvedAction


class PendingOperationResponse(BaseModel):
    """Public snapshot returned when a pending operation exists."""

    model_config = ConfigDict(extra="forbid")

    operation_id: str
    recognized_text: str
    product: str
    operation: str
    quantity: int
    unit: str
    confirmation_message: str

    @classmethod
    def from_view(cls, view: PendingOperationView) -> "PendingOperationResponse":
        """Copy only the fields the view publishes."""
        return cls(
            operation_id=view.operation_id,
            recognized_text=view.recognized_text,
            product=view.product,
            operation=view.operation,
            quantity=view.quantity,
            unit=view.unit,
            confirmation_message=view.confirmation_message,
        )


class ResolutionResponse(BaseModel):
    """HTTP view of one ``ResolutionResult``."""

    model_config = ConfigDict(extra="forbid")

    status: ResolutionStatus
    operation_id: str | None = None
    resolved_action: ResolvedAction | None = None
    reason: str | None = None

    @classmethod
    def from_result(cls, result: ResolutionResult) -> "ResolutionResponse":
        """Copy the application outcome without adding fields."""
        return cls(
            status=result.status,
            operation_id=result.operation_id,
            resolved_action=result.resolved_action,
            reason=result.reason,
        )


class OperationResultResponse(BaseModel):
    """Durable outcome of one operation id, queried after a lost response."""

    model_config = ConfigDict(extra="forbid")

    operation_id: str
    outcome: OperationOutcome
    resolved_action: ResolvedAction
    origin: PendingOperationOrigin
    movement_id: str | None = None
    reason: str | None = None

    @classmethod
    def from_stored(cls, result: StoredOperationResult) -> "OperationResultResponse":
        """Copy the stored result without inventory balances."""
        return cls(
            operation_id=result.operation_id,
            outcome=result.outcome,
            resolved_action=result.action,
            origin=result.origin,
            movement_id=result.movement_id,
            reason=result.reason,
        )


class OperationFailureResponse(BaseModel):
    """Last pipeline failure the operator may see. No provider payload."""

    model_config = ConfigDict(extra="forbid")

    category: OperationFailureCategory
    message: str

    @classmethod
    def from_failure(cls, failure: OperationFailure) -> "OperationFailureResponse":
        """Copy the category and its fixed message."""
        return cls(category=failure.category, message=failure.message)


class SystemStatusResponse(BaseModel):
    """Public phase of the Raspberry Pi operation cycle."""

    model_config = ConfigDict(extra="forbid")

    phase: OperationPhase
    headline: str
    detail: str
    operator_message: str | None = None
    failure: OperationFailureResponse | None = None
    pending_operation: PendingOperationResponse | None = None

    @model_validator(mode="after")
    def operator_message_matches_failure(self) -> "SystemStatusResponse":
        """The legacy text and the structured failure describe the same attempt."""
        if self.failure is not None and self.operator_message != self.failure.message:
            raise ValueError("operator_message must match the failure message")
        return self

    @classmethod
    def from_status(cls, status: OperationCycleStatus) -> "SystemStatusResponse":
        """Copy the cycle snapshot. The pending view stays the existing contract."""
        pending = status.pending_operation
        failure = (
            None
            if status.failure is None
            else OperationFailureResponse.from_failure(status.failure)
        )
        return cls(
            phase=status.phase,
            headline=status.headline,
            detail=status.detail,
            operator_message=(
                failure.message if failure is not None else status.operator_message
            ),
            failure=failure,
            pending_operation=(
                None if pending is None else PendingOperationResponse.from_view(pending)
            ),
        )


class CatalogProductSnapshotResponse(BaseModel):
    """One active product in the catalog snapshot. No stock and no price."""

    model_config = ConfigDict(extra="forbid")

    product_id: str
    name: str
    brand: str | None
    variant: str | None
    presentation: str | None
    units: tuple[str, ...]
    aliases: tuple[str, ...]


class CatalogSnapshotResponse(BaseModel):
    """HTTP view of ``CatalogSnapshot``. ``revision`` is content, not schema."""

    model_config = ConfigDict(extra="forbid")

    version: int
    revision: str
    products: tuple[CatalogProductSnapshotResponse, ...]

    @classmethod
    def from_snapshot(cls, snapshot: CatalogSnapshot) -> "CatalogSnapshotResponse":
        """Copy the snapshot without adding inventory fields."""
        return cls(
            version=snapshot.version,
            revision=snapshot.revision,
            products=tuple(
                CatalogProductSnapshotResponse(
                    product_id=product.product_id,
                    name=product.name,
                    brand=product.brand,
                    variant=product.variant,
                    presentation=product.presentation,
                    units=product.units,
                    aliases=product.aliases,
                )
                for product in snapshot.products
            ),
        )


class ErrorResponse(BaseModel):
    """Stable HTTP error that is not a resolution outcome."""

    model_config = ConfigDict(extra="forbid")

    code: str
    detail: str
