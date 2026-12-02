"""Raspberry Pi categories follow structured codes, not diagnostic text."""

from pi.pending_operation.failure import (
    OperationFailureCategory,
    category_for_outcome,
)
from pi.pending_operation.response import InterpretationOutcome, OutcomeKind

_MISLEADING = "timeout connection_failed empty_transcription unknown_product"


def _outcome(kind: OutcomeKind, code: str | None) -> InterpretationOutcome:
    return InterpretationOutcome(kind, _MISLEADING, code=code)


def test_the_same_detail_does_not_choose_the_category() -> None:
    timeout = category_for_outcome(
        _outcome(OutcomeKind.SERVICE_ERROR, "provider_timeout")
    )
    unavailable = category_for_outcome(
        _outcome(OutcomeKind.SERVICE_ERROR, "provider_unavailable")
    )
    failed = category_for_outcome(
        _outcome(OutcomeKind.SERVICE_ERROR, "provider_failure")
    )

    assert timeout is OperationFailureCategory.PROVIDER_TIMEOUT
    assert unavailable is OperationFailureCategory.PROVIDER_UNAVAILABLE
    assert failed is OperationFailureCategory.PROVIDER_FAILED


def test_a_missing_service_code_is_an_invalid_response() -> None:
    category = category_for_outcome(_outcome(OutcomeKind.SERVICE_ERROR, None))

    assert category is OperationFailureCategory.INVALID_RESPONSE


def test_an_unknown_code_stays_unexpected() -> None:
    category = category_for_outcome(
        _outcome(OutcomeKind.SERVICE_ERROR, "something_else")
    )

    assert category is OperationFailureCategory.UNEXPECTED
