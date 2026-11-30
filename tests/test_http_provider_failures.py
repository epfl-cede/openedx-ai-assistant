"""Gateway failures and moderation outcomes, observed through the ask and history endpoints.

The AI gateway is the real ``openai`` SDK over a mock HTTP transport
(``tests/fake_gateway.py``); edx-platform is the source-verified fake
(``tests/conftest.py``). Logs are captured at INFO, the LMS root logger level
(``openedx/core/lib/logsettings.py:251-254`` at ``EDX_PLATFORM_SHA``).
"""

import json
import logging

import httpx
import pytest
from opaque_keys.edx.keys import CourseKey

from tests import fake_lms
from tests.fake_gateway import FakeGateway

COURSE_ID = "course-v1:edX+Demo+2025"
COURSE_KEY = CourseKey.from_string(COURSE_ID)
BASE_URL = "https://llm.internal.example:8443/api/v1"
SECRET_KEY = "sk-course-secret-value"
SETTINGS = {
    "ai_assistant": {
        "base_url": BASE_URL,
        "model_name": "provider-model-id",
        "api_key": SECRET_KEY,
    }
}

# Text that would reveal the gateway, its credentials, or an internal exception.
LEAK_MARKERS = [
    SECRET_KEY,
    "llm.internal.example",
    "provider-model-id",
    FakeGateway.ERROR_DETAIL,
    "Error code",
    "Request timed out",
    "Connection error",
    "Expecting value",
    "Traceback",
    "APIStatusError",
    "APITimeoutError",
    "APIConnectionError",
    "AuthenticationError",
    "PermissionDeniedError",
    "RateLimitError",
    "InternalServerError",
    "JSONDecodeError",
    "AttributeError",
    "ReadTimeout",
    "ConnectError",
]

MESSAGES = {
    "content_flagged": "Your question may contain disallowed content. Please revise your question.",
    "provider_auth": "The AI service rejected the course's credentials. Please contact the course team.",
    "provider_timeout": "The AI service did not respond within 30 seconds. Please try again.",
    "provider_unreachable": "Could not reach the AI service. Please try again later.",
    "provider_rate_limited": (
        "The AI service is receiving too many requests right now. Please wait a moment and try again."
    ),
    "provider_bad_response": "The AI service returned an empty or invalid response. Please try again.",
    "provider_error": "Something went wrong while contacting the AI service. Please try again.",
}

pytestmark = pytest.mark.django_db


@pytest.fixture
def learner_client(client, django_user_model):
    learner = django_user_model.objects.create_user(username="learner")
    fake_lms.add_course(fake_lms.FakeCourse(id=COURSE_KEY, other_course_settings=SETTINGS))
    fake_lms.enroll(learner, COURSE_KEY)
    client.force_login(learner)
    return client


@pytest.fixture
def info_logs(caplog):
    caplog.set_level(logging.INFO)
    return caplog


def ask(client, question):
    return client.post(
        f"/ai_assistant/courses/{COURSE_ID}/ask/",
        data=json.dumps({"question": question}),
        content_type="application/json",
    )


def history_messages(client):
    response = client.get(f"/ai_assistant/courses/{COURSE_ID}/history/")
    assert response.status_code == 200
    return response.json()["messages"]


def assert_learner_error(response, status, code):
    assert response.status_code == status
    assert response.json() == {"error": {"code": code, "message": MESSAGES[code]}}


def assert_nothing_leaked(text):
    leaked = [marker for marker in LEAK_MARKERS if marker in text]
    assert leaked == []


def json_body(status, content):
    return httpx.Response(status, content=content, headers={"Content-Type": "application/json"})


def html_body():
    return httpx.Response(200, content=b"<html><body>Gateway login</body></html>", headers={"Content-Type": "text/html"})


# --- moderation outcome ------------------------------------------------------------


def test_flagged_question_is_refused_without_a_completion_and_history_is_unchanged(learner_client, gateway):
    gateway.queue_answer("Cells are the unit of life.")
    ask(learner_client, "What is a cell?")
    gateway.queue_moderation(True)

    response = ask(learner_client, "A question the gateway flags")

    assert_learner_error(response, 422, "content_flagged")
    assert len(gateway.completion_requests()) == 1
    assert history_messages(learner_client) == [
        {"role": "user", "content": "What is a cell?"},
        {"role": "assistant", "content": "Cells are the unit of life.", "html": "<p>Cells are the unit of life.</p>"},
    ]


@pytest.mark.parametrize("status", [403, 404, 405, 501])
def test_disabled_moderation_endpoint_fails_open(learner_client, gateway, status):
    gateway.queue_moderation(status)
    gateway.queue_answer("Answered without moderation.")

    response = ask(learner_client, "Is moderation required?")

    assert response.status_code == 200
    answer = {
        "role": "assistant",
        "content": "Answered without moderation.",
        "html": "<p>Answered without moderation.</p>",
    }
    assert response.json()["answer"] == answer
    assert [r.url for r in gateway.requests] == [f"{BASE_URL}/moderations", f"{BASE_URL}/chat/completions"]
    assert history_messages(learner_client) == [{"role": "user", "content": "Is moderation required?"}, answer]


# --- failure mapping ---------------------------------------------------------------

