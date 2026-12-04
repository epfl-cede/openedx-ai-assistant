"""Regression tests for real LMS access and public-course adapter behavior."""

import sys
from types import ModuleType, SimpleNamespace

from django.core.exceptions import PermissionDenied
import pytest

from openedx_ai_assistant import lms


def test_course_access_redirect_is_translated_to_denied(monkeypatch):
    """Enrollment denial uses CourseAccessRedirect in the pinned LMS."""
    courses_module = ModuleType("lms.djangoapps.courseware.courses")
    exceptions_module = ModuleType("lms.djangoapps.courseware.exceptions")

    class CourseAccessRedirect(Exception):
        pass

    def deny_enrollment(user, action, course_key, check_if_enrolled):
        assert action == "load"
        assert check_if_enrolled is True
        raise CourseAccessRedirect("enrollment required")

    courses_module.get_course_with_access = deny_enrollment
    exceptions_module.CourseAccessRedirect = CourseAccessRedirect
    monkeypatch.setitem(
        sys.modules, "lms.djangoapps.courseware.courses", courses_module
    )
    monkeypatch.setitem(
        sys.modules, "lms.djangoapps.courseware.exceptions", exceptions_module
    )

    with pytest.raises(PermissionDenied):
        lms.get_authorized_course(SimpleNamespace(), object())


def test_public_course_structure_excludes_staff_only_blocks(monkeypatch):
    public_subsection = SimpleNamespace(
        display_name="Public subsection", visible_to_staff_only=False
    )
    hidden_subsection = SimpleNamespace(
        display_name="Secret subsection title", visible_to_staff_only=True
    )
    public_chapter = SimpleNamespace(
        display_name="Public chapter",
        visible_to_staff_only=False,
        get_children=lambda: [public_subsection, hidden_subsection],
    )
    hidden_chapter = SimpleNamespace(
        display_name="Secret chapter title",
        visible_to_staff_only=True,
        get_children=lambda: [public_subsection],
    )
    course = SimpleNamespace(
        get_children=lambda: [public_chapter, hidden_chapter]
    )
    monkeypatch.setattr(lms, "get_course_block", lambda course_key: course)

    assert lms.get_public_course_structure("course-v1:Example+One+2026") == [
        ("Public chapter", ["Public subsection"])
    ]
