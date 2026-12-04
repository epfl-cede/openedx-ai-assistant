"""Django and Open edX LMS plugin registration."""

from django.apps import AppConfig

from openedx_ai_assistant.lms import course_id_pattern


class AIAssistantConfig(AppConfig):
    """Register the AI Assistant application and course-scoped URLs."""

    name = "openedx_ai_assistant"
    verbose_name = "AI Assistant"
    plugin_app = {
        "url_config": {
            "lms.djangoapp": {
                "namespace": "ai_assistant",
                "regex": fr"^courses/{course_id_pattern()}/ai-assistant/",
                "relative_path": "urls",
            }
        }
    }
