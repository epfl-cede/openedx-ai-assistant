"""The ``ai_assistant`` course tab (``openedx.course_tab`` entry point).

A dynamic tab: the LMS shows it for a course only when ``is_enabled`` holds.
With no ``view_name``, ``TabFragmentViewMixin`` links it to the platform's
generic ``course_tab_view`` route, whose page is ``fragment_view_name``.
"""

from django.utils.translation import gettext_noop

from openedx_ai_assistant import lms
from openedx_ai_assistant.access import assistant_config_for
from openedx_ai_assistant.errors import AssistantError


class AiAssistantTab(lms.TabFragmentViewMixin, lms.EnrolledTab):
    type = "ai_assistant"
    title = gettext_noop("AI Assistant")
    priority = 45
    is_dynamic = True
    # Never persisted into new courses by Studio; enablement follows the settings.
    is_default = False
    view_name = None
    fragment_view_name = "openedx_ai_assistant.fragments.AiAssistantFragmentView"

    @classmethod
    def is_enabled(cls, course, user=None):
        """Enrolled learner or course staff, and complete, valid course settings.

        ``course`` is the course block (legacy courseware) or a ``CourseOverview``
        (Learning MFE ``course_metadata`` API).
        """
        try:
            assistant_config_for(user, course)
        except AssistantError:
            return False
        return True
