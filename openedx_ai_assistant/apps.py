"""Django and Open edX LMS plugin registration."""

from django.apps import AppConfig


class AIAssistantConfig(AppConfig):
    """Register the AI Assistant application and course-scoped URLs."""

    name = "openedx_ai_assistant"
    verbose_name = "AI Assistant"
    plugin_app = {
        "url_config": {
            "lms.djangoapp": {
                "namespace": "ai_assistant",
                "regex": r"^courses/{COURSE_ID_PATTERN}/ai-assistant/",
                "relative_path": "urls",
            }
        }
    }
