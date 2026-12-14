"""Regression tests for real LMS access and public-course adapter behavior."""

import sys
from datetime import datetime, timedelta, timezone
from types import ModuleType, SimpleNamespace

import pytest
from django.core.exceptions import PermissionDenied

from openedx_ai_assistant import lms


@pytest.mark.parametrize(
    "url_name,requested_tab,expected",
    [
        ("course_tab_view", "ai_assistant", True),
        ("course_tab_view", "discussion", False),
        ("course_home", "ai_assistant", False),
    ],
)
def test_direct_course_tab_request_detection(
    monkeypatch, url_name, requested_tab, expected
):
    crum_module = ModuleType("crum")
    request = SimpleNamespace(
        resolver_match=SimpleNamespace(
            url_name=url_name,
            kwargs={"tab_type": requested_tab},
        )
    )
    crum_module.get_current_request = lambda: request
    monkeypatch.setitem(sys.modules, "crum", crum_module)

    assert lms.is_direct_course_tab_request("ai_assistant") is expected


def test_course_home_redirect_uses_the_lms_course_home_url(monkeypatch):
    exceptions_module = ModuleType("lms.djangoapps.courseware.exceptions")
    experience_module = ModuleType("openedx.features.course_experience")

    class CourseAccessRedirect(Exception):
        def __init__(self, url):
            super().__init__(url)
            self.url = url

    exceptions_module.CourseAccessRedirect = CourseAccessRedirect
    experience_module.course_home_url = lambda course_key: (
        f"/learning/course/{course_key}/home"
    )
    monkeypatch.setitem(
        sys.modules, "lms.djangoapps.courseware.exceptions", exceptions_module
    )
    monkeypatch.setitem(
        sys.modules, "openedx.features.course_experience", experience_module
    )

    redirect = lms.course_home_redirect("course-v1:Example+Course+2026")

    assert isinstance(redirect, CourseAccessRedirect)
    assert redirect.url == "/learning/course/course-v1:Example+Course+2026/home"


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


@pytest.mark.parametrize(
    "attributes",
    [
        {"is_staff": True, "is_superuser": False},
        {"is_staff": False, "is_superuser": True},
    ],
)
def test_global_staff_and_superusers_satisfy_staff_only_access(attributes):
    user = SimpleNamespace(is_authenticated=True, **attributes)

    assert lms.is_staff_or_course_team(user, SimpleNamespace(id="course-key"))


@pytest.mark.parametrize("course_staff", [True, False])
def test_course_team_access_uses_lms_staff_permission(monkeypatch, course_staff):
    access_module = ModuleType("lms.djangoapps.courseware.access")
    calls = []

    def has_access(user, action, course, course_key):
        calls.append((user, action, course, course_key))
        return course_staff

    access_module.has_access = has_access
    monkeypatch.setitem(sys.modules, "lms.djangoapps.courseware.access", access_module)
    user = SimpleNamespace(is_authenticated=True, is_staff=False, is_superuser=False)
    course = SimpleNamespace(id="course-key")

    assert lms.is_staff_or_course_team(user, course) is course_staff
    assert calls == [(user, "staff", course, "course-key")]


def test_anonymous_user_never_satisfies_staff_only_access():
    user = SimpleNamespace(is_authenticated=False, is_staff=True, is_superuser=True)

    assert not lms.is_staff_or_course_team(user, SimpleNamespace(id="course-key"))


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
    course = SimpleNamespace(get_children=lambda: [public_chapter, hidden_chapter])
    monkeypatch.setattr(lms, "get_course_block", lambda course_key: course)

    assert lms.get_public_course_structure("course-v1:Example+One+2026") == [
        ("Public chapter", ["Public subsection"])
    ]


def test_public_course_structure_excludes_hidden_unreleased_and_restricted_blocks(
    monkeypatch,
):
    now = datetime.now(timezone.utc)
    future = now + timedelta(days=1)
    public_chapter = SimpleNamespace(
        display_name="Public chapter",
        visible_to_staff_only=False,
        get_children=lambda: [
            SimpleNamespace(
                display_name="Public subsection", visible_to_staff_only=False
            ),
            SimpleNamespace(display_name="Hidden subsection", hide_from_toc=True),
            SimpleNamespace(display_name="Unreleased subsection", start=future),
            SimpleNamespace(
                display_name="Cohort subsection", group_access={"group": [1]}
            ),
            SimpleNamespace(
                display_name="Unrestricted subsection", group_access={"group": []}
            ),
        ],
    )
    hidden_chapter = SimpleNamespace(
        display_name="Hidden chapter",
        hide_from_toc=True,
        get_children=lambda: [
            SimpleNamespace(display_name="Hidden child", visible_to_staff_only=False)
        ],
    )
    unreleased_chapter = SimpleNamespace(
        display_name="Unreleased chapter",
        start=future,
        get_children=lambda: [
            SimpleNamespace(
                display_name="Unreleased child", visible_to_staff_only=False
            )
        ],
    )
    restricted_chapter = SimpleNamespace(
        display_name="Restricted chapter",
        group_access={"enrollment_track": ["verified"]},
        get_children=lambda: [
            SimpleNamespace(
                display_name="Restricted child", visible_to_staff_only=False
            )
        ],
    )
    course = SimpleNamespace(
        get_children=lambda: [
            public_chapter,
            hidden_chapter,
            unreleased_chapter,
            restricted_chapter,
        ]
    )
    monkeypatch.setattr(lms, "get_course_block", lambda course_key: course)

    assert lms.get_public_course_structure("course-v1:Example+One+2026") == [
        ("Public chapter", ["Public subsection", "Unrestricted subsection"])
    ]
