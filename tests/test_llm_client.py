"""Tests for OpenAI client configuration and safe error handling."""

from types import SimpleNamespace

import pytest

import app.llm.client as client_module
from app.config import Settings
from app.llm.client import (
    OpenAIClient,
    OpenAIClientConfigurationError,
    OpenAIRequestError,
    OpenAIRequestTimeoutError,
)


class FakeResponses:
    def __init__(self, result: object = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


class FakeTimeout(Exception):
    pass


class FakeAPIError(Exception):
    pass


def _settings() -> Settings:
    return Settings(
        OPENAI_API_KEY="super-secret-test-key",
        OPENAI_MODEL="test-model",
    )


def test_client_uses_model_key_and_timeout_from_configuration() -> None:
    responses = FakeResponses(SimpleNamespace(output_text="Grounded response"))
    sdk_client = SimpleNamespace(responses=responses)
    captured: dict[str, object] = {}

    def factory(settings: Settings, timeout: float) -> object:
        captured["api_key"] = settings.openai_api_key.get_secret_value()
        captured["timeout"] = timeout
        return sdk_client

    client = OpenAIClient(
        _settings(),
        timeout_seconds=12.5,
        client_factory=factory,
    )

    assert client.create_response("Compose from evidence") == "Grounded response"
    assert captured == {"api_key": "super-secret-test-key", "timeout": 12.5}
    assert responses.calls == [
        {
            "model": "test-model",
            "input": "Compose from evidence",
            "timeout": 12.5,
        }
    ]


def test_client_reads_application_settings_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = FakeResponses(SimpleNamespace(output_text="Configured response"))
    monkeypatch.setattr(client_module, "get_settings", _settings)

    client = OpenAIClient(sdk_client=SimpleNamespace(responses=responses))

    assert client.create_response("Use configured model") == "Configured response"
    assert responses.calls[0]["model"] == "test-model"


def test_client_is_disabled_cleanly_without_api_key() -> None:
    settings = Settings(OPENAI_MODEL="test-model")

    with pytest.raises(
        OpenAIClientConfigurationError,
        match="no API key is configured",
    ):
        OpenAIClient(settings, sdk_client=object())


def test_timeout_error_does_not_expose_prompt_or_secret() -> None:
    responses = FakeResponses(error=FakeTimeout("member data and secret key"))
    client = OpenAIClient(
        _settings(),
        sdk_client=SimpleNamespace(responses=responses),
        timeout_errors=(FakeTimeout,),
        api_errors=(FakeAPIError,),
    )

    with pytest.raises(OpenAIRequestTimeoutError) as caught:
        client.create_response("private member question")

    message = str(caught.value)
    assert "private member question" not in message
    assert "super-secret-test-key" not in message
    assert "member data" not in message


def test_api_error_is_replaced_with_safe_message() -> None:
    responses = FakeResponses(error=FakeAPIError("unsafe upstream details"))
    client = OpenAIClient(
        _settings(),
        sdk_client=SimpleNamespace(responses=responses),
        timeout_errors=(FakeTimeout,),
        api_errors=(FakeAPIError,),
    )

    with pytest.raises(OpenAIRequestError, match="could not be completed") as caught:
        client.create_response("member information")

    assert "unsafe upstream details" not in str(caught.value)


def test_missing_output_text_raises_clear_error() -> None:
    responses = FakeResponses(SimpleNamespace(output_text=None))
    client = OpenAIClient(
        _settings(),
        sdk_client=SimpleNamespace(responses=responses),
    )

    with pytest.raises(OpenAIRequestError, match="usable text"):
        client.create_response("Compose from evidence")


def test_invalid_timeout_is_rejected_before_client_creation() -> None:
    with pytest.raises(OpenAIClientConfigurationError, match="greater than zero"):
        OpenAIClient(_settings(), timeout_seconds=0, sdk_client=object())
