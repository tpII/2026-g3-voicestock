"""Stable Raspberry Pi categories for one failed capture or interpretation.

Categories come from structured codes already produced by capture, the HTTP
client, the PC service result and ``OperationValidator``. The free-text
``detail`` is not consulted. The operator message is fixed for the category,
so a response body or a credential cannot reach the operator.
"""

from dataclasses import dataclass
from enum import StrEnum

from pi.communication import ClientErrorCode
from pi.operation_contract import RejectionReason
from pi.pending_operation.response import InterpretationOutcome, OutcomeKind


class OperationFailureCategory(StrEnum):
    """Why the last attempt did not become a pending operation."""

    CAPTURE_FAILED = "capture_failed"
    AUDIO_READ_FAILED = "audio_read_failed"
    TRANSCRIPTION_EMPTY = "transcription_empty"
    TRANSCRIPTION_FAILED = "transcription_failed"
    TRANSCRIPTION_TIMEOUT = "transcription_timeout"
    PC_UNREACHABLE = "pc_unreachable"
    COMMUNICATION_TIMEOUT = "communication_timeout"
    PROVIDER_NOT_CONFIGURED = "provider_not_configured"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    PROVIDER_TIMEOUT = "provider_timeout"
    PROVIDER_FAILED = "provider_failed"
    INVALID_RESPONSE = "invalid_response"
    INVALID_CONTRACT = "invalid_contract"
    UNKNOWN_PRODUCT = "unknown_product"
    SEMANTIC_REJECTION = "semantic_rejection"
    UNEXPECTED = "unexpected"


_MESSAGES = {
    OperationFailureCategory.CAPTURE_FAILED: (
        "No se pudo grabar el audio. Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.AUDIO_READ_FAILED: (
        "No se pudo leer la grabación. Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.TRANSCRIPTION_EMPTY: (
        "No se entendió lo que dijiste. Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.TRANSCRIPTION_FAILED: (
        "No se pudo transcribir el audio. Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.TRANSCRIPTION_TIMEOUT: (
        "La transcripción tardó demasiado. Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.PC_UNREACHABLE: (
        "No se pudo comunicar con la PC. Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.COMMUNICATION_TIMEOUT: (
        "La PC no respondió a tiempo. Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.PROVIDER_NOT_CONFIGURED: (
        "La interpretación no está configurada. "
        "Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.PROVIDER_UNAVAILABLE: (
        "El servicio de interpretación no está disponible. "
        "Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.PROVIDER_TIMEOUT: (
        "La interpretación tardó demasiado. Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.PROVIDER_FAILED: (
        "No se pudo interpretar el pedido. Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.INVALID_RESPONSE: (
        "La respuesta de la PC no se pudo leer. "
        "Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.INVALID_CONTRACT: (
        "El pedido no tiene un formato válido. "
        "Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.UNKNOWN_PRODUCT: (
        "No se reconoció el producto. Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.SEMANTIC_REJECTION: (
        "El pedido no es una operación válida. "
        "Presioná el botón para intentar de nuevo."
    ),
    OperationFailureCategory.UNEXPECTED: (
        "Ocurrió un error inesperado. Presioná el botón para intentar de nuevo."
    ),
}

# Service-result codes are the JSON contract shared with the PC. This module
# does not import the PC package. An unknown code stays unexpected.
_SERVICE_CATEGORIES = {
    "empty_transcription": OperationFailureCategory.TRANSCRIPTION_EMPTY,
    "transcription_failure": OperationFailureCategory.TRANSCRIPTION_FAILED,
    "transcription_timeout": OperationFailureCategory.TRANSCRIPTION_TIMEOUT,
    "provider_unavailable": OperationFailureCategory.PROVIDER_UNAVAILABLE,
    "catalog_unavailable": OperationFailureCategory.PROVIDER_UNAVAILABLE,
    "provider_timeout": OperationFailureCategory.PROVIDER_TIMEOUT,
    "provider_failure": OperationFailureCategory.PROVIDER_FAILED,
    "provider_not_configured": OperationFailureCategory.PROVIDER_NOT_CONFIGURED,
    "invalid_input": OperationFailureCategory.INVALID_RESPONSE,
    "unsupported_command": OperationFailureCategory.INVALID_CONTRACT,
    "contract_mapping_failure": OperationFailureCategory.INVALID_CONTRACT,
    "unknown_product": OperationFailureCategory.UNKNOWN_PRODUCT,
    "ambiguous_product": OperationFailureCategory.SEMANTIC_REJECTION,
    "insufficient_product": OperationFailureCategory.SEMANTIC_REJECTION,
}

