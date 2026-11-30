"""Reset, learner/course isolation and concurrent requests (SPEC sections 2, 6 and 9), over HTTP.

Conversations are built and observed only through the history / ask / reset
endpoints. Concurrency is made deterministic by running a second request from
inside the fake AI gateway while an ask's gateway call is in flight
(``tests/fake_gateway.py`` in-flight callables); those tests are transactional
so each request commits as it would in the LMS (``ATOMIC_REQUESTS=True``).
"""

import json

import pytest
from django.db import connection
from django.test import Client
from opaque_keys.edx.keys import CourseKey

from tests import fake_lms

COURSE_ID = "course-v1:edX+Reset+2025"
COURSE_KEY = CourseKey.from_string(COURSE_ID)
OTHER_COURSE_ID = "course-v1:edX+Other+2025"
OTHER_COURSE_KEY = CourseKey.from_string(OTHER_COURSE_ID)

CONTEXT_TEXT = "You tutor the Reset course."
OTHER_CONTEXT_TEXT = "You tutor the Other course."


def course_settings(base_url, model_name, context_text):
    return {
        "ai_assistant": {
            "base_url": base_url,
            "model_name": model_name,
            "context_text": context_text,
            "include_course_overview": False,
        }
    }


COURSE_SETTINGS = course_settings("https://gateway-reset.example.com/v1", "reset-model", CONTEXT_TEXT)
OTHER_COURSE_SETTINGS = course_settings(
    "https://gateway-other.example.com/v2", "other-model", OTHER_CONTEXT_TEXT
)

pytestmark = pytest.mark.django_db


def url(endpoint, course_id=COURSE_ID):
    return f"/ai_assistant/courses/{course_id}/{endpoint}/"


def add_course(course_key=COURSE_KEY, other_course_settings=COURSE_SETTINGS, **fields):
    return fake_lms.add_course(
        fake_lms.FakeCourse(id=course_key, other_course_settings=other_course_settings, **fields)
    )


def logged_in(user, **client_kwargs):
    client = Client(**client_kwargs)
    client.force_login(user)
    return client


def ask(client, question, course_id=COURSE_ID):
    return client.post(
        url("ask", course_id), data=json.dumps({"question": question}), content_type="application/json"
    )


def reset(client, course_id=COURSE_ID, **kwargs):
    return client.post(url("reset", course_id), **kwargs)


def history_messages(client, course_id=COURSE_ID):
    """``role``/``content`` of each stored message (rendered ``html``: tests/test_markdown_rendering.py)."""
    response = client.get(url("history", course_id))
    assert response.status_code == 200
    return [{"role": m["role"], "content": m["content"]} for m in response.json()["messages"]]


def exchange(question, answer):
    return [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]


def assert_error(response, status, code):
    assert response.status_code == status
    assert response["Content-Type"] == "application/json"
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]


@pytest.fixture
def make_user(django_user_model):
    def make(username, **fields):
        return django_user_model.objects.create_user(username=username, **fields)

    return make


@pytest.fixture
def learner(make_user):
    add_course()
    user = make_user("learner_a")
    fake_lms.enroll(user, COURSE_KEY)
    return user


@pytest.fixture
def learner_client(learner):
    return logged_in(learner)


@pytest.fixture
def learner_b(make_user):
    user = make_user("learner_b")
    fake_lms.enroll(user, COURSE_KEY)
    return user


def converse(client, gateway, *pairs, course_id=COURSE_ID):
    for question, answer in pairs:
        gateway.queue_answer(answer)
        assert ask(client, question, course_id).status_code == 200


# --- reset ------------------------------------------------------------------------


def test_reset_returns_an_empty_conversation_and_clears_history(learner_client, gateway):
    converse(learner_client, gateway, ("What is DNA?", "A molecule."), ("And RNA?", "Another one."))

    response = reset(learner_client)

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    assert response.json() == {"messages": []}
    assert history_messages(learner_client) == []


