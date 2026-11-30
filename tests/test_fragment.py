"""Slice 19: generic course-tab page fragment.

Observable behavior under test (SPEC section 2 authz / section 8 seam 1 /
plan section 6 row 19):

- ``AIAssistantTab`` wires ``fragment_view_name`` to the package fragment
  view, which is exactly the dotted path ``TabFragmentViewMixin.fragment_view``
  resolves at runtime;
- ``AIAssistantFragmentView.render_to_fragment`` re-checks authorization: an
  anonymous or authenticated-but-unenrolled non-staff user receives ``Http404``
  (even for a public course key, and before any configuration is resolved);
- an incomplete configuration renders a learner-safe "not configured" fragment;
- a malformed configuration renders a learner-safe error fragment;
- a complete configuration renders the shipped page shell with no provider
  URL / API key / model name / settings JSON leakage.

The LMS adapters are faked through ``lms.py``; the page is rendered with the
real shipped template via ``django.template.loader.render_to_string``.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from django.contrib.auth.models import AnonymousUser
from django.http import Http404
from django.test import RequestFactory
from django.utils.module_loading import import_string
from opaque_keys.edx.keys import CourseKey
from web_fragments.fragment import Fragment

import openedx_ai_assistant.lms as lms
from openedx_ai_assistant.fragments import AIAssistantFragmentView
from openedx_ai_assistant.tabs import AIAssistantTab
from openedx_ai_assistant.views import (
    CONFIGURATION_ERROR_MESSAGE,
    NOT_CONFIGURED_MESSAGE,
)

COURSE_ID = "course-v1:Test+Course+2024"

COMPLETE_CONFIG = {
    "base_url": "https://gateway.example.com/v1",
    "model_name": "provider-model-id",
    "api_key": "sk-course-secret",
    "max_tokens": 500,
    "context_text": "You are a helpful teaching assistant.",
    "include_course_overview": True,
}
INCOMPLETE_CONFIG = {
    "base_url": "https://gateway.example.com/v1",
    # model_name missing -> incomplete
}
MALFORMED_CONFIG = {
    "base_url": "https://gateway.example.com/v1",
    "model_name": "provider-model-id",
    "max_tokens": "500",  # wrong type -> malformed
}


@pytest.fixture
def rf():
    return RequestFactory()


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


def _course(course_key, config):
    return SimpleNamespace(
        id=course_key,
        other_course_settings={"ai_assistant": config},
    )


def _install_lms(monkeypatch, *, enrolled=(), staff=(), config=COMPLETE_CONFIG):
    """Fake the LMS adapters the fragment view reaches through ``lms.py``."""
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
        return _course(course_key, config)

    monkeypatch.setattr(lms, "get_course", get_course)


def _request(rf, user):
    request = rf.get(f"/courses/{COURSE_ID}/tab/ai_assistant/")
    request.user = user
    return request


# --- tab wiring -------------------------------------------------------------


def test_tab_wires_fragment_view_name():
    assert (
        AIAssistantTab.fragment_view_name
        == "openedx_ai_assistant.fragments.AIAssistantFragmentView"
    )
    assert import_string(AIAssistantTab.fragment_view_name) is AIAssistantFragmentView


# --- authorization ----------------------------------------------------------


def test_anonymous_returns_404(rf, monkeypatch):
    _install_lms(monkeypatch)
    view = AIAssistantFragmentView()
    request = _request(rf, AnonymousUser())

    with pytest.raises(Http404):
        view.render_to_fragment(request, course_id=COURSE_ID)


@pytest.mark.django_db
def test_unenrolled_nonstaff_returns_404(rf, monkeypatch, learner):
    _install_lms(monkeypatch)
    view = AIAssistantFragmentView()
    request = _request(rf, learner)

    with pytest.raises(Http404):
        view.render_to_fragment(request, course_id=COURSE_ID)


@pytest.mark.django_db
def test_unenrolled_with_incomplete_config_still_404(
    rf, monkeypatch, learner
):
    # Authorization runs before configuration resolution: an unauthorized user
    # gets a 404, never a "not configured" page (SPEC section 2 / plan §5).
    _install_lms(monkeypatch, config=INCOMPLETE_CONFIG)
    view = AIAssistantFragmentView()
    request = _request(rf, learner)

    with pytest.raises(Http404):
        view.render_to_fragment(request, course_id=COURSE_ID)


# --- configuration states ---------------------------------------------------


@pytest.mark.django_db
def test_incomplete_config_renders_not_configured(
    rf, monkeypatch, learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,), config=INCOMPLETE_CONFIG)
    view = AIAssistantFragmentView()
    request = _request(rf, learner)

    fragment = view.render_to_fragment(request, course_id=COURSE_ID)

    assert isinstance(fragment, Fragment)
    assert 'id="ai-assistant-root"' in fragment.content
    assert 'data-state="not_configured"' in fragment.content
    assert NOT_CONFIGURED_MESSAGE in fragment.content
    # The not-configured fragment must not leak configuration values.
    assert "gateway.example.com" not in fragment.content


@pytest.mark.django_db
def test_malformed_config_renders_error(rf, monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,), config=MALFORMED_CONFIG)
    view = AIAssistantFragmentView()
    request = _request(rf, learner)

    fragment = view.render_to_fragment(request, course_id=COURSE_ID)

    assert isinstance(fragment, Fragment)
    assert 'id="ai-assistant-root"' in fragment.content
    assert 'data-state="error"' in fragment.content
    assert CONFIGURATION_ERROR_MESSAGE in fragment.content
    assert "gateway.example.com" not in fragment.content
    assert '"500"' not in fragment.content


@pytest.mark.django_db
def test_enrolled_learner_renders_shell_without_secrets(
    rf, monkeypatch, learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,), config=COMPLETE_CONFIG)
    view = AIAssistantFragmentView()
    request = _request(rf, learner)

    fragment = view.render_to_fragment(request, course_id=COURSE_ID)

    assert isinstance(fragment, Fragment)
    assert 'id="ai-assistant-root"' in fragment.content
    assert 'data-state="ready"' in fragment.content
    assert 'data-course-key="course-v1:Test+Course+2024"' in fragment.content
    # No provider URL, API key, model name, or settings JSON may reach the page.
    assert "gateway.example.com" not in fragment.content
    assert "provider-model-id" not in fragment.content
    assert "sk-course-secret" not in fragment.content
    assert "You are a helpful teaching assistant." not in fragment.content
    # The settings JSON key `"ai_assistant"` must not leak. The static asset
    # URLs legitimately contain the package name ``openedx_ai_assistant``, so
    # assert the JSON spelling (with quotes) rather than the bare substring.
    assert '"ai_assistant"' not in fragment.content


@pytest.mark.django_db
def test_staff_renders_shell(rf, monkeypatch, learner, course_key):
    _install_lms(monkeypatch, staff=(course_key,), config=COMPLETE_CONFIG)
    view = AIAssistantFragmentView()
    request = _request(rf, learner)

    fragment = view.render_to_fragment(request, course_id=COURSE_ID)

    assert isinstance(fragment, Fragment)
    assert 'data-state="ready"' in fragment.content
    assert "sk-course-secret" not in fragment.content
