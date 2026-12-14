"""Native Open edX course tab for the AI Assistant."""

import logging

from openedx_ai_assistant import configuration, lms

logger = logging.getLogger(__name__)


class AIAssistantTab(lms.fragment_tab_base(), lms.enrolled_tab_base()):
    """An enrolled-course tab whose configuration is resolved per request."""

    title = "AI Assistant"
    type = "ai_assistant"
    priority = 45
    is_dynamic = True
    allow_multiple = False
    fragment_view_name = "openedx_ai_assistant.fragments.AIAssistantFragmentView"

    @classmethod
    def is_enabled(cls, course, user=None):
        """Require learner access plus usable settings; never break the LMS."""
        if (
            user is None or not user.is_authenticated
        ) and lms.is_direct_course_tab_request(cls.type):
            # The generic LMS view must resolve the tab before its fragment can
            # redirect an anonymous visitor to course home.
            return True
        if not super().is_enabled(course, user):
            return False
        try:
            result = configuration.resolve_course_config(course.id)
            if result.status is not configuration.ConfigStatus.CONFIGURED:
                return False
            return configuration.user_can_access(result.config, user, course)
        except Exception:
            # Tab enablement must be total: a resolver/modulestore/access failure
            # hides the tab instead of failing the platform page or API request.
            logger.warning(
                "AI Assistant availability check failed for course %s",
                getattr(course, "id", ""),
                exc_info=True,
            )
            return False
