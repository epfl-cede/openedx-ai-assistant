"""The OpenAI adapter's client and request configuration, observed at the gateway's HTTP boundary.

``providers.reply`` runs unchanged on the real ``openai`` SDK; only the HTTP
transport is the recorded fake gateway (``tests/fake_gateway.py``). The course
configuration comes from the package's own parser, as in production.
"""

import json

import pytest

from openedx_ai_assistant import providers
from openedx_ai_assistant.configuration import parse_assistant_settings

BASE_URL = "https://llm.internal.example:8443/api/v1"
MODEL = "provider-model-id"
SECRET_KEY = "sk-course-secret-value"
QUESTION = "And what is osmosis?"
MESSAGES = [
    {"role": "system", "content": "You are a biology teaching assistant."},
    {"role": "user", "content": "What is diffusion?"},
    {"role": "assistant", "content": "Movement from high to low concentration."},
    {"role": "user", "content": QUESTION},
]
THIRTY_SECONDS = {"connect": 30.0, "read": 30.0, "write": 30.0, "pool": 30.0}


def course_config(**section):
    return parse_assistant_settings(
        {"ai_assistant": {"base_url": BASE_URL, "model_name": MODEL, "api_key": SECRET_KEY, **section}}
    )


def test_question_is_moderated_at_the_course_gateway_before_the_completion(gateway):
    providers.reply(course_config(), MESSAGES)

    assert [(r.method, r.url) for r in gateway.requests] == [
        ("POST", "https://llm.internal.example:8443/api/v1/moderations"),
        ("POST", "https://llm.internal.example:8443/api/v1/chat/completions"),
    ]
    assert gateway.requests[0].json == {"input": QUESTION}


def test_completion_sends_model_conversation_and_configured_max_tokens(gateway):
    gateway.queue_answer("  Water moving across a membrane.\n")

    answer = providers.reply(course_config(max_tokens=321), MESSAGES)

    assert answer == "Water moving across a membrane."
    body = gateway.completion_requests()[0].json
    assert body["model"] == MODEL
    assert body["messages"] == MESSAGES
    assert body["max_tokens"] == 321
    assert body["temperature"] == 0.5


def test_completion_max_tokens_defaults_to_500(gateway):
    providers.reply(course_config(), MESSAGES)

    assert gateway.completion_requests()[0].json["max_tokens"] == 500


def test_every_gateway_request_has_a_30_second_timeout(gateway):
    providers.reply(course_config(), MESSAGES)

    assert len(gateway.requests) == 2
    assert [r.timeout for r in gateway.requests] == [THIRTY_SECONDS, THIRTY_SECONDS]


def test_failed_completion_is_not_retried(gateway):
    gateway.queue_completion_status(500)

    with pytest.raises(Exception):
        providers.reply(course_config(), MESSAGES)

    assert len(gateway.completion_requests()) == 1


@pytest.mark.parametrize(
    "section",
    [
        pytest.param({"api_key": ""}, id="empty-key"),
        pytest.param({"api_key": "   "}, id="blank-key"),
        pytest.param({"api_key": "your-openai-api-key-here"}, id="placeholder-key"),
        pytest.param({"api_key": None}, id="null-key"),
    ],
)
def test_missing_key_is_sent_as_the_empty_sentinel(gateway, section):
    providers.reply(course_config(**section), MESSAGES)

    assert len(gateway.requests) == 2
    for request in gateway.requests:
        assert request.headers["Authorization"] == "Bearer EMPTY"
        assert "your-openai-api-key-here" not in json.dumps(request.json)


def test_course_key_is_sent_only_in_the_authorization_header(gateway):
    providers.reply(course_config(), MESSAGES)

    assert len(gateway.requests) == 2
    for request in gateway.requests:
        assert request.headers["Authorization"] == f"Bearer {SECRET_KEY}"
        assert SECRET_KEY not in request.url
        assert SECRET_KEY not in json.dumps(request.json)
        other_headers = [value for name, value in request.headers.items() if name.lower() != "authorization"]
        assert not any(SECRET_KEY in value for value in other_headers)
