"""Result returned when a manual operation is offered for confirmation."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class ManualOperationResult:
    """Creation outcome without exposing the flow's internal pending object."""

    status: Literal["created", "operation_in_progress", "invalid_operation"]
    detail: str | None = None