def test_reset_clears_history_for_a_new_session(learner, learner_client, gateway):
    converse(learner_client, gateway, ("What is DNA?", "A molecule."))
    reset(learner_client)

    assert history_messages(logged_in(learner)) == []


def test_question_after_reset_starts_a_new_conversation(learner_client, gateway):
    converse(learner_client, gateway, ("What is DNA?", "A molecule."))
    reset(learner_client)
    gateway.queue_answer("A fresh answer.")

    ask(learner_client, "Fresh start?")

    assert gateway.completion_requests()[-1].json["messages"] == [
        {"role": "system", "content": CONTEXT_TEXT},
        {"role": "user", "content": "Fresh start?"},
    ]
    assert history_messages(learner_client) == exchange("Fresh start?", "A fresh answer.")


def test_reset_without_a_stored_conversation_is_an_empty_conversation(learner_client, gateway):
    response = reset(learner_client)

    assert response.status_code == 200
    assert response.json() == {"messages": []}
    assert history_messages(learner_client) == []
    assert gateway.requests == []


def test_reset_twice_keeps_the_conversation_empty(learner_client, gateway):
    converse(learner_client, gateway, ("What is DNA?", "A molecule."))

    assert reset(learner_client).json() == {"messages": []}
    assert reset(learner_client).json() == {"messages": []}
    assert history_messages(learner_client) == []


def test_course_staff_who_is_not_enrolled_can_reset(make_user, gateway):
    add_course()
    instructor = make_user("instructor")
    fake_lms.make_staff(instructor, COURSE_KEY)
    client = logged_in(instructor)
    converse(client, gateway, ("Staff question?", "Staff answer."))

    assert reset(client).status_code == 200
    assert history_messages(client) == []


def test_get_to_reset_is_method_not_allowed_and_keeps_history(learner_client, gateway):
    converse(learner_client, gateway, ("What is DNA?", "A molecule."))

    response = learner_client.get(url("reset"))

    assert response.status_code == 405
    assert history_messages(learner_client) == exchange("What is DNA?", "A molecule.")


def test_reset_without_csrf_token_is_rejected_and_keeps_history(learner, gateway):
    csrf_client = logged_in(learner, enforce_csrf_checks=True)
    converse(logged_in(learner), gateway, ("What is DNA?", "A molecule."))

    response = reset(csrf_client)

    assert response.status_code == 403
    assert history_messages(csrf_client) == exchange("What is DNA?", "A molecule.")


def test_reset_with_csrf_token_header_is_accepted(learner, gateway):
    csrf_client = logged_in(learner, enforce_csrf_checks=True)
    converse(logged_in(learner), gateway, ("What is DNA?", "A molecule."))
    token = "b" * 32
    csrf_client.cookies["csrftoken"] = token

    response = reset(csrf_client, HTTP_X_CSRFTOKEN=token)

    assert response.status_code == 200
    assert history_messages(csrf_client) == []


# --- reset authorization ----------------------------------------------------------


@pytest.mark.parametrize("course_visibility", ["private", "public"])
def test_anonymous_reset_requires_authentication(learner, gateway, course_visibility):
    add_course(course_visibility=course_visibility)
    converse(logged_in(learner), gateway, ("What is DNA?", "A molecule."))

    assert_error(reset(Client()), 401, "authentication_required")
    assert history_messages(logged_in(learner)) == exchange("What is DNA?", "A molecule.")


@pytest.mark.parametrize("course_visibility", ["private", "public"])
def test_unenrolled_reset_is_forbidden_and_changes_nothing(learner, make_user, gateway, course_visibility):
    add_course(course_visibility=course_visibility)
    converse(logged_in(learner), gateway, ("What is DNA?", "A molecule."))
    outsider = make_user("outsider")

    assert_error(reset(logged_in(outsider)), 403, "forbidden")
    assert history_messages(logged_in(learner)) == exchange("What is DNA?", "A molecule.")


