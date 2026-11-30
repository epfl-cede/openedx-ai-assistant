"""The assistant page shown by the ``ai_assistant`` tab on the generic course-tab route.

``TabFragmentViewMixin.render_to_fragment`` calls
``AiAssistantFragmentView().render_to_fragment(request, course_id=...)``. The
platform's ``CourseTabView`` only checks ``load`` access (public courses pass
it) and renders tabs persisted in ``course.tabs`` without ``is_enabled``, so the
page re-runs the assistant's authorization rule and answers ``Http404`` on any
refusal (``CourseTabView.handle_exceptions`` re-raises it).
"""

from django.contrib.staticfiles.storage import staticfiles_storage
from django.http import Http404
from django.template.loader import render_to_string
from django.urls import reverse
from web_fragments.fragment import Fragment
from web_fragments.views import FragmentView

from openedx_ai_assistant.access import authorize
from openedx_ai_assistant.conversations import QUESTION_MAX_LENGTH
from openedx_ai_assistant.errors import AssistantError

TEMPLATE = "openedx_ai_assistant/assistant.html"
STYLESHEET = "openedx_ai_assistant/assistant.css"
SCRIPT = "openedx_ai_assistant/assistant.js"


class AiAssistantFragmentView(FragmentView):
    def render_to_fragment(self, request, course_id=None, **kwargs):
        """The chat page for an authorized member of a configured course, else ``Http404``."""
        try:
            access = authorize(request.user, course_id)
        except AssistantError as error:
            raise Http404("The AI Assistant is not available for this course.") from error
        course_id = str(access.course_key)
        context = {
            "course_name": access.course.display_name,
            "history_url": reverse("openedx_ai_assistant:history", args=[course_id]),
            "ask_url": reverse("openedx_ai_assistant:ask", args=[course_id]),
            "reset_url": reverse("openedx_ai_assistant:reset", args=[course_id]),
            "max_question_length": QUESTION_MAX_LENGTH,
            "include_course_overview": access.config.include_course_overview,
        }
        fragment = Fragment(render_to_string(TEMPLATE, context, request=request))
        fragment.add_css_url(staticfiles_storage.url(STYLESHEET))
        fragment.add_javascript_url(staticfiles_storage.url(SCRIPT))
        return fragment
