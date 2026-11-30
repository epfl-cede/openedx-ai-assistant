"""LMS Django app registration (``lms.djangoapp`` plugin entry point).

``plugin_app`` uses the literal keys of ``edx_django_utils.plugins.PluginURLs``
and ``ProjectType.LMS`` (``openedx/core/djangoapps/plugins/constants.py``) so this
module imports neither ``edx_django_utils`` nor ``openedx``.
"""

from django.apps import AppConfig


class OpenedxAiAssistantConfig(AppConfig):
    name = "openedx_ai_assistant"
    verbose_name = "Open edX AI Assistant"
    default_auto_field = "django.db.models.BigAutoField"

    plugin_app = {
        "url_config": {
            "lms.djangoapp": {
                "namespace": "openedx_ai_assistant",
                "regex": r"^ai_assistant/",
                "relative_path": "urls",
            }
        }
    }
