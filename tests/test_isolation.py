"""Slice 18: cross-course / cross-user isolation at the HTTP endpoint level.

Observable behavior under test (SPEC section 2 isolation / section 9 matrix /
plan section 6 row 18):

- asking in course A persists history visible ONLY in course A's ``history``
  response; course B's history stays empty (verified through later HTTP
  requests, not by inspecting models);
- the provider configuration is resolved per URL: course A and course B with
  DIFFERENT valid configurations each use their own ``base_url``/``model_name``,
  and course A's values are never used for a request to course B;
- an unconfigured course B returns the learner-safe "not configured" error even
  though course A is configured, and course A remains usable afterwards;
- two users in the same course cannot read or change each other's conversation;
- cross-course + cross-user combinations stay isolated in every direction.

Everything is observed through later ``ask``/``history`` requests over the
Django test client. The OpenAI SDK is faked at the ``providers.OpenAI``
boundary via ``tests.fake_openai`` so the ``base_url`` and ``model`` actually
used for each request are observable without inspecting the persistence model;
the real ``AssistantProvider`` remains in the call path.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from django.test import Client
from opaque_keys.edx.keys import CourseKey

import openedx_ai_assistant.lms as lms
from openedx_ai_assistant.views import NOT_CONFIGURED_MESSAGE
from tests.fake_openai import install_fake_openai

COURSE_ID = "course-v1:Test+Course+2024"
OTHER_COURSE_ID = "course-v1:Other+Course+2024"

CONFIG_A = {
    "base_url": "https://gateway-a.example.com/v1",
    "model_name": "model-a",
}
CONFIG_B = {
    "base_url": "https://gateway-b.example.com/v1",
    "model_name": "model-b",
}


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def other_learner(db, django_user_model):
    return django_user_model.objects.create_user(username="other-learner")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


@pytest.fixture
def other_course_key():
    return CourseKey.from_string(OTHER_COURSE_ID)


def _course(course_key, config):
    return SimpleNamespace(
        id=course_key,
        other_course_settings=(
            {"ai_assistant": config} if config is not None else {}
        ),
    )


def _install_lms(monkeypatch, *, enrolled=(), staff=(), config_by_course=None):
    """Fake the LMS adapters with per-course config; no implicit fallback.

    A course not present in ``config_by_course`` is deliberately unconfigured
    (``other_course_settings`` empty) so the tests can prove an unconfigured
    course never borrows another course's configuration.
    """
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
        return _course(course_key, config_by_course.get(course_key))

    monkeypatch.setattr(lms, "get_course", get_course)


def _post_ask(client, course_key, question):
    return client.post(
        f"/courses/{course_key}/ai_assistant/ask/",
        data=json.dumps({"question": question}),
        content_type="application/json",
    )


def _get_history(client, course_key):
    return client.get(f"/courses/{course_key}/ai_assistant/history/")


def _post_reset(client, course_key):
    return client.post(f"/courses/{course_key}/ai_assistant/reset/")


# --- cross-course history isolation ------------------------------------------


@pytest.mark.django_db
def test_ask_persists_history_only_in_target_course(
    monkeypatch, learner, course_key, other_course_key
):
    _install_lms(
        monkeypatch,
        enrolled=(course_key, other_course_key),
        config_by_course={course_key: CONFIG_A, other_course_key: CONFIG_B},
    )
    install_fake_openai(monkeypatch, reply="assistant reply")
    client = Client()
    client.force_login(learner)

    ask_response = _post_ask(client, str(course_key), "hello course A")

    assert ask_response.status_code == 200
    assert ask_response.json() == {"answer": "assistant reply"}

    course_a_history = _get_history(client, str(course_key))
    course_b_history = _get_history(client, str(other_course_key))

    assert course_a_history.status_code == 200
    assert course_a_history.json() == {
        "messages": [
            {"role": "user", "content": "hello course A"},
            {"role": "assistant", "content": "assistant reply"},
        ]
    }
    assert course_b_history.status_code == 200
    assert course_b_history.json() == {"messages": []}
    assert "hello course A" not in course_b_history.content.decode()


# --- per-URL provider configuration ------------------------------------------


@pytest.mark.django_db
def test_ask_uses_each_course_own_provider_config(
    monkeypatch, learner, course_key, other_course_key
):
    _install_lms(
        monkeypatch,
        enrolled=(course_key, other_course_key),
        config_by_course={course_key: CONFIG_A, other_course_key: CONFIG_B},
    )
    calls = install_fake_openai(monkeypatch, reply="assistant reply")
    client = Client()
    client.force_login(learner)

    first = _post_ask(client, str(course_key), "question in A")
    second = _post_ask(client, str(other_course_key), "question in B")

    assert first.status_code == 200
    assert second.status_code == 200

    # The provider was constructed once per request with the URL's own config.
    assert calls["constructors"][0]["base_url"] == CONFIG_A["base_url"]
    assert calls["constructors"][1]["base_url"] == CONFIG_B["base_url"]
    assert calls["constructors"][1]["base_url"] != CONFIG_A["base_url"]
    assert calls["complete"][0]["model"] == CONFIG_A["model_name"]
    assert calls["complete"][1]["model"] == CONFIG_B["model_name"]


@pytest.mark.django_db
def test_ask_unconfigured_course_is_not_configured_even_when_other_course_is(
    monkeypatch, learner, course_key, other_course_key
):
    _install_lms(
        monkeypatch,
        enrolled=(course_key, other_course_key),
        config_by_course={course_key: CONFIG_A},
    )
    install_fake_openai(monkeypatch, reply="assistant reply")
    client = Client()
    client.force_login(learner)

    configured = _post_ask(client, str(course_key), "question in A")
    unconfigured = _post_ask(client, str(other_course_key), "question in B")

    assert configured.status_code == 200
    assert unconfigured.status_code == 404
    assert unconfigured.json() == {"error": NOT_CONFIGURED_MESSAGE}

    # Course A is still usable afterwards; course B never borrowed its config.
    assert _post_ask(client, str(course_key), "another question").status_code == 200


# --- cross-user isolation ----------------------------------------------------


@pytest.mark.django_db
def test_two_users_cannot_read_or_change_each_others_conversation(
    monkeypatch, learner, other_learner, course_key
):
    _install_lms(
        monkeypatch,
        enrolled=(course_key,),
        config_by_course={course_key: CONFIG_A},
    )
    install_fake_openai(monkeypatch, reply="assistant reply")
    learner_client = Client()
    learner_client.force_login(learner)
    other_client = Client()
    other_client.force_login(other_learner)

    ask_response = _post_ask(learner_client, str(course_key), "learner question")

    assert ask_response.status_code == 200

    learner_history = _get_history(learner_client, str(course_key))
    other_history = _get_history(other_client, str(course_key))

    assert learner_history.json() == {
        "messages": [
            {"role": "user", "content": "learner question"},
            {"role": "assistant", "content": "assistant reply"},
        ]
    }
    assert other_history.json() == {"messages": []}
    assert "learner question" not in other_history.content.decode()

    # The other user asking must not change the first user's conversation.
    other_ask = _post_ask(other_client, str(course_key), "other question")

    assert other_ask.status_code == 200
    assert _get_history(learner_client, str(course_key)).json() == {
        "messages": [
            {"role": "user", "content": "learner question"},
            {"role": "assistant", "content": "assistant reply"},
        ]
    }
    assert _get_history(other_client, str(course_key)).json() == {
        "messages": [
            {"role": "user", "content": "other question"},
            {"role": "assistant", "content": "assistant reply"},
        ]
    }


@pytest.mark.django_db
def test_cross_course_and_user_combination_stays_isolated(
    monkeypatch, learner, other_learner, course_key, other_course_key
):
    _install_lms(
        monkeypatch,
        enrolled=(course_key, other_course_key),
        config_by_course={course_key: CONFIG_A, other_course_key: CONFIG_B},
    )
    install_fake_openai(monkeypatch, reply="assistant reply")
    learner_client = Client()
    learner_client.force_login(learner)
    other_client = Client()
    other_client.force_login(other_learner)

    assert _post_ask(learner_client, str(course_key), "learner A").status_code == 200
    assert _post_ask(other_client, str(other_course_key), "other B").status_code == 200

    # Learner's own course A and course B histories are separate.
    assert _get_history(learner_client, str(course_key)).json() == {
        "messages": [
            {"role": "user", "content": "learner A"},
            {"role": "assistant", "content": "assistant reply"},
        ]
    }
    assert _get_history(learner_client, str(other_course_key)).json() == {
        "messages": []
    }

    # Other learner's course B and course A histories are separate.
    assert _get_history(other_client, str(other_course_key)).json() == {
        "messages": [
            {"role": "user", "content": "other B"},
            {"role": "assistant", "content": "assistant reply"},
        ]
    }
    assert _get_history(other_client, str(course_key)).json() == {"messages": []}
