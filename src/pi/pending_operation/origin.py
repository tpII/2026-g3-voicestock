"""Source of a pending inventory operation."""

from enum import StrEnum


class PendingOperationOrigin(StrEnum):
    """How the operator created the pending operation."""

    VOICE = "voice"
    MANUAL = "manual"
