"""HTTP call used by the Groq draft provider.

Failures become ``ProviderError`` values whose ``kind`` is the stable
category. Messages do not include the API key or the response body.

The request timeout is the httpx limit for each phase (connect, write, read
and pool). It is not an absolute deadline for the whole call, and a slow
response can reset the read timer. This module does not imitate that
deadline with a thread that could keep running after the caller gives up.
The Raspberry Pi client timeout remains the exit for the complete PC request.
"""

import logging
from typing import Any

import httpx

from pc.interpretation.providers import ProviderError, ProviderFailureKind

logger = logging.getLogger(__name__)

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
# Statuses that mean the provider is not serving this request. Other HTTP
# statuses are a failed call that did get an answer from the provider.
_UNAVAILABLE_STATUSES = frozenset({429, 502, 503, 504})


class GroqChatPoster:
    """POST one chat completion and return the decoded JSON object."""

    def __init__(
        self,
        *,
        api_key: str,
        timeout_seconds: float,
        client: httpx.Client,
    ) -> None:
        if not api_key.strip():
            raise ValueError("Groq API key must not be blank")
        if timeout_seconds <= 0:
            raise ValueError("LLM timeout must be positive")
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds
        self._client = client

    def __call__(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self._client.post(
                GROQ_CHAT_URL,
                json=payload,
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=self._timeout_seconds,
            )
            response.raise_for_status()
            body = response.json()
        except httpx.TimeoutException:
            logger.info("interpretation request timed out")
            raise ProviderError(
                "interpretation request timed out",
                kind=ProviderFailureKind.TIMEOUT,
            ) from None
        except httpx.HTTPStatusError as error:
            status_code = error.response.status_code
            logger.info("interpretation request failed")
            raise ProviderError(
                f"interpretation request failed with HTTP {status_code}",
                kind=_status_kind(status_code),
            ) from None
        except httpx.TransportError:
            logger.info("interpretation provider is unavailable")
            raise ProviderError(
                "interpretation provider is unavailable",
                kind=ProviderFailureKind.UNAVAILABLE,
            ) from None
        except httpx.HTTPError:
            logger.info("interpretation request failed")
            raise ProviderError(
                "interpretation request failed",
                kind=ProviderFailureKind.FAILED,
            ) from None
        except ValueError:
            logger.info("interpretation response was not accepted")
            raise ProviderError(
                "interpretation response is not JSON",
                kind=ProviderFailureKind.FAILED,
            ) from None
        except Exception:
            logger.info("interpretation request failed unexpectedly")
            raise ProviderError(
                "interpretation request failed",
                kind=ProviderFailureKind.FAILED,
            ) from None
        if not isinstance(body, dict):
            raise ProviderError(
                "interpretation response is not an object",
                kind=ProviderFailureKind.FAILED,
            )
        return body


def _status_kind(status_code: int) -> ProviderFailureKind:
    """Classify an HTTP status without reading the response body."""
    if status_code in _UNAVAILABLE_STATUSES:
        return ProviderFailureKind.UNAVAILABLE
    return ProviderFailureKind.FAILED
