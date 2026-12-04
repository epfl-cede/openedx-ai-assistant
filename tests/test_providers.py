"""Real OpenAI SDK configuration, moderation, and safe error mapping."""

from types import SimpleNamespace

import httpx
import pytest
from django.contrib.auth import get_user_model
from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    PermissionDeniedError,
    RateLimitError,
)

from openedx_ai_assistant import conversations, lms, providers
from openedx_ai_assistant.configuration import CourseConfig

COURSE = "course-v1:Example+Provider+2026"


def make_config(**overrides):
    values = {
        "base_url": "https://gateway.example.com/v1",
        "model_name": "course-model",
        "api_key": "sk-course-secret",
        "max_tokens": 700,
    }
    values.update(overrides)
    return CourseConfig(**values)


def sdk_error(error_class, status):
    request = httpx.Request("POST", "https://provider.invalid/v1/private")
    response = httpx.Response(status, request=request)
    return error_class(
        "sensitive provider detail containing sk-course-secret",
        response=response,
        body=None,
    )


def request_error(error_class):
    request = httpx.Request("POST", "https://provider.invalid/v1/private")
    if error_class is APITimeoutError:
        return error_class(request)
    return error_class(
        message="sensitive provider detail containing sk-course-secret",
        request=request,
    )


def install_client(monkeypatch, client):
    monkeypatch.setattr(providers, "OpenAI", lambda **kwargs: client)


def allowed_moderation_client(completions):
    moderations = SimpleNamespace(
        create=lambda **kwargs: SimpleNamespace(
            results=[SimpleNamespace(flagged=False)]
        )
    )
    return SimpleNamespace(
        moderations=moderations,
        chat=SimpleNamespace(completions=completions),
    )


def assert_safe_error(error, code, caplog):
    assert error.value.code == code
    public_text = str(error.value)
    assert public_text
    assert "sensitive provider detail" not in public_text
    assert "sk-course-secret" not in public_text
    assert "provider.invalid" not in public_text
    assert "Traceback" not in public_text
    assert caplog.text == ""


@pytest.fixture(autouse=True)
def network_forbidden(monkeypatch):
    import socket

    def forbidden(*args, **kwargs):
        raise AssertionError("real network access attempted")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)


def test_sdk_configuration_and_moderation_disabled_fail_open(monkeypatch):
    construction = []
    moderation_calls = []

    class DisabledModerations:
        def create(self, **kwargs):
            moderation_calls.append(kwargs)
            raise sdk_error(PermissionDeniedError, 403)

    client = SimpleNamespace(moderations=DisabledModerations())
    monkeypatch.setattr(
        providers, "OpenAI", lambda **kwargs: construction.append(kwargs) or client
    )
    provider = providers.OpenAIProvider(make_config(api_key=""))

    assert provider.moderate("A safe question") is None
    assert construction == [
        {
            "base_url": "https://gateway.example.com/v1",
            "api_key": "EMPTY",
            "timeout": 30,
            "max_retries": 0,
        }
    ]
    assert moderation_calls == [{"input": "A safe question"}]


@pytest.mark.parametrize("configured_key", ["", "your-openai-api-key-here"])
def test_empty_and_placeholder_keys_use_the_gateway_sentinel(
    monkeypatch, configured_key
):
    construction = []
    client = SimpleNamespace()
    monkeypatch.setattr(
        providers, "OpenAI", lambda **kwargs: construction.append(kwargs) or client
    )

    providers.OpenAIProvider(make_config(api_key=configured_key))

    assert construction[0]["api_key"] == "EMPTY"


def test_configured_key_is_sent_only_to_the_sdk_constructor(monkeypatch):
    construction = []
    client = SimpleNamespace()
    monkeypatch.setattr(
        providers, "OpenAI", lambda **kwargs: construction.append(kwargs) or client
    )

    providers.OpenAIProvider(make_config())

    assert construction[0]["api_key"] == "sk-course-secret"


def test_completion_sends_exact_model_history_and_token_arguments(monkeypatch):
    completion_calls = []
    messages = [
        {"role": "system", "content": "Teach accurately."},
        {"role": "user", "content": "Question"},
    ]

    class Completions:
        def create(self, **kwargs):
            completion_calls.append(kwargs)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="  A complete answer.  ")
                    )
                ]
            )

    install_client(monkeypatch, allowed_moderation_client(Completions()))
    provider = providers.OpenAIProvider(make_config())

    assert provider.complete(messages) == "A complete answer."
    assert completion_calls == [
        {
            "model": "course-model",
            "messages": messages,
            "max_tokens": 700,
        }
    ]


def test_unflagged_moderation_allows_completion(monkeypatch):
    class Completions:
        def create(self, **kwargs):
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="answer"))]
            )

    client = allowed_moderation_client(Completions())
    install_client(monkeypatch, client)
    provider = providers.OpenAIProvider(make_config())

    assert provider.moderate("question") is None


