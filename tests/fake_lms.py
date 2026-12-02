"""Source-verified fake of ``openedx_ai_assistant.lms`` (installed by ``tests/conftest.py``).

Public names and signatures equal ``lms.py``'s. ``CourseTab`` (attributes and
``__init__``), ``EnrolledTab`` and ``TabFragmentViewMixin`` are verbatim copies
of the baseline edx-platform classes (docstrings aside); ``has_access`` and
``CourseEnrollment.is_enrolled`` keep the baseline signatures over an in-memory
registry. ``tests/test_lms_signatures.py`` fails if any of this drifts.

Platform code copied from edx-platform (AGPL-3.0) at the recorded baseline:
``xmodule/tabs.py`` and ``lms/djangoapps/courseware/tabs.py``.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone

from django.utils.module_loading import import_string

__all__ = ["EnrolledTab", "TabFragmentViewMixin", "get_about_html", "get_course"]

_courses = {}
_about_html = {}
_enrollments = set()
_course_staff = set()


# --- test helpers ---------------------------------------------------------------

# xmodule/course_metadata_utils.py DEFAULT_START_DATE: the default of CourseFields.start.
DEFAULT_START_DATE = datetime(2030, 1, 1, tzinfo=timezone.utc)
# The default start of a FakeBlock: long past, so the block is released.
RELEASED_START_DATE = datetime(2020, 1, 1, tzinfo=timezone.utc)


@dataclass
class FakeBlock:
    """A chapter, subsection or unit: the block fields the plugin reads (baseline names)."""

    display_name: str
    children: list = field(default_factory=list)
    # xmodule/modulestore/inheritance.py InheritanceMixin fields.
    visible_to_staff_only: bool = False
    hide_from_toc: bool = False
    # Real blocks inherit the course start; fake blocks are released unless a test says otherwise.
    start: datetime = RELEASED_START_DATE
    # {partition_id: [group_id, ...]}; empty (or only empty lists) means no group restriction.
    group_access: dict = field(default_factory=dict)

    def get_children(self):
        return list(self.children)


@dataclass
class FakeCourse:
    """The course block attributes the plugin reads (xmodule/course_block.py CourseFields names)."""

    id: object
    display_name: str = "Demo Course"
    other_course_settings: dict = field(default_factory=dict)
    # CourseFields.course_visibility ("private" | "public_outline" | "public").
    course_visibility: str = "private"
    start: datetime = DEFAULT_START_DATE
    end: datetime = None
    enrollment_start: datetime = None
    enrollment_end: datetime = None
    self_paced: bool = False
    children: list = field(default_factory=list)

    def get_children(self):
        return list(self.children)


@dataclass
class FakeCourseOverview:
    """A ``CourseOverview`` (openedx/core/djangoapps/content/course_overviews/models.py).

    What the Learning MFE's ``course_metadata`` view passes to ``get_course_tab_list``.
    It has the course ``id`` but, unlike the course block, no ``other_course_settings``.
    """

    id: object
    display_name: str = "Demo Course"


def reset():
    """Forget every course, about item, enrollment and course staff role."""
    _courses.clear()
    _about_html.clear()
    _enrollments.clear()
    _course_staff.clear()


def add_course(course):
    _courses[course.id] = course
    return course


def set_about_html(course_key, section, html):
    _about_html[(course_key, section)] = html


def enroll(user, course_key):
    _enrollments.add((user.pk, course_key))


def make_staff(user, course_key):
    _course_staff.add((user.pk, course_key))


# --- platform permission helpers (baseline signatures) ------------------------------

def has_access(user, action, obj, course_key=None):
    """Course ``staff`` access: global staff or a course staff role (other actions unsupported)."""
    if action != "staff":
        raise NotImplementedError(f"fake has_access only supports 'staff', not {action!r}")
    return bool(user.is_staff) or (user.pk, course_key or obj.id) in _course_staff


class CourseEnrollment:
    @classmethod
    def is_enrolled(cls, user, course_key):
        return (user.pk, course_key) in _enrollments


# --- platform classes (verbatim baseline copies) ----------------------------------

class CourseTab:
    """Baseline ``xmodule.tabs.CourseTab`` class attributes and ``__init__``."""

    type = ''
    title = None
    body_class = None
    online_help_token = None
    is_hideable = False
    is_hidden = False
    priority = None
    is_movable = False
    is_collection = False
    is_dynamic = False
    is_default = True
    allow_multiple = False
    view_name = None
    course_staff_only = False
    supports_preview_menu = False

    def __init__(self, tab_dict):
        super().__init__()
        self.name = tab_dict.get('name', self.title)
        self.tab_id = tab_dict.get('tab_id', getattr(self, 'tab_id', self.type))
        self.course_staff_only = tab_dict.get('course_staff_only', False)
        self.is_hidden = tab_dict.get('is_hidden', False)

        self.tab_dict = tab_dict


class EnrolledTab(CourseTab):
    """Baseline ``lms.djangoapps.courseware.tabs.EnrolledTab``."""

    @classmethod
    def is_enabled(cls, course, user=None):
        return user and user.is_authenticated and \
            bool(CourseEnrollment.is_enrolled(user, course.id) or has_access(user, 'staff', course, course.id))


class TabFragmentViewMixin:
    """Baseline ``xmodule.tabs.TabFragmentViewMixin``."""

    fragment_view_name = None

    def __init__(self, tab_dict):
        super().__init__(tab_dict)
        self._fragment_view = None

    @property
    def link_func(self):
        # If a view_name is specified, then use the default link function
        if self.view_name:
            return super().link_func

        # If not, then use the generic course tab URL
        def link_func(course, reverse_func):
            """ Returns a function that returns the course tab's URL. """
            return reverse_func("course_tab_view", args=[str(course.id), self.type])

        return link_func

    @property
    def url_slug(self):
        return "tab/" + self.type

    @property
    def fragment_view(self):
        if not self._fragment_view:
            self._fragment_view = import_string(self.fragment_view_name)()
        return self._fragment_view

    def render_to_fragment(self, request, course, **kwargs):
        return self.fragment_view.render_to_fragment(request, course_id=str(course.id), **kwargs)

    def __hash__(self):
        """ Return a hash representation of Tab Object. """
        return hash(repr(self))


# --- lms.py adapters --------------------------------------------------------------

def get_course(course_key, depth=0):
    return _courses.get(course_key)


def get_about_html(course_key, section):
    return _about_html.get((course_key, section), "")
