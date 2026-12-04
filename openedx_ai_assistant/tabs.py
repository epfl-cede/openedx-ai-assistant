"""Native Open edX course tab for the AI Assistant."""

from openedx_ai_assistant import configuration, lms


class AIAssistantTab(lms.fragment_tab_base(), lms.enrolled_tab_base()):
    """An enrolled-course tab whose configuration is resolved per request."""

    title = "AI Assistant"
    type = "ai_assistant"
    priority = 45
    is_dynamic = True
    allow_multiple = False
    fragment_view_name = (
        "openedx_ai_assistant.fragments.AIAssistantFragmentView"
    )

    @classmethod
    def is_enabled(cls, course, user=None):
        """Require both inherited learner access and usable course settings."""
        if not super().is_enabled(course, user):
            return False
        result = configuration.resolve_course_config(course.id)
        return result.status is configuration.ConfigStatus.CONFIGURED
