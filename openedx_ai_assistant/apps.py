"""LMS Django AppConfig for openedx-ai-assistant.

This module must stay importable without edx-platform (the test container has
no edx-platform on sys.path). It imports only Django and ``edx_django_utils``
(a declared dependency), and it uses the local ``COURSE_KEY_PATTERN`` literal
(IMPLEMENTATION_PLAN.md section 5) instead of importing
``openedx.core.constants`` so that importing this module never pulls in
edx-platform.
"""

from django.apps import AppConfig
from edx_django_utils.plugins import PluginURLs

# Semantic copy of ``openedx.core.constants.COURSE_KEY_PATTERN``: the URL-
# parsed course key is captured as ``course_key_string`` and later parsed with
# ``CourseKey.from_string`` in the view.
COURSE_KEY_PATTERN = r"(?P<course_key_string>[^/+]+(/|\+)[^/+]+(/|\+)[^/?]+)"


class AIAssistantConfig(AppConfig):
    """Django app configuration for the AI Assistant course tab plugin."""

    name = "openedx_ai_assistant"
    verbose_name = "Open edX AI Assistant"

    plugin_app = {
        PluginURLs.CONFIG: {
            # ``openedx.core.djangoapps.plugins.constants.ProjectType.LMS``
            # has the value ``lms.djangoapp``; use the literal so this module
            # never imports edx-platform.
            "lms.djangoapp": {
                PluginURLs.NAMESPACE: "",
                PluginURLs.REGEX: fr"^courses/{COURSE_KEY_PATTERN}/ai_assistant/",
                PluginURLs.RELATIVE_PATH: "urls",
            }
        }
    }