# request_encoding_failure comes only from the text client. The audio cycle
# does not send that request, so it is not given a category here.
_TRANSPORT_CATEGORIES = {
    ClientErrorCode.AUDIO_READ_FAILURE.value: (
        OperationFailureCategory.AUDIO_READ_FAILED
    ),
    ClientErrorCode.CONNECTION_FAILED.value: (OperationFailureCategory.PC_UNREACHABLE),
    ClientErrorCode.TIMEOUT.value: OperationFailureCategory.COMMUNICATION_TIMEOUT,
    ClientErrorCode.UNEXPECTED_STATUS.value: OperationFailureCategory.INVALID_RESPONSE,
    ClientErrorCode.INVALID_RESPONSE_ENCODING.value: (
        OperationFailureCategory.INVALID_RESPONSE
    ),
    ClientErrorCode.INVALID_ENVELOPE.value: OperationFailureCategory.INVALID_RESPONSE,
    "invalid_json": OperationFailureCategory.INVALID_RESPONSE,
    "unsupported_media_type": OperationFailureCategory.INVALID_RESPONSE,
    "invalid_request": OperationFailureCategory.INVALID_RESPONSE,
    "handler_failure": OperationFailureCategory.INVALID_RESPONSE,
    "serialization_failure": OperationFailureCategory.INVALID_RESPONSE,
    "audio_too_large": OperationFailureCategory.INVALID_RESPONSE,
    "empty_audio": OperationFailureCategory.INVALID_RESPONSE,
    "invalid_audio": OperationFailureCategory.INVALID_RESPONSE,
}

_REJECTION_CATEGORIES = {
    RejectionReason.UNKNOWN_PRODUCT.value: OperationFailureCategory.UNKNOWN_PRODUCT,
    RejectionReason.AMBIGUOUS_PRODUCT.value: (
        OperationFailureCategory.SEMANTIC_REJECTION
    ),
    RejectionReason.INSUFFICIENT_PRODUCT_ATTRIBUTES.value: (
        OperationFailureCategory.SEMANTIC_REJECTION
    ),
    RejectionReason.INVALID_QUANTITY.value: OperationFailureCategory.SEMANTIC_REJECTION,
    RejectionReason.INCOMPATIBLE_UNIT.value: (
        OperationFailureCategory.SEMANTIC_REJECTION
    ),
    RejectionReason.UNKNOWN_OPERATION.value: (
        OperationFailureCategory.SEMANTIC_REJECTION
    ),
    RejectionReason.UNKNOWN_UNIT.value: OperationFailureCategory.SEMANTIC_REJECTION,
    RejectionReason.INVALID_JSON.value: OperationFailureCategory.INVALID_CONTRACT,
    RejectionReason.INVALID_STRUCTURE.value: OperationFailureCategory.INVALID_CONTRACT,
    RejectionReason.UNSUPPORTED_VERSION.value: (
        OperationFailureCategory.INVALID_CONTRACT
    ),
    RejectionReason.NO_OPERATIONS.value: OperationFailureCategory.INVALID_CONTRACT,
    RejectionReason.TOO_MANY_OPERATIONS.value: (
        OperationFailureCategory.INVALID_CONTRACT
    ),
}


@dataclass(frozen=True, slots=True)
class OperationFailure:
    """Last failed attempt. ``message`` is the only text safe to show."""

    category: OperationFailureCategory

    @property
    def message(self) -> str:
        """Fixed operator text for this category."""
        return _MESSAGES[self.category]

    @classmethod
    def for_category(cls, category: OperationFailureCategory) -> "OperationFailure":
        """Build the failure the cycle records for ``category``."""
        return cls(category)


def category_for_outcome(outcome: InterpretationOutcome) -> OperationFailureCategory:
    """Map one classified PC response to a Raspberry Pi category.

    ``outcome.code`` is the only signal. A missing or unknown code does not
    fall back to the diagnostic text.
    """
    code = outcome.code
    if outcome.kind is OutcomeKind.TRANSPORT_ERROR:
        return _TRANSPORT_CATEGORIES.get(
            code or "", OperationFailureCategory.UNEXPECTED
        )
    if outcome.kind is OutcomeKind.SERVICE_ERROR:
        if code is None:
            return OperationFailureCategory.INVALID_RESPONSE
        return _SERVICE_CATEGORIES.get(code, OperationFailureCategory.UNEXPECTED)
    if outcome.kind is OutcomeKind.CONTRACT_REJECTION:
        if code is None:
            return OperationFailureCategory.INVALID_CONTRACT
        return _REJECTION_CATEGORIES.get(code, OperationFailureCategory.UNEXPECTED)
    return OperationFailureCategory.UNEXPECTED
