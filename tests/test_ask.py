"""Slice 15: ``ask`` HTTP endpoint over the Django test client.

Observable behavior under test (SPEC section 2 authz / section 8 seam 2 /
plan section 6 row 15):

- the package-owned ``ask`` route is reached at
  ``/courses/<course_key>/ai_assistant/ask/`` with the course key parsed from
  the URL (never from the request body);
- anonymous, unenrolled non-staff, and cross-course requests are rejected with
  a 404 (no information leak), while an enrolled learner and a non-enrolled
  staff member succeed;
- malformed JSON, a missing/non-string question, and a blank or oversized
  question are rejected with a 400 and a safe fixed message;
- CSRF protection is active: a tokenless POST is rejected with 403;
- a provider success returns ``{"answer": ...}`` and a provider failure returns
  the stable learner-safe error with no raw exception/class/body leakage;
- an incomplete configuration returns the learner-safe "not configured" error
  and a malformed configuration returns a learner-safe error.

The provider SDK is faked at the ``openai.OpenAI`` boundary (SPEC section 8:
never fake this package's own application modules); the real
``AssistantProvider`` is still constructed from the resolved ``Configuration``.
The LMS adapters are faked through ``lms.py``. Everything is observed through
HTTP responses, not by inspecting the persistence model.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from django.test import Client
from edx_django_utils.plugins import PluginURLs
from opaque_keys.edx.keys import CourseKey

import openedx_ai_assistant.lms as lms
import openedx_ai_assistant.providers as providers
from openedx_ai_assistant.apps import AIAssistantConfig, COURSE_KEY_PATTERN
from openedx_ai_assistant.conversations import INVALID_QUESTION_MESSAGE
from openedx_ai_assistant.providers import PROVIDER_ERROR_MESSAGE
from openedx_ai_assistant.views import (
    CONFIGURATION_ERROR_MESSAGE,
    INVALID_JSON_MESSAGE,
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
    """Fake the three LMS adapters the ask view reaches through ``lms.py``."""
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


def _install_fake_openai(monkeypatch, *, reply="assistant reply", error=None):
    """Fake only the external OpenAI SDK; ``AssistantProvider`` stays real."""
    calls = {"moderate": [], "complete": []}

    class FakeCompletions:
        def create(self, **kwargs):
            calls["complete"].append(kwargs)
            if error is not None:
                raise error
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(message=SimpleNamespace(content=reply))
                ]
            )

    class FakeModerations:
        def create(self, input=None):
            calls["moderate"].append(input)
            return SimpleNamespace(
                results=[SimpleNamespace(flagged=False)]
            )

    class FakeChat:
        def __init__(self):
            self.completions = FakeCompletions()

    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.moderations = FakeModerations()
            self.chat = FakeChat()

    monkeypatch.setattr(providers, "OpenAI", FakeOpenAI)
    return calls


def _post(client, course_key, payload):
    url = f"/courses/{course_key}/ai_assistant/ask/"
    data = payload if isinstance(payload, str) else json.dumps(payload)
    return client.post(url, data=data, content_type="application/json")


# --- plugin URL registration -----------------------------------------------


def test_plugin_urls_registration():
    lms_config = AIAssistantConfig.plugin_app[PluginURLs.CONFIG]["lms.djangoapp"]
    assert lms_config[PluginURLs.NAMESPACE] == ""
    assert lms_config[PluginURLs.RELATIVE_PATH] == "urls"
    assert (
        lms_config[PluginURLs.REGEX]
        == f"^courses/{COURSE_KEY_PATTERN}/ai_assistant/"
    )


# --- authorization matrix ---------------------------------------------------


@pytest.mark.django_db
def test_ask_anonymous_returns_404(monkeypatch):
    _install_lms(monkeypatch)
    response = _post(Client(), COURSE_ID, {"question": "hello"})
    assert response.status_code == 404


@pytest.mark.django_db
def test_ask_unenrolled_nonstaff_returns_404(monkeypatch, learner):
    _install_lms(monkeypatch)
    client = Client()
    client.force_login(learner)
    response = _post(client, COURSE_ID, {"question": "hello"})
    assert response.status_code == 404


@pytest.mark.django_db
def test_ask_cross_course_returns_404(
    monkeypatch, learner, course_key, other_course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)
    response = _post(client, str(other_course_key), {"question": "hello"})
    assert response.status_code == 404


@pytest.mark.django_db
def test_ask_enrolled_learner_succeeds(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,))
    calls = _install_fake_openai(monkeypatch, reply="assistant reply")
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": "hello"})

    assert response.status_code == 200
    assert response.json() == {"answer": "assistant reply"}
    assert calls["moderate"] == ["hello"]


@pytest.mark.django_db
def test_ask_staff_succeeds_without_enrollment(
    monkeypatch, staff_user, course_key
):
    _install_lms(monkeypatch, staff=(course_key,))
    _install_fake_openai(monkeypatch, reply="staff reply")
    client = Client()
    client.force_login(staff_user)

    response = _post(client, str(course_key), {"question": "hello"})

    assert response.status_code == 200
    assert response.json() == {"answer": "staff reply"}


# --- HTTP validation --------------------------------------------------------


@pytest.mark.django_db
def test_ask_malformed_json_returns_400(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), "{not-json")

    assert response.status_code == 400
    assert response.json() == {"error": INVALID_JSON_MESSAGE}


@pytest.mark.django_db
def test_ask_missing_question_returns_400(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {})

    assert response.status_code == 400
    assert response.json() == {"error": INVALID_QUESTION_MESSAGE}


@pytest.mark.django_db
def test_ask_non_string_question_returns_400(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": 123})

    assert response.status_code == 400
    assert response.json() == {"error": INVALID_QUESTION_MESSAGE}


@pytest.mark.django_db
def test_ask_blank_question_returns_400(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": "   \n\t "})

    assert response.status_code == 400
    assert response.json() == {"error": INVALID_QUESTION_MESSAGE}


@pytest.mark.django_db
def test_ask_oversized_question_returns_400(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": "x" * 4001})

    assert response.status_code == 400
    assert response.json() == {"error": INVALID_QUESTION_MESSAGE}


# --- CSRF -------------------------------------------------------------------


@pytest.mark.django_db
def test_ask_requires_csrf_token(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,))
    client = Client(enforce_csrf_checks=True)
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": "hello"})

    assert response.status_code == 403


# --- provider failure -------------------------------------------------------


@pytest.mark.django_db
def test_ask_provider_failure_returns_stable_error(
    monkeypatch, learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,))
    _install_fake_openai(
        monkeypatch, error=RuntimeError("raw provider body <html>502</html>")
    )
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": "hello"})

    assert response.status_code == 502
    assert response.json() == {"error": PROVIDER_ERROR_MESSAGE}
    content = response.content.decode()
    assert "raw provider body" not in content
    assert "RuntimeError" not in content


@pytest.mark.parametrize(
    "reply",
    [None, "", "   ", 123, {"text": "not plain text"}],
    ids=["none", "empty", "whitespace", "integer", "mapping"],
)
@pytest.mark.django_db
def test_ask_empty_unknown_completion_content_returns_stable_error(
    monkeypatch, learner, course_key, reply
):
    _install_lms(monkeypatch, enrolled=(course_key,))
    _install_fake_openai(monkeypatch, reply=reply)
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": "hello"})

    assert response.status_code == 502
    assert response.json() == {"error": PROVIDER_ERROR_MESSAGE}
    assert "answer" not in response.content.decode()


# --- configuration errors ---------------------------------------------------


@pytest.mark.django_db
def test_ask_incomplete_configuration_returns_not_configured(
    monkeypatch, learner, course_key
):
    _install_lms(
        monkeypatch,
        enrolled=(course_key,),
        config_by_course={course_key: {"model_name": "provider-model-id"}},
    )
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": "hello"})

    assert response.status_code == 404
    assert response.json() == {"error": NOT_CONFIGURED_MESSAGE}


@pytest.mark.django_db
def test_ask_malformed_configuration_returns_safe_error(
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

    response = _post(client, str(course_key), {"question": "hello"})

    assert response.status_code == 400
    assert response.json() == {"error": CONFIGURATION_ERROR_MESSAGE}
