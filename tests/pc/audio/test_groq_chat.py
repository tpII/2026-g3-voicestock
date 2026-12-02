"""HTTP wrapper for the Groq chat call. No live API call is made."""

from collections.abc import Callable

import httpx
import pytest

from pc.audio.groq_chat import GroqChatPoster
from pc.interpretation.providers import ProviderError, ProviderFailureKind

SECRET = "super-secret-groq-key"


def _poster(handler: Callable[[httpx.Request], httpx.Response]) -> GroqChatPoster:
    return GroqChatPoster(
        api_key=SECRET,
        timeout_seconds=5,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_success_returns_the_json_object() -> None:
    body = {"choices": [{"message": {"content": "{}"}}]}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == f"Bearer {SECRET}"
        return httpx.Response(200, json=body)

    assert _poster(handler)({"model": "openai/gpt-oss-20b"}) == body


def test_timeout_is_classified_without_the_response_text() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"slow {SECRET}")

    with pytest.raises(ProviderError) as caught:
        _poster(handler)({"model": "openai/gpt-oss-20b"})

    assert caught.value.kind is ProviderFailureKind.TIMEOUT
    assert SECRET not in str(caught.value)


@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectError("connection refused"),
        httpx.ReadError("connection reset"),
        httpx.RemoteProtocolError("server disconnected"),
    ],
)
def test_transport_errors_are_unavailable(error: httpx.TransportError) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    with pytest.raises(ProviderError) as caught:
        _poster(handler)({"model": "openai/gpt-oss-20b"})

    assert caught.value.kind is ProviderFailureKind.UNAVAILABLE
    assert str(caught.value) == "interpretation provider is unavailable"


@pytest.mark.parametrize("status_code", [429, 502, 503, 504])
def test_unavailable_statuses_do_not_include_the_body(status_code: int) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, text=SECRET)

    with pytest.raises(ProviderError) as caught:
        _poster(handler)({"model": "openai/gpt-oss-20b"})

    assert caught.value.kind is ProviderFailureKind.UNAVAILABLE
    assert SECRET not in str(caught.value)
    assert f"HTTP {status_code}" in str(caught.value)


def test_http_failure_hides_the_body() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == f"Bearer {SECRET}"
        return httpx.Response(500, text=SECRET)

    poster = GroqChatPoster(
        api_key=SECRET,
        timeout_seconds=5,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    with pytest.raises(ProviderError) as caught:
        poster({"model": "openai/gpt-oss-20b"})
    assert caught.value.kind is ProviderFailureKind.FAILED
    assert SECRET not in str(caught.value)
    assert "HTTP 500" in str(caught.value)


def test_malformed_json_hides_the_body(caplog: pytest.LogCaptureFixture) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=f"not-json {SECRET}")

    poster = GroqChatPoster(
        api_key=SECRET,
        timeout_seconds=5,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    with (
        caplog.at_level("DEBUG"),
        pytest.raises(ProviderError, match="not JSON") as caught,
    ):
        poster({"model": "openai/gpt-oss-20b"})
    assert caught.value.kind is ProviderFailureKind.FAILED
    assert SECRET not in caplog.text


def test_unexpected_client_error_hides_the_secret(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class ExplodingClient:
        def post(self, *args: object, **kwargs: object) -> object:
            raise RuntimeError(f"Bearer {SECRET} raw-audio")

    poster = GroqChatPoster(
        api_key=SECRET,
        timeout_seconds=5,
        client=ExplodingClient(),  # type: ignore[arg-type]
    )
    with (
        caplog.at_level("DEBUG"),
        pytest.raises(ProviderError, match="failed") as caught,
    ):
        poster({"model": "openai/gpt-oss-20b"})
    assert caught.value.kind is ProviderFailureKind.FAILED
    assert SECRET not in caplog.text
    assert "raw-audio" not in caplog.text
