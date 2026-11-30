"""Slice 5: ``AIAssistantTab.is_enabled`` enablement matrix.

Observable behavior under test (SPEC section 2 / plan section 6 row 5):

- an authenticated enrolled learner with a complete config -> enabled;
- an authenticated staff/instructor with a complete config -> enabled;
- anonymous, unauthenticated, unenrolled non-staff, incomplete config, and
  malformed config -> disabled.

The access check follows ``EnrolledTab.is_enabled`` semantics; the configuration
side follows ``validate_ai_assistant`` (slice 3). Both the enrollment/staff
adapters and the config are fed from fakes/plain values, never a real LMS.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import openedx_ai_assistant.lms as lms
from openedx_ai_assistant.tabs import AIAssistantTab

COMPLETE_CONFIG = {
    "base_url": "https://gateway.example.com/v1",
    "model_name": "provider-model-id",
}

COURSE_ID = "course-v1:Test+Course+2024"


class FakeCourse:
    """A minimal course block exposing ``id`` and ``other_course_settings``."""

    def __init__(self, ai_assistant=None, other_course_settings=None):
        self.id = COURSE_ID
        if other_course_settings is None:
            other_course_settings = {"ai_assistant": ai_assistant}
        self.other_course_settings = other_course_settings


class FakeUser:
    """A minimal user exposing Django's ``is_authenticated`` flag."""

    def __init__(self, authenticated=True):
        self.is_authenticated = authenticated


def _set_access(monkeypatch, enrolled, staff):
    """Fake the two LMS access adapters used by ``is_enabled``."""
    monkeypatch.setattr(
        lms.CourseEnrollment,
        "is_enrolled",
        lambda user, course_key: enrolled,
    )
    monkeypatch.setattr(
        lms,
        "has_access",
        lambda user, action, course, course_key: staff,
    )


def test_enrolled_learner_complete_enabled(monkeypatch):
    _set_access(monkeypatch, enrolled=True, staff=False)
    course = FakeCourse(ai_assistant=COMPLETE_CONFIG)
    assert AIAssistantTab.is_enabled(course, FakeUser()) is True


def test_staff_complete_enabled(monkeypatch):
    _set_access(monkeypatch, enrolled=False, staff=True)
    course = FakeCourse(ai_assistant=COMPLETE_CONFIG)
    assert AIAssistantTab.is_enabled(course, FakeUser()) is True


def test_anonymous_complete_disabled(monkeypatch):
    _set_access(monkeypatch, enrolled=True, staff=True)
    course = FakeCourse(ai_assistant=COMPLETE_CONFIG)
    assert AIAssistantTab.is_enabled(course, None) is False


def test_unauthenticated_complete_disabled(monkeypatch):
    _set_access(monkeypatch, enrolled=True, staff=True)
    course = FakeCourse(ai_assistant=COMPLETE_CONFIG)
    assert AIAssistantTab.is_enabled(course, FakeUser(authenticated=False)) is False


def test_unenrolled_nonstaff_complete_disabled(monkeypatch):
    _set_access(monkeypatch, enrolled=False, staff=False)
    course = FakeCourse(ai_assistant=COMPLETE_CONFIG)
    assert AIAssistantTab.is_enabled(course, FakeUser()) is False


@pytest.mark.parametrize(
    "settings",
    [
        {"model_name": "provider-model-id"},  # missing base_url
        {"base_url": "https://gateway.example.com/v1"},  # missing model_name
        {"base_url": "   ", "model_name": "provider-model-id"},  # blank base_url
        {"base_url": "https://gateway.example.com/v1", "model_name": "  "},  # blank model_name
        None,  # section missing
    ],
)
def test_incomplete_config_disabled(monkeypatch, settings):
    _set_access(monkeypatch, enrolled=True, staff=False)
    course = FakeCourse(ai_assistant=settings)
    assert AIAssistantTab.is_enabled(course, FakeUser()) is False


def test_missing_section_key_disabled(monkeypatch):
    _set_access(monkeypatch, enrolled=True, staff=False)
    course = FakeCourse(other_course_settings={})
    assert AIAssistantTab.is_enabled(course, FakeUser()) is False


def test_other_course_settings_none_disabled(monkeypatch):
    _set_access(monkeypatch, enrolled=True, staff=False)
    course = SimpleNamespace(id=COURSE_ID, other_course_settings=None)
    assert AIAssistantTab.is_enabled(course, FakeUser()) is False


def test_other_course_settings_non_dict_disabled(monkeypatch):
    _set_access(monkeypatch, enrolled=True, staff=False)
    course = SimpleNamespace(id=COURSE_ID, other_course_settings="not-a-dict")
    assert AIAssistantTab.is_enabled(course, FakeUser()) is False


@pytest.mark.parametrize(
    "settings",
    [
        {"base_url": 123, "model_name": "provider-model-id"},  # wrong type
        {"base_url": "https://gateway.example.com/v1", "model_name": 123},  # wrong type
        {"base_url": "ftp://gateway.example.com/v1", "model_name": "provider-model-id"},  # non-http(s)
        {
            "base_url": "https://gateway.example.com/v1",
            "model_name": "provider-model-id",
            "max_tokens": 0,
        },  # out of range
        {
            "base_url": "https://gateway.example.com/v1",
            "model_name": "provider-model-id",
            "include_course_overview": 1,
        },  # wrong type
    ],
)
def test_malformed_config_disabled(monkeypatch, settings):
    _set_access(monkeypatch, enrolled=True, staff=False)
    course = FakeCourse(ai_assistant=settings)
    assert AIAssistantTab.is_enabled(course, FakeUser()) is False
