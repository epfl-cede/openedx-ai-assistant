"""Course-scoped ask endpoint: questions, answers and their persistence, over HTTP.

Requests go through the Django test client against the LMS-mounted plugin URLs;
persistence is observed through later history requests. edx-platform is the
source-verified fake (``tests/conftest.py``); the AI gateway is the real
``openai`` SDK over a mock HTTP transport (``tests/fake_gateway.py``).
"""

import json

import pytest
from django.test import Client
from opaque_keys.edx.keys import CourseKey

from tests import fake_lms

COURSE_ID = "course-v1:edX+Demo+2025"
COURSE_KEY = CourseKey.from_string(COURSE_ID)

CONTEXT_TEXT = "You answer questions about the Demo course."
COMPLETE_SETTINGS = {
    "ai_assistant": {
        "base_url": "https://gateway.example.com/v1",
        "model_name": "provider-model-id",
        "api_key": "sk-course-secret-value",
        "context_text": CONTEXT_TEXT,
        # Course overview context is covered by tests/test_course_overview_context.py.
        "include_course_overview": False,
    }
}

pytestmark = pytest.mark.django_db


def ask_url(course_id=COURSE_ID):
    return f"/ai_assistant/courses/{course_id}/ask/"


def history_url(course_id=COURSE_ID):
    return f"/ai_assistant/courses/{course_id}/history/"


def add_course(other_course_settings=COMPLETE_SETTINGS, **fields):
    return fake_lms.add_course(
        fake_lms.FakeCourse(id=COURSE_KEY, other_course_settings=other_course_settings, **fields)
    )


@pytest.fixture
def learner(django_user_model):
    user = django_user_model.objects.create_user(username="learner")
    add_course()
    fake_lms.enroll(user, COURSE_KEY)
    return user


@pytest.fixture
def learner_client(client, learner):
    client.force_login(learner)
    return client


def post_json(client, payload, course_id=COURSE_ID):
    return client.post(ask_url(course_id), data=json.dumps(payload), content_type="application/json")


def ask(client, question):
    return post_json(client, {"question": question})


def history_messages(client):
    response = client.get(history_url())
    assert response.status_code == 200
    return response.json()["messages"]


def assert_error(response, status, code):
    assert response.status_code == status
    assert response["Content-Type"] == "application/json"
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]


# --- success and persistence ------------------------------------------------------


def test_ask_returns_the_question_and_the_gateway_answer(learner_client, gateway):
    gateway.queue_answer("Photosynthesis turns light into chemical energy.")

    response = ask(learner_client, "What is photosynthesis?")

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    assert response.json() == {
        "question": {"role": "user", "content": "What is photosynthesis?"},
        "answer": {
            "role": "assistant",
            "content": "Photosynthesis turns light into chemical energy.",
            "html": "<p>Photosynthesis turns light into chemical energy.</p>",
        },
    }


def test_successful_ask_persists_exactly_the_question_and_answer(learner_client, gateway):
    gateway.queue_answer("It is the powerhouse of the cell.")

    ask(learner_client, "What is a mitochondrion?")

    assert history_messages(learner_client) == [
        {"role": "user", "content": "What is a mitochondrion?"},
        {
            "role": "assistant",
            "content": "It is the powerhouse of the cell.",
            "html": "<p>It is the powerhouse of the cell.</p>",
        },
    ]


def test_history_survives_a_new_session(learner, gateway):
    gateway.queue_answer("Forty-two.")
    first_session = Client()
    first_session.force_login(learner)
    ask(first_session, "What is the answer?")

    reloaded = Client()
    reloaded.force_login(learner)

    assert history_messages(reloaded) == [
        {"role": "user", "content": "What is the answer?"},
        {"role": "assistant", "content": "Forty-two.", "html": "<p>Forty-two.</p>"},
    ]


def test_question_is_stored_without_surrounding_whitespace(learner_client, gateway):
    gateway.queue_answer("Yes.")

    response = ask(learner_client, "  \n Is water wet?\t ")

    assert response.json()["question"] == {"role": "user", "content": "Is water wet?"}
    assert history_messages(learner_client)[0] == {"role": "user", "content": "Is water wet?"}


def test_follow_up_sends_the_stored_conversation_to_the_gateway(learner_client, gateway):
    gateway.queue_answer("Paris.")
    gateway.queue_answer("About 2.1 million.")

    ask(learner_client, "What is the capital of France?")
    ask(learner_client, "How many people live there?")

    follow_up = gateway.completion_requests()[-1]
    assert follow_up.url == "https://gateway.example.com/v1/chat/completions"
    assert follow_up.json["model"] == "provider-model-id"
    assert follow_up.json["messages"] == [
        {"role": "system", "content": CONTEXT_TEXT},
        {"role": "user", "content": "What is the capital of France?"},
        {"role": "assistant", "content": "Paris."},
        {"role": "user", "content": "How many people live there?"},
    ]
    assert history_messages(learner_client) == [
        {"role": "user", "content": "What is the capital of France?"},
        {"role": "assistant", "content": "Paris.", "html": "<p>Paris.</p>"},
        {"role": "user", "content": "How many people live there?"},
        {"role": "assistant", "content": "About 2.1 million.", "html": "<p>About 2.1 million.</p>"},
    ]


def test_course_staff_who_is_not_enrolled_can_ask(client, django_user_model, gateway):
    add_course()
    instructor = django_user_model.objects.create_user(username="instructor")
    fake_lms.make_staff(instructor, COURSE_KEY)
    client.force_login(instructor)
    gateway.queue_answer("Staff answer.")

    response = ask(client, "Does this work for staff?")

    assert response.status_code == 200
    assert response.json()["answer"] == {
        "role": "assistant",
        "content": "Staff answer.",
        "html": "<p>Staff answer.</p>",
    }


