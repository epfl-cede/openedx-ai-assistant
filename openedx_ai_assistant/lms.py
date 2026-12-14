"""Thin, lazily imported adapters for Open edX LMS APIs."""

from datetime import datetime, timezone

from django.core.exceptions import PermissionDenied


def course_id_pattern():
    """Return the registered course-ID capture used by LMS plugin URLs."""
    try:
        from openedx.core.constants import COURSE_ID_PATTERN
    except ImportError:
        return r"(?P<course_id>[^/+]+(/|\+)[^/+]+(/|\+)[^/?]+)"
    return COURSE_ID_PATTERN


class _LightweightEnrolledTab:
    """Source-compatible base used only when imported outside an LMS."""

    def __init__(self, tab_dict):
        self.name = tab_dict.get("name", self.title)
        self.tab_dict = tab_dict

    @classmethod
    def is_enabled(cls, course, user=None):
        return is_enrolled_or_staff(user, course)


class _LightweightFragmentTab:
    """Generic-route behavior for lightweight public-interface tests."""

    def __init__(self, tab_dict):
        super().__init__(tab_dict)
        self._fragment_view = None

    @property
    def link_func(self):
        def link(course, reverse_func):
            return reverse_func("course_tab_view", args=[str(course.id), self.type])

        return link

    @property
    def fragment_view(self):
        if self._fragment_view is None:
            from django.utils.module_loading import import_string

            self._fragment_view = import_string(self.fragment_view_name)()
        return self._fragment_view

    def render_to_fragment(self, request, course, **kwargs):
        return self.fragment_view.render_to_fragment(
            request, course_id=str(course.id), **kwargs
        )


def enrolled_tab_base():
    """Return EnrolledTab, retaining importability outside a full LMS."""
    try:
        from lms.djangoapps.courseware.tabs import EnrolledTab
    except ImportError:
        return _LightweightEnrolledTab
    return EnrolledTab


def fragment_tab_base():
    """Return TabFragmentViewMixin, or its lightweight public-contract fake."""
    try:
        from xmodule.tabs import TabFragmentViewMixin
    except ImportError:
        return _LightweightFragmentTab
    return TabFragmentViewMixin


def is_direct_course_tab_request(tab_type):
    """Return whether the current request targets this generic course tab."""
    try:
        from crum import get_current_request
    except ImportError:
        return False

    request = get_current_request()
    match = getattr(request, "resolver_match", None)
    return bool(
        match
        and match.url_name == "course_tab_view"
        and match.kwargs.get("tab_type") == tab_type
    )


def course_home_redirect(course_key):
    """Return the LMS redirect exception for a course's home page."""
    from lms.djangoapps.courseware.exceptions import CourseAccessRedirect
    from openedx.features.course_experience import course_home_url

    return CourseAccessRedirect(course_home_url(course_key))


def is_staff_or_course_team(user, course):
    """Return whether the user is global staff, a superuser, or course staff."""
    if not user or not user.is_authenticated:
        return False
    if getattr(user, "is_staff", False) or getattr(user, "is_superuser", False):
        return True

    from lms.djangoapps.courseware.access import has_access

    return bool(has_access(user, "staff", course, course.id))


def is_enrolled_or_staff(user, course):
    """Apply EnrolledTab's authenticated enrollment/staff decision."""
    if not user or not user.is_authenticated:
        return False
    if getattr(user, "is_staff", False) or getattr(user, "is_superuser", False):
        return True

    from common.djangoapps.student.models import CourseEnrollment
    from lms.djangoapps.courseware.access import has_access

    return bool(
        CourseEnrollment.is_enrolled(user, course.id)
        or has_access(user, "staff", course, course.id)
    )


def get_authorized_course(user, course_key):
    """Load an authorized course, translating access redirects for JSON APIs."""
    from lms.djangoapps.courseware.courses import get_course_with_access
    from lms.djangoapps.courseware.exceptions import CourseAccessRedirect

    if isinstance(course_key, str):
        from opaque_keys.edx.keys import CourseKey

        course_key = CourseKey.from_string(course_key)
    try:
        return get_course_with_access(user, "load", course_key, check_if_enrolled=True)
    except CourseAccessRedirect:
        raise PermissionDenied from None


def course_key_field():
    """Return the target release's database field for course identifiers."""
    from django.db import models

    try:
        from opaque_keys.edx.django.models import CourseKeyField
    except ImportError:
        return models.CharField(max_length=255, db_index=True)
    return CourseKeyField(max_length=255, db_index=True)


def get_course_block(course_key):
    """Return the course block resolved through the LMS modulestore."""
    from xmodule.modulestore.django import modulestore

    return modulestore().get_course(course_key)


def get_public_course_overview(course_key):
    """Return the public-name overview for a course."""
    from openedx.core.djangoapps.content.course_overviews.models import CourseOverview

    return CourseOverview.get_from_id(course_key)


def _visible_to_every_learner(block, now):
    """Return whether every enrolled learner can see ``block`` in the outline."""
    if getattr(block, "visible_to_staff_only", False):
        return False
    if getattr(block, "hide_from_toc", False):
        return False
    # ``group_access`` maps partition ids to group ids; any nonempty list restricts.
    if any((getattr(block, "group_access", None) or {}).values()):
        return False
    start = getattr(block, "start", None)
    if isinstance(start, datetime):
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if start > now:
            return False
    return True


def get_public_course_structure(course_key):
    """Return bounded chapter and subsection names every learner can see."""
    course = get_course_block(course_key)
    now = datetime.now(timezone.utc)
    structure = []
    for chapter in course.get_children():
        if not _visible_to_every_learner(chapter, now):
            continue
        name = getattr(chapter, "display_name", "") or ""
        if name:
            subsections = []
            try:
                children = chapter.get_children()
            except Exception:
                children = []
            for subsection in children:
                if not _visible_to_every_learner(subsection, now):
                    continue
                subsection_name = getattr(subsection, "display_name", "") or ""
                if subsection_name:
                    subsections.append(subsection_name)
                if len(subsections) >= 12:
                    break
            structure.append((name, subsections))
        if len(structure) >= 30:
            break
    return structure


def render_fragment_template(template_name, context):
    """Render a package template through Django's escaping engine."""
    from django.template.loader import render_to_string

    return render_to_string(template_name, context)


def make_fragment(content):
    """Create the fragment consumed by the generic LMS course-tab view."""
    from web_fragments.fragment import Fragment

    return Fragment(content)


def static_asset_url(path):
    """Resolve a shipped static asset without exposing configuration."""
    from django.contrib.staticfiles.storage import staticfiles_storage

    return staticfiles_storage.url(path)
