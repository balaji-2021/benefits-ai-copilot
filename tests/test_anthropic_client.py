"""Tests for safe session-scoped Anthropic client behavior."""

from types import SimpleNamespace

import pytest

from app.llm.anthropic_client import AnthropicClient, AnthropicClientError


class FakeMessages:
    def __init__(self, *, result: object = None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.result


def test_claude_client_returns_text_without_putting_key_in_request() -> None:
    messages = FakeMessages(
        result=SimpleNamespace(
            content=[SimpleNamespace(type="text", text="Grounded response")]
        )
    )
    client = AnthropicClient(
        "session-secret",
        "test-claude",
        sdk_client=SimpleNamespace(messages=messages),
    )

    assert client.create_response("approved evidence") == "Grounded response"
    assert messages.calls == [
        {
            "model": "test-claude",
            "max_tokens": 2000,
            "messages": [{"role": "user", "content": "approved evidence"}],
        }
    ]
    assert "session-secret" not in repr(messages.calls)


def test_claude_error_hides_provider_details_and_key() -> None:
    messages = FakeMessages(error=RuntimeError("session-secret member details"))
    client = AnthropicClient(
        "session-secret",
        "test-claude",
        sdk_client=SimpleNamespace(messages=messages),
    )

    with pytest.raises(AnthropicClientError) as caught:
        client.create_response("member question")

    assert "session-secret" not in str(caught.value)
    assert "member details" not in str(caught.value)


def test_claude_requires_session_credentials() -> None:
    with pytest.raises(AnthropicClientError, match="requires an API key"):
        AnthropicClient("", "test-claude", sdk_client=object())