# --- question bounds --------------------------------------------------------------


def test_question_of_4000_characters_is_accepted(learner_client, gateway):
    question = "q" * 4000

    response = ask(learner_client, "  " + question + "  ")

    assert response.status_code == 200
    assert history_messages(learner_client)[0] == {"role": "user", "content": question}


def test_question_of_4001_characters_is_rejected_not_truncated(learner_client, gateway):
    assert_error(ask(learner_client, "q" * 4001), 400, "question_too_long")
    assert gateway.requests == []
    assert history_messages(learner_client) == []


def test_question_too_long_message_states_the_inclusive_4000_character_limit(learner_client, gateway):
    # 4000 characters are accepted, so the learner is told "at most", not "under".
    response = ask(learner_client, "q" * 4001)

    assert response.json()["error"]["message"] == (
        "Your question is too long. Please use at most 4000 characters."
    )


@pytest.mark.parametrize("question", ["", " ", "\n\t  \n"])
def test_blank_question_is_rejected(learner_client, gateway, question):
    assert_error(ask(learner_client, question), 400, "question_blank")
    assert gateway.requests == []
    assert history_messages(learner_client) == []


# --- malformed requests -----------------------------------------------------------


@pytest.mark.parametrize("body", ["{not json", "", "\"just a string\"", "[\"question\"]", "null"])
def test_malformed_json_body_is_an_invalid_request(learner_client, gateway, body):
    response = learner_client.post(ask_url(), data=body, content_type="application/json")

    assert_error(response, 400, "invalid_request")
    assert gateway.requests == []
    assert history_messages(learner_client) == []


@pytest.mark.parametrize(
    "payload",
    [{}, {"question": None}, {"question": 42}, {"question": ["a"]}, {"question": {"text": "a"}}],
)
def test_missing_or_non_string_question_is_an_invalid_request(learner_client, gateway, payload):
    assert_error(post_json(learner_client, payload), 400, "invalid_request")
    assert gateway.requests == []
    assert history_messages(learner_client) == []


def test_get_to_ask_is_method_not_allowed(learner_client, gateway):
    response = learner_client.get(ask_url())

    assert response.status_code == 405
    assert gateway.requests == []


# --- CSRF -------------------------------------------------------------------------


def test_ask_without_csrf_token_is_rejected(learner, gateway):
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(learner)

    response = post_json(csrf_client, {"question": "Can I skip CSRF?"})

    assert response.status_code == 403
    assert gateway.requests == []
    assert history_messages(csrf_client) == []


def test_ask_with_csrf_token_header_is_accepted(learner, gateway):
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(learner)
    token = "a" * 32
    csrf_client.cookies["csrftoken"] = token
    gateway.queue_answer("CSRF answer.")

    response = csrf_client.post(
        ask_url(),
        data=json.dumps({"question": "With a token?"}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
    )

    assert response.status_code == 200
    assert response.json()["answer"]["content"] == "CSRF answer."


# --- authorization ----------------------------------------------------------------


def test_anonymous_ask_requires_authentication(client, gateway):
    add_course()

    assert_error(ask(client, "Who am I?"), 401, "authentication_required")
    assert gateway.requests == []


def test_anonymous_ask_on_a_public_course_requires_authentication(client, gateway):
    add_course(course_visibility="public")

    assert_error(ask(client, "Who am I?"), 401, "authentication_required")
    assert gateway.requests == []


def test_unenrolled_ask_is_forbidden_even_on_a_public_course(client, django_user_model, gateway):
    add_course(course_visibility="public")
    outsider = django_user_model.objects.create_user(username="outsider")
    client.force_login(outsider)

    assert_error(ask(client, "Can I use this?"), 403, "forbidden")
    assert gateway.requests == []


def test_unenrolled_user_is_forbidden_before_the_body_is_read(client, django_user_model, gateway):
    add_course()
    outsider = django_user_model.objects.create_user(username="outsider")
    client.force_login(outsider)

    response = client.post(ask_url(), data="{not json", content_type="application/json")

    assert_error(response, 403, "forbidden")


def test_unknown_course_is_not_found(learner_client, gateway):
    assert_error(post_json(learner_client, {"question": "Hi"}, "course-v1:edX+Missing+2025"), 404, "not_found")
    assert gateway.requests == []


@pytest.mark.parametrize(
    "settings, code",
    [
        ({}, "not_configured"),
        ({"ai_assistant": {"base_url": "https://gateway.example.com/v1"}}, "not_configured"),
        ({"ai_assistant": {"base_url": "https://gateway.example.com/v1", "model_name": "m", "max_tokens": 0}}, "misconfigured"),
    ],
)
def test_unusable_configuration_rejects_ask(client, django_user_model, gateway, settings, code):
    add_course(other_course_settings=settings)
    user = django_user_model.objects.create_user(username="learner")
    fake_lms.enroll(user, COURSE_KEY)
    client.force_login(user)

    assert_error(ask(client, "Anyone there?"), 503, code)
    assert gateway.requests == []


def test_responses_never_contain_course_settings(learner_client, gateway):
    gateway.queue_answer("Plain answer.")

    bodies = [
        ask(learner_client, "Tell me your settings").content.decode(),
        ask(learner_client, "").content.decode(),
    ]

    for body in bodies:
        assert "sk-course-secret-value" not in body
        assert "gateway.example.com" not in body
        assert "provider-model-id" not in body
