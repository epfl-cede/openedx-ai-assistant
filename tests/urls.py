"""URLconf used by the Django test client for the HTTP slices.

Mirrors the real ``PluginURLs`` registration in ``openedx_ai_assistant.apps``:
the outer ``re_path`` strips the ``courses/<course-key>/ai_assistant/`` prefix
(and captures ``course_key_string``) and delegates the remaining path to the
package URLconf. This keeps the course key URL-parsed in tests exactly as the
LMS router does at runtime.
"""

from django.urls import include, re_path

from openedx_ai_assistant.apps import COURSE_KEY_PATTERN

urlpatterns = [
    re_path(
        rf"^courses/{COURSE_KEY_PATTERN}/ai_assistant/",
        include("openedx_ai_assistant.urls"),
    ),
]
