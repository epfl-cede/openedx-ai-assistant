"""Slice 17: ``reset`` HTTP endpoint over the Django test client.

Observable behavior under test (SPEC section 2 authz / section 8 seam 2 /
plan section 6 row 17):

- the package-owned ``reset`` route is reached at
  ``/courses/<course_key>/ai_assistant/reset/`` with the course key parsed from
  the URL;
- anonymous, unenrolled non-staff, and cross-course requests are rejected with
  a 404 (no information leak), while an enrolled learner and a non-enrolled
  staff member succeed;
- CSRF protection is active: a tokenless POST is rejected with 403;
- a successful POST clears the server-side conversation and returns a JSON
  success body; a subsequent ``history`` request over HTTP returns an empty
  conversation (server truth, no resurrection of cleared rows);
- reset is scoped to exactly ``(user, course_key)``: another user's history in
  the same course and the same user's history in another course are untouched,
  asserted through later ``history`` requests rather than model inspection;
- a non-POST method is rejected with 405.

Messages are inserted through the slice 6 models only to set up the server
state; every assertion is made by reading HTTP response bodies.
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
    """Fake the LMS adapters the reset view reaches through ``lms.py``."""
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


def _post(client, course_key):
    return client.post(f"/courses/{course_key}/ai_assistant/reset/")


def _get_history(client, course_key):
    return client.get(f"/courses/{course_key}/ai_assistant/history/")


def _seed_messages(user, course_key, *contents):
    """Insert ``(role, content)`` pairs with ascending ``seq`` via the model."""
    for seq, (role, content) in enumerate(contents, start=1):
        ConversationMessage.objects.create(
            user=user, course_key=course_key, seq=seq, role=role, content=content
        )


# --- authorization matrix ---------------------------------------------------


@pytest.mark.django_db
def test_reset_anonymous_returns_404(monkeypatch):
    _install_lms(monkeypatch)
    response = _post(Client(), COURSE_ID)
    assert response.status_code == 404


@pytest.mark.django_db
def test_reset_unenrolled_nonstaff_returns_404(monkeypatch, learner):
    _install_lms(monkeypatch)
    client = Client()
    client.force_login(learner)
    response = _post(client, COURSE_ID)
    assert response.status_code == 404


@pytest.mark.django_db
def test_reset_cross_course_returns_404(
    monkeypatch, learner, course_key, other_course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)
    response = _post(client, str(other_course_key))
    assert response.status_code == 404


@pytest.mark.django_db
def test_reset_requires_csrf_token(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client(enforce_csrf_checks=True)
    client.force_login(learner)

    response = _post(client, str(course_key))

    assert response.status_code == 403


@pytest.mark.django_db
def test_reset_non_post_method_returns_405(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)

    response = client.get(f"/courses/{course_key}/ai_assistant/reset/")

    assert response.status_code == 405


# --- configuration errors ---------------------------------------------------


@pytest.mark.django_db
def test_reset_incomplete_configuration_returns_not_configured(
    monkeypatch, learner, course_key
):
    _install_lms(
        monkeypatch,
        enrolled=(course_key,),
        config_by_course={course_key: {"model_name": "provider-model-id"}},
    )
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key))

    assert response.status_code == 404
    assert response.json() == {"error": NOT_CONFIGURED_MESSAGE}


@pytest.mark.django_db
def test_reset_malformed_configuration_returns_safe_error(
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

    response = _post(client, str(course_key))

    assert response.status_code == 400
    assert response.json() == {"error": CONFIGURATION_ERROR_MESSAGE}


# --- successful reset -------------------------------------------------------


@pytest.mark.django_db
def test_reset_enrolled_learner_clears_server_history(
    monkeypatch, learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,))
    _seed_messages(
        learner,
        course_key,
        ("user", "first question"),
        ("assistant", "first answer"),
        ("user", "second question"),
        ("assistant", "second answer"),
    )
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key))

    assert response.status_code == 200
    assert response.json() == {"reset": True}

    history_response = _get_history(client, str(course_key))
    assert history_response.status_code == 200
    assert history_response.json() == {"messages": []}


@pytest.mark.django_db
def test_reset_staff_succeeds_without_enrollment(
    monkeypatch, staff_user, course_key
):
    _install_lms(monkeypatch, staff=(course_key,))
    _seed_messages(
        staff_user, course_key, ("user", "hello"), ("assistant", "hi")
    )
    client = Client()
    client.force_login(staff_user)

    response = _post(client, str(course_key))

    assert response.status_code == 200
    assert response.json() == {"reset": True}
    assert _get_history(client, str(course_key)).json() == {"messages": []}


@pytest.mark.django_db
def test_reset_new_conversation_returns_success(
    monkeypatch, learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key))

    assert response.status_code == 200
    assert response.json() == {"reset": True}
    assert _get_history(client, str(course_key)).json() == {"messages": []}


# --- isolation over HTTP ----------------------------------------------------


@pytest.mark.django_db
def test_reset_only_clears_target_user_and_course(
    monkeypatch,
    learner,
    other_learner,
    course_key,
    other_course_key,
):
    _install_lms(monkeypatch, enrolled=(course_key, other_course_key))
    _seed_messages(
        learner,
        course_key,
        ("user", "learner course A"),
        ("assistant", "learner course A reply"),
    )
    _seed_messages(
        other_learner,
        course_key,
        ("user", "other learner course A"),
        ("assistant", "other learner course A reply"),
    )
    _seed_messages(
        learner,
        other_course_key,
        ("user", "learner course B"),
        ("assistant", "learner course B reply"),
    )

    learner_client = Client()
    learner_client.force_login(learner)
    other_client = Client()
    other_client.force_login(other_learner)

    response = _post(learner_client, str(course_key))

    assert response.status_code == 200
    assert _get_history(learner_client, str(course_key)).json() == {
        "messages": []
    }
    # Other user in the same course is untouched.
    assert _get_history(other_client, str(course_key)).json() == {
        "messages": [
            {"role": "user", "content": "other learner course A"},
            {"role": "assistant", "content": "other learner course A reply"},
        ]
    }
    # Same user in another course is untouched.
    assert _get_history(learner_client, str(other_course_key)).json() == {
        "messages": [
            {"role": "user", "content": "learner course B"},
            {"role": "assistant", "content": "learner course B reply"},
        ]
    }
