"""Source-verified fakes for the edx-platform modules imported by ``lms.py``.

The test container has no edx-platform on ``sys.path`` (and must never have it
for application imports), so these plain-Python modules stand in for the real
ones. ``tests/test_lms_signatures.py`` parses the pinned baseline source and
fails if any fake signature drifts from the real edx-platform symbol.
"""

from __future__ import annotations

import sys
import types


class EnrolledTab:
    """Fake ``lms.djangoapps.courseware.tabs.EnrolledTab``."""

    @classmethod
    def is_enabled(cls, course, user=None):
        return True


class TabFragmentViewMixin:
    """Fake ``xmodule.tabs.TabFragmentViewMixin``."""

    fragment_view_name = None

    def __init__(self, tab_dict):
        self.tab_dict = tab_dict

    def render_to_fragment(self, request, course, **kwargs):
        raise NotImplementedError


class EdxFragmentView:
    """Fake ``openedx.core.djangoapps.plugin_api.views.EdxFragmentView``."""

    page_title = None


class CourseEnrollment:
    """Fake ``common.djangoapps.student.models.CourseEnrollment``."""

    @classmethod
    def is_enrolled(cls, user, course_key):
        return True


def has_access(user, action, obj, course_key=None):
    """Fake ``lms.djangoapps.courseware.access.has_access``."""
    return True


def get_course(course_id, depth=0):
    """Fake ``lms.djangoapps.courseware.courses.get_course``."""
    raise NotImplementedError


def get_course_with_access(
    user,
    action,
    course_key,
    depth=0,
    check_if_enrolled=False,
    check_survey_complete=True,
    check_if_authenticated=False,
    allow_not_started_courses=False,
):
    """Fake ``lms.djangoapps.courseware.courses.get_course_with_access``."""
    raise NotImplementedError


def get_course_overview_with_access(user, action, course_key, check_if_enrolled=False):
    """Fake ``lms.djangoapps.courseware.courses.get_course_overview_with_access``."""
    raise NotImplementedError


def _module(name: str, **attrs: object) -> types.ModuleType:
    module = types.ModuleType(name)
    for attr, value in attrs.items():
        setattr(module, attr, value)
    return module


# Every dotted import path ``lms.py`` resolves is registered here with its fake
# leaf module. Parent packages are synthesized as namespace packages so the
# ``from <path> import <symbol>`` statements resolve without any real
# edx-platform package on ``sys.path``.
FAKE_MODULES = {
    "lms.djangoapps.courseware.tabs": _module(
        "lms.djangoapps.courseware.tabs", EnrolledTab=EnrolledTab
    ),
    "xmodule.tabs": _module("xmodule.tabs", TabFragmentViewMixin=TabFragmentViewMixin),
    "openedx.core.djangoapps.plugin_api.views": _module(
        "openedx.core.djangoapps.plugin_api.views", EdxFragmentView=EdxFragmentView
    ),
    "common.djangoapps.student.models": _module(
        "common.djangoapps.student.models", CourseEnrollment=CourseEnrollment
    ),
    "lms.djangoapps.courseware.access": _module(
        "lms.djangoapps.courseware.access", has_access=has_access
    ),
    "lms.djangoapps.courseware.courses": _module(
        "lms.djangoapps.courseware.courses",
        get_course=get_course,
        get_course_with_access=get_course_with_access,
        get_course_overview_with_access=get_course_overview_with_access,
    ),
}


def _register_package_chain(fullname: str) -> None:
    parts = fullname.split(".")
    for index in range(1, len(parts)):
        parent = ".".join(parts[:index])
        if parent not in sys.modules:
            package = types.ModuleType(parent)
            package.__path__ = []
            sys.modules[parent] = package


def install() -> None:
    """Inject every fake edx-platform module into ``sys.modules``."""
    for fullname, module in FAKE_MODULES.items():
        _register_package_chain(fullname)
        sys.modules[fullname] = module