def test_reset_of_an_unknown_course_is_not_found(learner_client, gateway):
    assert_error(reset(learner_client, "course-v1:edX+Missing+2025"), 404, "not_found")


@pytest.mark.parametrize(
    "settings, code",
    [
        ({}, "not_configured"),
        ({"ai_assistant": {"base_url": "https://gateway.example.com/v1", "model_name": "m", "max_tokens": 0}}, "misconfigured"),
    ],
)
def test_reset_with_unusable_configuration_is_rejected(make_user, gateway, settings, code):
    add_course(other_course_settings=settings)
    user = make_user("learner")
    fake_lms.enroll(user, COURSE_KEY)

    assert_error(reset(logged_in(user)), 503, code)


# --- learner isolation ------------------------------------------------------------


def test_learner_b_does_not_see_learner_a_history(learner_client, learner_b, gateway):
    converse(learner_client, gateway, ("Secret question of A?", "Answer for A."))

    assert history_messages(logged_in(learner_b)) == []


def test_learner_b_question_does_not_carry_learner_a_history(learner_client, learner_b, gateway):
    converse(learner_client, gateway, ("Secret question of A?", "Answer for A."))
    client_b = logged_in(learner_b)
    gateway.queue_answer("Answer for B.")

    ask(client_b, "Question of B?")

    assert gateway.completion_requests()[-1].json["messages"] == [
        {"role": "system", "content": CONTEXT_TEXT},
        {"role": "user", "content": "Question of B?"},
    ]
    assert history_messages(client_b) == exchange("Question of B?", "Answer for B.")
    assert history_messages(learner_client) == exchange("Secret question of A?", "Answer for A.")


def test_learner_b_reset_does_not_change_learner_a_conversation(learner_client, learner, learner_b, gateway):
    converse(learner_client, gateway, ("Question of A?", "Answer for A."))
    client_b = logged_in(learner_b)
    converse(client_b, gateway, ("Question of B?", "Answer for B."))

    # Request parameters naming learner A are not a way to reach A's conversation.
    response = client_b.post(
        url("reset") + f"?user={learner.username}&user_id={learner.id}",
        data={"user": learner.username, "user_id": learner.id},
    )

    assert response.status_code == 200
    assert history_messages(client_b) == []
    assert history_messages(learner_client) == exchange("Question of A?", "Answer for A.")


def test_history_request_parameters_cannot_select_another_learner(learner_client, learner, learner_b, gateway):
    converse(learner_client, gateway, ("Question of A?", "Answer for A."))

    response = logged_in(learner_b).get(url("history") + f"?user={learner.username}&user_id={learner.id}")

    assert response.json() == {"messages": []}


# --- course isolation -------------------------------------------------------------


@pytest.fixture
def learner_in_two_courses(learner):
    add_course(OTHER_COURSE_KEY, OTHER_COURSE_SETTINGS)
    fake_lms.enroll(learner, OTHER_COURSE_KEY)
    return learner


def test_course_b_history_never_contains_course_a_messages(learner_in_two_courses, gateway):
    client = logged_in(learner_in_two_courses)
    converse(client, gateway, ("Question in course A?", "Answer in course A."))

    assert history_messages(client, OTHER_COURSE_ID) == []


def test_course_b_question_uses_course_b_settings_and_history_only(learner_in_two_courses, gateway):
    client = logged_in(learner_in_two_courses)
    converse(client, gateway, ("Question in course A?", "Answer in course A."))
    gateway.queue_answer("Answer in course B.")

    response = ask(client, "Question in course B?", OTHER_COURSE_ID)

    assert response.status_code == 200
    completion = gateway.completion_requests()[-1]
    assert completion.url == "https://gateway-other.example.com/v2/chat/completions"
    assert completion.json["model"] == "other-model"
    assert completion.json["messages"] == [
        {"role": "system", "content": OTHER_CONTEXT_TEXT},
        {"role": "user", "content": "Question in course B?"},
    ]
    assert history_messages(client, OTHER_COURSE_ID) == exchange("Question in course B?", "Answer in course B.")
    assert history_messages(client) == exchange("Question in course A?", "Answer in course A.")


