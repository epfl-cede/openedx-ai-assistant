"""Slice 16: ``history`` HTTP endpoint over the Django test client.

Observable behavior under test (SPEC section 2 authz + isolation / section 8
seam 2 / plan section 6 row 16):

- the package-owned ``history`` route is reached at
  ``/courses/<course_key>/ai_assistant/history/`` with the course key parsed
  from the URL;
- anonymous, unenrolled non-staff, and cross-course requests are rejected with
  a 404 (no information leak), while an enrolled learner and a non-enrolled
  staff member succeed;
- an authorized learner receives ``{"messages": [{"role", "content"}, ...]}``
  in ascending ``seq`` order, sourced only from server-side history
  (``conversations.history``); an empty conversation returns ``{"messages":
  []}``;
- isolation: learner A's history is never returned to learner B and vice
  versa, and one course's history never leaks into another course. All
  assertions go through later HTTP requests, not model inspection;
- GET is read-only: no CSRF token is required, and a non-GET method is
  rejected with 405.

Messages are inserted through the slice 6 models only to set up the server
state; every assertion is made by reading the HTTP response body.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from django.test import Client
from opaque_keys.edx.keys import CourseKey

import openedx_ai_assistant.lms as lms
from openedx_ai_assistant.models import ConversationMessage
from openedx_ai_assistant.views import (
    CONFIGURATION_ERROR_MESSAGE,
    NOT_CONFIGURED_MESSAGE,
)

COURSE_ID = "course-v1:Test+Course+2024"
OTHER_COURSE_ID = "course-v1:Other+Course+2024"

COMPLETE_CONFIG = {
    "base_url": "https://gateway.example.com/v1",
    "model_name": "provider-model-id",
}


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def other_learner(db, django_user_model):
    return django_user_model.objects.create_user(username="other-learner")


@pytest.fixture
def staff_user(db, django_user_model):
    return django_user_model.objects.create_user(username="staff")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


@pytest.fixture
def other_course_key():
    return CourseKey.from_string(OTHER_COURSE_ID)


def _course(course_key, config):
    return SimpleNamespace(
        id=course_key,
        other_course_settings={"ai_assistant": config},
    )


def _install_lms(monkeypatch, *, enrolled=(), staff=(), config_by_course=None):
    """Fake the three LMS adapters the history view reaches through ``lms.py``."""
    config_by_course = config_by_course or {}

    monkeypatch.setattr(
        lms.CourseEnrollment,
        "is_enrolled",
        lambda user, course_key: course_key in enrolled,
    )
    monkeypatch.setattr(
        lms,
        "has_access",
        lambda user, action, course, course_key: course_key in staff,
    )

    def get_course(course_key, depth=0):
        config = config_by_course.get(course_key, COMPLETE_CONFIG)
        return _course(course_key, config)

    monkeypatch.setattr(lms, "get_course", get_course)


def _get(client, course_key):
    return client.get(f"/courses/{course_key}/ai_assistant/history/")


# --- authorization matrix ---------------------------------------------------


@pytest.mark.django_db
def test_history_anonymous_returns_404(monkeypatch):
    _install_lms(monkeypatch)
    response = _get(Client(), COURSE_ID)
    assert response.status_code == 404


@pytest.mark.django_db
def test_history_unenrolled_nonstaff_returns_404(monkeypatch, learner):
    _install_lms(monkeypatch)
    client = Client()
    client.force_login(learner)
    response = _get(client, COURSE_ID)
    assert response.status_code == 404


@pytest.mark.django_db
def test_history_cross_course_returns_404(
    monkeypatch, learner, course_key, other_course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)
    response = _get(client, str(other_course_key))
    assert response.status_code == 404


@pytest.mark.django_db
def test_history_enrolled_learner_returns_server_history(
    monkeypatch, learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,))
    ConversationMessage.objects.create(
        user=learner, course_key=course_key, seq=2, role="assistant", content="second"
    )
    ConversationMessage.objects.create(
        user=learner, course_key=course_key, seq=1, role="user", content="first"
    )
    client = Client()
    client.force_login(learner)

    response = _get(client, str(course_key))

    assert response.status_code == 200
    assert response.json() == {
        "messages": [
            {"role": "user", "content": "first"},
            {"role": "assistant", "content": "second"},
        ]
    }


@pytest.mark.django_db
def test_history_staff_succeeds_without_enrollment(
    monkeypatch, staff_user, course_key
):
    _install_lms(monkeypatch, staff=(course_key,))
    ConversationMessage.objects.create(
        user=staff_user, course_key=course_key, seq=1, role="user", content="hello"
    )
    client = Client()
    client.force_login(staff_user)

    response = _get(client, str(course_key))

    assert response.status_code == 200
    assert response.json() == {"messages": [{"role": "user", "content": "hello"}]}


@pytest.mark.django_db
def test_history_new_conversation_returns_empty_messages(
    monkeypatch, learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)

    response = _get(client, str(course_key))

    assert response.status_code == 200
    assert response.json() == {"messages": []}


# --- isolation over HTTP ----------------------------------------------------


@pytest.mark.django_db
def test_history_never_returns_other_user_messages(
    monkeypatch, learner, other_learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,))
    ConversationMessage.objects.create(
        user=learner, course_key=course_key, seq=1, role="user", content="learner msg"
    )
    ConversationMessage.objects.create(
        user=other_learner,
        course_key=course_key,
        seq=1,
        role="user",
        content="other learner secret",
    )

    learner_client = Client()
    learner_client.force_login(learner)
    other_client = Client()
    other_client.force_login(other_learner)

    learner_response = _get(learner_client, str(course_key))
    other_response = _get(other_client, str(course_key))

    assert learner_response.status_code == 200
    assert learner_response.json() == {
        "messages": [{"role": "user", "content": "learner msg"}]
    }
    assert "other learner secret" not in learner_response.content.decode()

    assert other_response.status_code == 200
    assert other_response.json() == {
        "messages": [{"role": "user", "content": "other learner secret"}]
    }
    assert "learner msg" not in other_response.content.decode()


@pytest.mark.django_db
def test_history_never_leaks_across_courses(
    monkeypatch, learner, course_key, other_course_key
):
    _install_lms(monkeypatch, enrolled=(course_key, other_course_key))
    ConversationMessage.objects.create(
        user=learner, course_key=course_key, seq=1, role="user", content="course A msg"
    )
    ConversationMessage.objects.create(
        user=learner,
        course_key=other_course_key,
        seq=1,
        role="user",
        content="course B msg",
    )
    client = Client()
    client.force_login(learner)

    course_a_response = _get(client, str(course_key))
    course_b_response = _get(client, str(other_course_key))

    assert course_a_response.status_code == 200
    assert course_a_response.json() == {
        "messages": [{"role": "user", "content": "course A msg"}]
    }
    assert "course B msg" not in course_a_response.content.decode()

    assert course_b_response.status_code == 200
    assert course_b_response.json() == {
        "messages": [{"role": "user", "content": "course B msg"}]
    }
    assert "course A msg" not in course_b_response.content.decode()


# --- read-only HTTP semantics ----------------------------------------------


@pytest.mark.django_db
def test_history_incomplete_configuration_returns_not_configured(
    monkeypatch, learner, course_key
):
    _install_lms(
        monkeypatch,
        enrolled=(course_key,),
        config_by_course={course_key: {"model_name": "provider-model-id"}},
    )
    client = Client()
    client.force_login(learner)

    response = _get(client, str(course_key))

    assert response.status_code == 404
    assert response.json() == {"error": NOT_CONFIGURED_MESSAGE}


@pytest.mark.django_db
def test_history_malformed_configuration_returns_safe_error(
    monkeypatch, learner, course_key
):
    _install_lms(
        monkeypatch,
        enrolled=(course_key,),
        config_by_course={
            course_key: {"base_url": 123, "model_name": "provider-model-id"}
        },
    )
    client = Client()
    client.force_login(learner)

    response = _get(client, str(course_key))

    assert response.status_code == 400
    assert response.json() == {"error": CONFIGURATION_ERROR_MESSAGE}


@pytest.mark.django_db
def test_history_get_requires_no_csrf_token(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client(enforce_csrf_checks=True)
    client.force_login(learner)

    response = _get(client, str(course_key))

    assert response.status_code == 200
    assert response.json() == {"messages": []}


@pytest.mark.django_db
def test_history_non_get_method_returns_405(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)

    response = client.post(f"/courses/{course_key}/ai_assistant/history/")

    assert response.status_code == 405
