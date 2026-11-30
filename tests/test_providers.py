"""Slice 8: real OpenAI adapter client construction (no network).

Observable behavior under test (SPEC section 3/4/8 seam 3, plan section 6
row 8): ``AssistantProvider`` builds the OpenAI 1.x client from the validated
``Configuration`` with the exact gateway URL, model, empty-key behavior, fixed
30 s timeout, ``max_retries=0``, and ``max_tokens`` — all observable through
the constructed SDK client / completion request, never a real network call.

The empty-key case follows the behavioral reference's ``get_openai_client``
behavior: a missing/placeholder key (already normalized to ``""`` by
``configuration.validate_ai_assistant``) is passed to the SDK as the
conventional ``"EMPTY"`` sentinel, because the OpenAI 1.x/2.x SDK refuses
a literal empty ``api_key`` (SPEC section 3: "use the OpenAI client empty-key
behavior shown by the reference").
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import openedx_ai_assistant.providers as providers
from openedx_ai_assistant.configuration import Configuration, validate_ai_assistant
from openedx_ai_assistant.providers import (
    EMPTY_API_KEY,
    PROVIDER_ERROR_MESSAGE,
    AssistantProvider,
    ProviderError,
)

PLACEHOLDER_API_KEY = "your-openai-api-key-here"
BASE_URL = "https://gateway.example.com/v1"
MODEL_NAME = "provider-model-id"


def _config(**overrides) -> Configuration:
    values = {
        "base_url": BASE_URL,
        "model_name": MODEL_NAME,
        "api_key": "sk-course-key",
        "max_tokens": 500,
        "context_text": "You are a helpful teaching assistant.",
        "include_course_overview": True,
    }
    values.update(overrides)
    return Configuration(**values)


class RecordingCompletions:
    """Records ``client.chat.completions.create`` kwargs verbatim."""

    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="fake"))]
        )


class RecordingChat:
    def __init__(self):
        self.completions = RecordingCompletions()


class RecordingOpenAI:
    """Stand-in for ``openai.OpenAI``; records the constructor kwargs exactly."""

    instances = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.chat = RecordingChat()
        RecordingOpenAI.instances.append(self)


@pytest.fixture
def recording_openai(monkeypatch):
    RecordingOpenAI.instances = []
    monkeypatch.setattr(providers, "OpenAI", RecordingOpenAI)
    return RecordingOpenAI


def _last_client():
    return RecordingOpenAI.instances[-1]


def test_client_is_constructed_with_validated_configuration(recording_openai):
    AssistantProvider(_config())

    kwargs = _last_client().kwargs
    assert kwargs["base_url"] == BASE_URL
    assert kwargs["api_key"] == "sk-course-key"
    assert kwargs["timeout"] == 30
    assert kwargs["max_retries"] == 0


def test_timeout_is_30_and_retries_are_zero(recording_openai):
    AssistantProvider(_config())

    assert _last_client().kwargs["timeout"] == 30
    assert _last_client().kwargs["max_retries"] == 0


@pytest.mark.parametrize(
    "raw",
    [
        {"base_url": BASE_URL, "model_name": MODEL_NAME},  # key missing
        {
            "base_url": BASE_URL,
            "model_name": MODEL_NAME,
            "api_key": PLACEHOLDER_API_KEY,
        },
    ],
)
def test_missing_or_placeholder_api_key_is_empty_sentinel(recording_openai, raw):
    configuration = validate_ai_assistant(raw)
    assert configuration.api_key == ""  # placeholder is never kept by config

    AssistantProvider(configuration)

    assert _last_client().kwargs["api_key"] == EMPTY_API_KEY


def test_real_api_key_passed_verbatim(recording_openai):
    AssistantProvider(_config(api_key="sk-real-key"))

    assert _last_client().kwargs["api_key"] == "sk-real-key"


def test_complete_forwards_model_messages_and_max_tokens(recording_openai):
    provider = AssistantProvider(_config(max_tokens=500))
    messages = [{"role": "user", "content": "hello"}]

    result = provider.complete(messages)

    create_kwargs = _last_client().chat.completions.calls[0]
    assert create_kwargs["model"] == MODEL_NAME
    assert create_kwargs["messages"] == messages
    assert create_kwargs["max_tokens"] == 500
    # The adapter maps the SDK response back to plain assistant text.
    assert result == "fake"


def test_complete_uses_configured_max_tokens(recording_openai):
    AssistantProvider(_config(max_tokens=1234)).complete(
        [{"role": "user", "content": "hi"}]
    )

    assert _last_client().chat.completions.calls[0]["max_tokens"] == 1234


@pytest.mark.parametrize(
    "content",
    [None, "", "   ", 123, {"text": "not plain text"}],
    ids=["none", "empty", "whitespace", "integer", "mapping"],
)
def test_complete_maps_empty_or_unknown_content_to_stable_error(
    monkeypatch, content
):
    class ContentCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(message=SimpleNamespace(content=content))
                ]
            )

    class ContentChat:
        def __init__(self):
            self.completions = ContentCompletions()

    class ContentOpenAI:
        def __init__(self, **kwargs):
            self.chat = ContentChat()

    monkeypatch.setattr(providers, "OpenAI", ContentOpenAI)
    provider = AssistantProvider(_config())

    with pytest.raises(ProviderError) as exc_info:
        provider.complete([{"role": "user", "content": "hi"}])

    assert str(exc_info.value) == PROVIDER_ERROR_MESSAGE
    assert exc_info.value.__cause__ is None


def test_complete_maps_provider_failure_to_stable_error(monkeypatch):
    class RaisingCompletions:
        def create(self, **kwargs):
            raise RuntimeError("raw provider body: <html>timeout</html>")

    class RaisingChat:
        def __init__(self):
            self.completions = RaisingCompletions()

    class RaisingOpenAI:
        def __init__(self, **kwargs):
            self.chat = RaisingChat()

    monkeypatch.setattr(providers, "OpenAI", RaisingOpenAI)
    provider = AssistantProvider(_config())

    with pytest.raises(ProviderError) as exc_info:
        provider.complete([{"role": "user", "content": "hi"}])

    assert str(exc_info.value) == PROVIDER_ERROR_MESSAGE
    assert "raw provider body" not in str(exc_info.value)
    assert exc_info.value.__cause__ is None


def test_real_sdk_client_construction_is_observable_without_network():
    # No monkeypatch: construct the real openai.OpenAI 1.x client. Construction
    # performs no network I/O; the config is stored on the client and asserted.
    provider = AssistantProvider(_config(api_key=""))

    assert str(provider.client.base_url).rstrip("/") == BASE_URL
    assert provider.client.api_key == EMPTY_API_KEY
    assert provider.client.timeout == 30
    assert provider.client.max_retries == 0


def test_real_sdk_accepts_real_api_key():
    provider = AssistantProvider(_config(api_key="sk-real-key"))

    assert provider.client.api_key == "sk-real-key"