FAILURES = [
    (401, 502, "provider_auth"),
    (httpx.ReadTimeout("read timed out"), 504, "provider_timeout"),
    (httpx.ConnectTimeout("connect timed out"), 504, "provider_timeout"),
    (httpx.ConnectError("name or service not known"), 503, "provider_unreachable"),
    (429, 429, "provider_rate_limited"),
    (500, 502, "provider_error"),
    (400, 502, "provider_error"),
    (503, 502, "provider_error"),
]

MODERATION_BAD_RESPONSES = [
    pytest.param(lambda: httpx.Response(200, json={"results": []}), id="empty-results"),
    pytest.param(lambda: httpx.Response(200, json={}), id="missing-results"),
    pytest.param(lambda: httpx.Response(200, json={"results": [{"categories": {}}]}), id="missing-flagged"),
    pytest.param(lambda: httpx.Response(200, json={"results": [{"flagged": "no"}]}), id="non-bool-flagged"),
    pytest.param(lambda: json_body(200, b"{not json"), id="invalid-json"),
    pytest.param(html_body, id="html-body"),
]

COMPLETION_BAD_RESPONSES = [
    pytest.param(lambda: httpx.Response(200, json={"choices": []}), id="empty-choices"),
    pytest.param(lambda: httpx.Response(200, json={}), id="missing-choices"),
    pytest.param(lambda: httpx.Response(200, json={"choices": [{"message": None}]}), id="null-message"),
    pytest.param(
        lambda: httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": None}}]}),
        id="null-content",
    ),
    pytest.param(
        lambda: httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": " \n\t"}}]}),
        id="blank-content",
    ),
    pytest.param(lambda: json_body(200, b"{not json"), id="invalid-json"),
    pytest.param(html_body, id="html-body"),
]


def failure_params():
    return [pytest.param(reply, status, code, id=f"{code}-{reply!r}"[:60]) for reply, status, code in FAILURES]


@pytest.mark.parametrize("reply, status, code", failure_params())
def test_moderation_failure_is_a_stable_learner_error(learner_client, gateway, info_logs, reply, status, code):
    gateway.queue_moderation(reply)

    response = ask(learner_client, "Will moderation work?")

    assert_learner_error(response, status, code)
    assert gateway.completion_requests() == []
    assert history_messages(learner_client) == []
    assert_nothing_leaked(response.content.decode())
    assert_nothing_leaked(info_logs.text)


@pytest.mark.parametrize("make_reply", MODERATION_BAD_RESPONSES)
def test_malformed_moderation_response_is_a_bad_response(learner_client, gateway, info_logs, make_reply):
    gateway.queue_moderation(make_reply())

    response = ask(learner_client, "Will moderation work?")

    assert_learner_error(response, 502, "provider_bad_response")
    assert gateway.completion_requests() == []
    assert history_messages(learner_client) == []
    assert_nothing_leaked(info_logs.text)


@pytest.mark.parametrize(
    "reply, status, code",
    failure_params()
    + [
        pytest.param(403, 502, "provider_error", id="completion-403-does-not-fail-open"),
        pytest.param(404, 502, "provider_error", id="completion-404-does-not-fail-open"),
    ],
)
def test_completion_failure_is_a_stable_learner_error(learner_client, gateway, info_logs, reply, status, code):
    gateway.queue_completion_reply(reply)

    response = ask(learner_client, "Will the completion work?")

    assert_learner_error(response, status, code)
    assert len(gateway.completion_requests()) == 1
    assert history_messages(learner_client) == []
    assert_nothing_leaked(response.content.decode())
    assert_nothing_leaked(info_logs.text)


@pytest.mark.parametrize("make_reply", COMPLETION_BAD_RESPONSES)
def test_empty_or_malformed_completion_is_a_bad_response(learner_client, gateway, info_logs, make_reply):
    gateway.queue_completion_reply(make_reply())

    response = ask(learner_client, "Will the completion work?")

    assert_learner_error(response, 502, "provider_bad_response")
    assert history_messages(learner_client) == []
    assert_nothing_leaked(info_logs.text)


def test_failure_after_an_exchange_keeps_the_earlier_history(learner_client, gateway):
    gateway.queue_answer("Mitochondria make ATP.")
    ask(learner_client, "What do mitochondria do?")
    gateway.queue_completion_status(500)

    assert_learner_error(ask(learner_client, "And ribosomes?"), 502, "provider_error")
    assert history_messages(learner_client) == [
        {"role": "user", "content": "What do mitochondria do?"},
        {"role": "assistant", "content": "Mitochondria make ATP.", "html": "<p>Mitochondria make ATP.</p>"},
    ]


# --- logging -----------------------------------------------------------------------


def test_failure_is_logged_with_its_code_and_course_only(learner_client, gateway, info_logs):
    gateway.queue_completion_reply(httpx.ReadTimeout("read timed out"))

    ask(learner_client, "Slow question?")

    plugin_records = [r for r in info_logs.records if r.name.startswith("openedx_ai_assistant")]
    assert [(r.levelno, r.getMessage()) for r in plugin_records] == [
        (logging.WARNING, f"openedx_ai_assistant provider failure code=provider_timeout course={COURSE_ID}")
    ]
    assert all(r.exc_info is None for r in plugin_records)


def test_successful_ask_logs_no_gateway_url_or_key(learner_client, gateway, info_logs):
    gateway.queue_answer("All good.")

    response = ask(learner_client, "Anything logged?")

    assert response.status_code == 200
    assert len(gateway.requests) == 2
    assert_nothing_leaked(info_logs.text)