def test_reset_in_course_b_keeps_course_a_conversation(learner_in_two_courses, gateway):
    client = logged_in(learner_in_two_courses)
    converse(client, gateway, ("Question in course A?", "Answer in course A."))
    converse(client, gateway, ("Question in course B?", "Answer in course B."), course_id=OTHER_COURSE_ID)

    assert reset(client, OTHER_COURSE_ID).status_code == 200

    assert history_messages(client, OTHER_COURSE_ID) == []
    assert history_messages(client) == exchange("Question in course A?", "Answer in course A.")


# --- concurrency (transactional: every request commits, as in the LMS) ------------


@pytest.mark.django_db(transaction=True)
def test_reset_during_an_in_flight_ask_is_a_conflict_and_history_stays_empty(learner, gateway):
    client = logged_in(learner)
    converse(client, gateway, ("Before the reset?", "Answer before the reset."))
    reset_responses = []

    def reset_while_answering(request):
        reset_responses.append(reset(logged_in(learner)))
        return "Answer that arrives after the reset."

    gateway.queue_completion_reply(reset_while_answering)

    response = ask(client, "Question in flight?")

    assert [r.status_code for r in reset_responses] == [200]
    assert_error(response, 409, "conversation_reset")
    assert history_messages(client) == []


@pytest.mark.django_db(transaction=True)
def test_question_after_a_conflicting_reset_starts_a_new_conversation(learner, gateway):
    client = logged_in(learner)

    def reset_while_answering(request):
        reset(logged_in(learner))
        return "Late answer."

    gateway.queue_completion_reply(reset_while_answering)
    assert ask(client, "Question in flight?").status_code == 409
    gateway.queue_answer("New answer.")

    assert ask(client, "New question?").status_code == 200

    assert gateway.completion_requests()[-1].json["messages"] == [
        {"role": "system", "content": CONTEXT_TEXT},
        {"role": "user", "content": "New question?"},
    ]
    assert history_messages(client) == exchange("New question?", "New answer.")


@pytest.mark.django_db(transaction=True)
def test_two_interleaved_asks_are_both_persisted(learner, gateway):
    first_tab = logged_in(learner)
    second_tab = logged_in(learner)
    second_responses = []

    def second_ask_while_answering(request):
        gateway.queue_answer("Second answer.")
        second_responses.append(ask(second_tab, "Second question?"))
        return "First answer."

    gateway.queue_completion_reply(second_ask_while_answering)

    first_response = ask(first_tab, "First question?")

    assert first_response.status_code == 200
    assert [r.status_code for r in second_responses] == [200]
    assert first_response.json()["answer"]["content"] == "First answer."
    # The second ask finished first; each question stays next to its own answer.
    assert history_messages(first_tab) == (
        exchange("Second question?", "Second answer.") + exchange("First question?", "First answer.")
    )


@pytest.mark.django_db(transaction=True)
def test_gateway_is_called_outside_any_database_transaction(learner, gateway):
    client = logged_in(learner)
    converse(client, gateway, ("Earlier question?", "Earlier answer."))
    in_atomic_block_during_call = []

    def observe_transaction_state(request):
        in_atomic_block_during_call.append(connection.in_atomic_block)
        return "Answer outside a transaction."

    gateway.queue_completion_reply(observe_transaction_state)

    response = ask(client, "Is a lock held?")

    assert response.status_code == 200
    assert in_atomic_block_during_call == [False]
    assert history_messages(client)[-2:] == exchange("Is a lock held?", "Answer outside a transaction.")