def test_flagged_moderation_is_a_stable_safe_error(monkeypatch, caplog):
    moderations = SimpleNamespace(
        create=lambda **kwargs: SimpleNamespace(results=[SimpleNamespace(flagged=True)])
    )
    install_client(monkeypatch, SimpleNamespace(moderations=moderations))
    provider = providers.OpenAIProvider(make_config())

    with pytest.raises(providers.ProviderError) as error:
        provider.moderate("flagged question")

    assert_safe_error(error, "flagged", caplog)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (sdk_error(AuthenticationError, 401), "authentication"),
        (request_error(APITimeoutError), "timeout"),
        (sdk_error(RateLimitError, 429), "rate_limit"),
        (request_error(APIConnectionError), "connection"),
        (RuntimeError("sensitive provider detail"), "provider_error"),
    ],
)
def test_moderation_failures_other_than_disabled_are_not_fail_open(
    monkeypatch, caplog, error, code
):
    calls = []

    class FailingModerations:
        def create(self, **kwargs):
            calls.append(kwargs)
            raise error

    install_client(monkeypatch, SimpleNamespace(moderations=FailingModerations()))
    provider = providers.OpenAIProvider(make_config())

    with pytest.raises(providers.ProviderError) as caught:
        provider.moderate("question")

    assert_safe_error(caught, code, caplog)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "response",
    [
        None,
        SimpleNamespace(results=[]),
        SimpleNamespace(results=[SimpleNamespace(flagged=None)]),
        SimpleNamespace(results=[None]),
    ],
)
def test_malformed_moderation_responses_fail_safely(monkeypatch, caplog, response):
    moderations = SimpleNamespace(create=lambda **kwargs: response)
    install_client(monkeypatch, SimpleNamespace(moderations=moderations))
    provider = providers.OpenAIProvider(make_config())

    with pytest.raises(providers.ProviderError) as error:
        provider.moderate("question")

    assert_safe_error(error, "malformed_response", caplog)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (sdk_error(AuthenticationError, 401), "authentication"),
        (request_error(APITimeoutError), "timeout"),
        (sdk_error(RateLimitError, 429), "rate_limit"),
        (request_error(APIConnectionError), "connection"),
        (RuntimeError("sensitive provider detail"), "provider_error"),
    ],
)
def test_completion_failures_are_mapped_once_without_retries_or_leaks(
    monkeypatch, caplog, error, code
):
    completion_calls = []

    class FailingCompletions:
        def create(self, **kwargs):
            completion_calls.append(kwargs)
            raise error

    install_client(monkeypatch, allowed_moderation_client(FailingCompletions()))
    provider = providers.OpenAIProvider(make_config())

    with pytest.raises(providers.ProviderError) as caught:
        provider.complete([{"role": "user", "content": "question"}])

    assert_safe_error(caught, code, caplog)
    assert len(completion_calls) == 1


@pytest.mark.parametrize(
    "response",
    [
        None,
        SimpleNamespace(choices=[]),
        SimpleNamespace(choices=[None]),
        SimpleNamespace(choices=[SimpleNamespace(message=None)]),
        SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=None))]
        ),
        SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="  \n "))]
        ),
        SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=123))]
        ),
    ],
)
def test_empty_and_malformed_completion_responses_fail_safely(
    monkeypatch, caplog, response
):
    completions = SimpleNamespace(create=lambda **kwargs: response)
    install_client(monkeypatch, allowed_moderation_client(completions))
    provider = providers.OpenAIProvider(make_config())

    with pytest.raises(providers.ProviderError) as error:
        provider.complete([{"role": "user", "content": "question"}])

    assert_safe_error(error, "malformed_response", caplog)


def test_sdk_initialization_failure_is_safe(monkeypatch, caplog):
    def fail_initialization(**kwargs):
        raise ValueError("sk-course-secret sensitive provider detail")

    monkeypatch.setattr(providers, "OpenAI", fail_initialization)

    with pytest.raises(providers.ProviderError) as error:
        providers.OpenAIProvider(make_config())

    assert_safe_error(error, "provider_error", caplog)


@pytest.fixture
def learner():
    user = get_user_model().objects.create_user(username="provider-learner")
    yield user
    user.delete()


@pytest.fixture
def configured_provider_course(monkeypatch):
    config = make_config(include_course_overview=False)
    course = SimpleNamespace(
        other_course_settings={
            "ai_assistant": {
                "base_url": config.base_url,
                "model_name": config.model_name,
                "api_key": config.api_key,
                "max_tokens": config.max_tokens,
                "include_course_overview": False,
            }
        }
    )
    monkeypatch.setattr(lms, "get_course_block", lambda course_key: course)


def test_real_provider_completion_timeout_preserves_prior_history(
    monkeypatch, learner, configured_provider_course
):
    snapshot = conversations.start_conversation(learner, COURSE)
    conversations.append_completion(
        learner, COURSE, snapshot.generation, "prior question", "prior answer"
    )
    before = conversations.get_history(learner, COURSE)

    class TimeoutCompletions:
        def create(self, **kwargs):
            raise request_error(APITimeoutError)

    install_client(monkeypatch, allowed_moderation_client(TimeoutCompletions()))

    with pytest.raises(providers.ProviderError) as error:
        conversations.ask(learner, COURSE, "new question")

    assert error.value.code == "timeout"
    assert conversations.get_history(learner, COURSE) == before


def test_real_provider_flagged_question_never_calls_completion_or_persists(
    monkeypatch, learner, configured_provider_course
):
    completion_calls = []
    moderations = SimpleNamespace(
        create=lambda **kwargs: SimpleNamespace(results=[SimpleNamespace(flagged=True)])
    )
    completions = SimpleNamespace(
        create=lambda **kwargs: completion_calls.append(kwargs)
    )
    install_client(
        monkeypatch,
        SimpleNamespace(
            moderations=moderations,
            chat=SimpleNamespace(completions=completions),
        ),
    )

    with pytest.raises(providers.ProviderError) as error:
        conversations.ask(learner, COURSE, "flagged question")

    assert error.value.code == "flagged"
    assert completion_calls == []
    assert conversations.get_history(learner, COURSE) == []
