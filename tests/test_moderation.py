"""Slice 11: moderation guardrails in ``providers`` + ``chat`` blocking.

Observable behavior under test (SPEC section 2/9, plan section 6 row 11):

- ``AssistantProvider.moderate(text)`` calls ``client.moderations.create(
  input=text)`` before completion and blocks flagged input with a specific
  learner-safe error;
- a gateway with its ``/moderations`` endpoint disabled fails open exactly as
  the behavioral reference does (its moderation guardrail: the gateway
  rejects the request with HTTP 403 / "passthrough disabled", which the
  OpenAI SDK raises as ``PermissionDeniedError``) and completion still runs;
- every other moderation failure (authentication, timeout, connection,
  rate-limit, malformed response) becomes the stable ``ProviderError``;
- ``conversations.chat`` runs moderation before completion and, on flagged
  input, performs no completion and persists nothing.

A fake OpenAI client drives the real ``AssistantProvider`` adapter; no network
is involved (SPEC section 8 seam 3).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from opaque_keys.edx.keys import CourseKey
from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    PermissionDeniedError,
    RateLimitError,
)

import openedx_ai_assistant.providers as providers
from openedx_ai_assistant.configuration import Configuration
from openedx_ai_assistant.conversations import chat, history
from openedx_ai_assistant.providers import (
    FLAGGED_INPUT_MESSAGE,
    PROVIDER_ERROR_MESSAGE,
    AssistantProvider,
    FlaggedInputError,
    ProviderError,
)

COURSE_ID = "course-v1:Test+Course+2024"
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


def _moderation_response(flagged):
    return SimpleNamespace(results=[SimpleNamespace(flagged=flagged)])


def _completion_response(content="assistant reply"):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def _api_status_error(cls, status_code, message):
    """Build an OpenAI SDK status error without a real HTTP round-trip."""
    response = SimpleNamespace(
        status_code=status_code,
        request=SimpleNamespace(),
        headers=SimpleNamespace(get=lambda name: None),
    )
    return cls(message, response=response, body=None)


class FakeModerations:
    def __init__(self, on_create):
        self._on_create = on_create
        self.calls = []

    def create(self, input):
        self.calls.append(input)
        return self._on_create(input)


class FakeCompletions:
    def __init__(self, on_create):
        self._on_create = on_create
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self._on_create(kwargs)


class FakeChat:
    def __init__(self, completions):
        self.completions = completions


class FakeOpenAI:
    def __init__(self, *, moderations_create, completions_create):
        self.moderations = FakeModerations(moderations_create)
        self.chat = FakeChat(FakeCompletions(completions_create))


@pytest.fixture
def make_provider(monkeypatch):
    def _make(
        moderations_create,
        completions_create=lambda kwargs: _completion_response(),
    ):
        fake = FakeOpenAI(
            moderations_create=moderations_create,
            completions_create=completions_create,
        )
        monkeypatch.setattr(providers, "OpenAI", lambda **kwargs: fake)
        return AssistantProvider(_config()), fake

    return _make


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


def test_moderate_calls_moderations_create_with_text(make_provider):
    provider, fake = make_provider(lambda input: _moderation_response(False))

    result = provider.moderate("plain question")

    assert result is None
    assert fake.moderations.calls == ["plain question"]


def test_moderate_flagged_raises_specific_blocked_error(make_provider):
    provider, fake = make_provider(lambda input: _moderation_response(True))

    with pytest.raises(FlaggedInputError) as exc_info:
        provider.moderate("violent input")

    assert str(exc_info.value) == FLAGGED_INPUT_MESSAGE
    assert fake.moderations.calls == ["violent input"]


def test_moderate_disabled_endpoint_fails_open(make_provider):
    def disabled(_input):
        raise _api_status_error(
            PermissionDeniedError,
            403,
            "The gateway disabled the /moderations passthrough.",
        )

    provider, _fake = make_provider(disabled)

    # Moderation is unavailable, not an error: proceed to completion.
    assert provider.moderate("hello") is None


def test_moderate_authentication_error_raises_stable_error(make_provider):
    def auth_error(_input):
        raise _api_status_error(
            AuthenticationError,
            401,
            "invalid api key",
        )

    provider, _fake = make_provider(auth_error)

    with pytest.raises(ProviderError) as exc_info:
        provider.moderate("hello")

    assert str(exc_info.value) == PROVIDER_ERROR_MESSAGE
    assert "invalid api key" not in str(exc_info.value)
    assert exc_info.value.__cause__ is None


def test_moderate_timeout_raises_stable_error(make_provider):
    def timed_out(_input):
        raise APITimeoutError(request=SimpleNamespace())

    provider, _fake = make_provider(timed_out)

    with pytest.raises(ProviderError) as exc_info:
        provider.moderate("hello")

    assert str(exc_info.value) == PROVIDER_ERROR_MESSAGE
    assert exc_info.value.__cause__ is None


def test_moderate_rate_limit_error_raises_stable_error(make_provider):
    def rate_limited(_input):
        raise _api_status_error(
            RateLimitError,
            429,
            "rate limit exceeded",
        )

    provider, _fake = make_provider(rate_limited)

    with pytest.raises(ProviderError) as exc_info:
        provider.moderate("hello")

    assert str(exc_info.value) == PROVIDER_ERROR_MESSAGE
    assert "rate limit exceeded" not in str(exc_info.value)
    assert exc_info.value.__cause__ is None


def test_moderate_connection_error_raises_stable_error(make_provider):
    def connection_error(_input):
        raise APIConnectionError(
            message="connection reset",
            request=SimpleNamespace(),
        )

    provider, _fake = make_provider(connection_error)

    with pytest.raises(ProviderError) as exc_info:
        provider.moderate("hello")

    assert str(exc_info.value) == PROVIDER_ERROR_MESSAGE
    assert "connection reset" not in str(exc_info.value)
    assert exc_info.value.__cause__ is None


def test_moderate_empty_results_raises_stable_error(make_provider):
    provider, _fake = make_provider(lambda _input: SimpleNamespace(results=[]))

    with pytest.raises(ProviderError) as exc_info:
        provider.moderate("hello")

    assert str(exc_info.value) == PROVIDER_ERROR_MESSAGE
    assert exc_info.value.__cause__ is None


def test_moderate_malformed_result_without_flagged_raises_stable_error(
    make_provider
):
    provider, _fake = make_provider(
        lambda _input: SimpleNamespace(results=[SimpleNamespace()])
    )

    with pytest.raises(ProviderError) as exc_info:
        provider.moderate("hello")

    assert str(exc_info.value) == PROVIDER_ERROR_MESSAGE
    assert exc_info.value.__cause__ is None


@pytest.mark.django_db(transaction=True)
def test_chat_flagged_input_blocks_completion_and_persists_nothing(
    make_provider, learner, course_key
):
    provider, fake = make_provider(lambda input: _moderation_response(True))

    with pytest.raises(FlaggedInputError):
        chat(
            learner,
            course_key,
            "flagged question",
            provider=provider,
            configuration=_config(),
        )

    # Blocked: completion never ran and nothing was persisted.
    assert fake.chat.completions.calls == []
    assert history(learner, course_key) == []


@pytest.mark.django_db(transaction=True)
def test_chat_disabled_moderation_fails_open_and_completion_runs(
    make_provider, learner, course_key
):
    def disabled(_input):
        raise _api_status_error(
            PermissionDeniedError,
            403,
            "The gateway disabled the /moderations passthrough.",
        )

    provider, fake = make_provider(disabled)

    answer = chat(
        learner, course_key, "hello", provider=provider, configuration=_config()
    )

    # Moderation was unavailable and completion still ran and persisted.
    assert answer == "assistant reply"
    assert len(fake.chat.completions.calls) == 1
    assert history(learner, course_key) == [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "assistant reply"},
    ]
