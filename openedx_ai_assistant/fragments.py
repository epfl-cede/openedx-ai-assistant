"""Full-page fragment adapter for the AI Assistant course tab.

``AIAssistantFragmentView`` is consumed by edx-platform's generic
``course_tab_view`` through ``TabFragmentViewMixin.fragment_view`` (wired via
``AIAssistantTab.fragment_view_name``). It re-checks authorization (menu
visibility is never authorization), resolves the course ``ai_assistant``
configuration, and returns a learner-safe page fragment:

- anonymous / unenrolled / non-staff / cross-course users -> ``Http404``;
- incomplete configuration -> "not configured" fragment;
- malformed configuration -> learner-safe error fragment;
- complete configuration -> the page shell (a mount container for the JS).

The shipped template renders only safe data (the URL course key plus a fixed
state/message); it never receives the provider URL, API key, model name, or the
settings JSON, so a complete-configuration page cannot leak a secret.
"""

from __future__ import annotations

from django.http import Http404
from django.template.loader import render_to_string
from opaque_keys.edx.keys import CourseKey
from web_fragments.fragment import Fragment

from openedx_ai_assistant import access
from openedx_ai_assistant.configuration import (
    IncompleteConfiguration,
    MalformedConfiguration,
    resolve,
)
from openedx_ai_assistant.lms import EdxFragmentView
from openedx_ai_assistant.views import (
    CONFIGURATION_ERROR_MESSAGE,
    NOT_CONFIGURED_MESSAGE,
)

TEMPLATE_NAME = "openedx_ai_assistant/fragment.html"

# Page states rendered by the single shipped template. ``ready`` is the only
# state the JS mounts into; the DOM behavior arrives in slices 20-23.
STATE_READY = "ready"
STATE_NOT_CONFIGURED = "not_configured"
STATE_ERROR = "error"

__all__ = ["AIAssistantFragmentView"]


def _course_key_or_404(course_id):
    """Parse the URL course id; malformed ids are indistinguishable from 404."""
    try:
        return CourseKey.from_string(course_id)
    except Exception:  # noqa: BLE001 - an invalid URL id is simply not found
        raise Http404() from None


class AIAssistantFragmentView(EdxFragmentView):
    """Render the AI Assistant course tab as a full-page web fragment."""

    page_title = "AI Assistant"

    def render_to_fragment(self, request, course_id=None, **kwargs):
        """Authorize the user and render a learner-safe page fragment.

        ``course_id`` is the URL-parsed string the platform passes from
        ``TabFragmentViewMixin.render_to_fragment`` (``str(course.id)``).
        Authorization runs before configuration resolution so an unauthorized
        user never learns whether the course is configured (SPEC section 2 /
        plan section 5).
        """
        if course_id is None:
            raise Http404()
        course_key = _course_key_or_404(course_id)
        access.authorize(request.user, course_key)

        try:
            resolve(course_key)
        except IncompleteConfiguration:
            return self._render_state(
                course_key, STATE_NOT_CONFIGURED, NOT_CONFIGURED_MESSAGE
            )
        except MalformedConfiguration:
            return self._render_state(
                course_key, STATE_ERROR, CONFIGURATION_ERROR_MESSAGE
            )

        return self._render_state(course_key, STATE_READY, None)

    @staticmethod
    def _render_state(course_key, state, message):
        """Render the shipped template for one safe page state."""
        html = render_to_string(
            TEMPLATE_NAME,
            {
                "course_key": str(course_key),
                "state": state,
                "message": message,
            },
        )
        return Fragment(html)
