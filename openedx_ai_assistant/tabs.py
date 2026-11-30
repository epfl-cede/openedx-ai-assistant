"""``openedx.course_tab`` entry point for the AI Assistant course tab.

The tab reaches edx-platform base classes through the ``lms.py`` adapters
(SPEC section 8 / plan section 2.4); it never imports edx-platform modules
directly. Public attributes are consumed by Open edX's ``openedx.course_tab``
plugin manager. Enablement follows ``EnrolledTab`` semantics plus the package's
course-configuration validator (SPEC section 2 / plan section 3).
"""

import openedx_ai_assistant.lms as lms
from openedx_ai_assistant.configuration import (
    IncompleteConfiguration,
    MalformedConfiguration,
    validate_ai_assistant,
)
from openedx_ai_assistant.lms import EnrolledTab, TabFragmentViewMixin


class AIAssistantTab(TabFragmentViewMixin, EnrolledTab):
    """Native dynamic course tab for the AI Assistant."""

    type = "ai_assistant"
    title = "AI Assistant"
    priority = 45
    is_dynamic = True
    fragment_view_name = "openedx_ai_assistant.fragments.AIAssistantFragmentView"

    @classmethod
    def is_enabled(cls, course, user=None):
        """Enable only for authenticated enrolled-or-staff users with a valid
        course ``ai_assistant`` configuration.

        Access semantics mirror ``EnrolledTab.is_enabled``: the user must be
        authenticated and either enrolled in ``course.id`` or have ``staff``
        access to it. The configuration side must be complete and valid
        (``validate_ai_assistant``); incomplete or malformed config disables
        the tab just like an unauthorized user does.
        """
        if user is None or not getattr(user, "is_authenticated", False):
            return False

        if not (
            lms.CourseEnrollment.is_enrolled(user, course.id)
            or lms.has_access(user, "staff", course, course.id)
        ):
            return False

        raw_settings = getattr(course, "other_course_settings", None) or {}
        if not isinstance(raw_settings, dict):
            return False
        try:
            validate_ai_assistant(raw_settings.get("ai_assistant"))
        except (IncompleteConfiguration, MalformedConfiguration):
            return False
        return True
