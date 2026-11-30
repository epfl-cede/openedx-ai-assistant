"""Thin adapters over edx-platform: the only module of this package that imports it.

Each name wraps one platform symbol (``file:line`` at the baseline in
IMPLEMENTATION_PLAN.md section 3). Tests replace this whole module with
``tests/fake_lms.py``; ``tests/test_lms_signatures.py`` verifies both against the
baseline source.
"""

from lms.djangoapps.courseware.tabs import EnrolledTab
from xmodule.modulestore.django import modulestore
from xmodule.modulestore.exceptions import ItemNotFoundError
from xmodule.tabs import TabFragmentViewMixin

__all__ = ["EnrolledTab", "TabFragmentViewMixin", "get_about_html", "get_course"]


def get_course(course_key, depth=0):
    """The course block for ``course_key``, or ``None`` if there is no such course."""
    return modulestore().get_course(course_key, depth=depth)


def get_about_html(course_key, section):
    """Raw HTML of the course about item ``section`` (e.g. ``short_description``), ``""`` if missing."""
    try:
        item = modulestore().get_item(course_key.make_usage_key("about", section))
    except ItemNotFoundError:
        return ""
    return getattr(item, "data", "") or ""
