"""Safe fragment adapter for the generic Open edX course-tab route."""

from django.core.exceptions import PermissionDenied
from django.urls import reverse

from openedx_ai_assistant import configuration, lms


class AIAssistantFragmentView:
    """Reauthorize and render only public course display information."""

    def render_to_fragment(self, request, course_id, **kwargs):
        if not request.user.is_authenticated:
            raise lms.course_home_redirect(course_id)
        course = lms.get_authorized_course(request.user, course_id)
        result = configuration.resolve_course_config(course.id)
        if result.status is not configuration.ConfigStatus.CONFIGURED:
            raise PermissionDenied("AI Assistant is not configured for this course.")
        if not configuration.user_can_access(result.config, request.user, course):
            raise PermissionDenied("You do not have access to this AI Assistant.")

        overview = lms.get_public_course_overview(course.id)
        endpoint_urls = {
            f"{action}_url": reverse(
                f"ai_assistant:{action}", kwargs={"course_id": str(course.id)}
            )
            for action in ("history", "ask", "reset")
        }
        content = lms.render_fragment_template(
            "openedx_ai_assistant/assistant.html",
            {
                "course_name": overview.display_name,
                "course_org": overview.display_org_with_default,
                **endpoint_urls,
            },
        )
        fragment = lms.make_fragment(content)
        for asset in (
            "openedx_ai_assistant/vendor/katex/katex.min.css",
            "openedx_ai_assistant/assistant.css",
        ):
            fragment.add_css_url(lms.static_asset_url(asset))
        for asset in (
            "openedx_ai_assistant/vendor/katex/katex.min.js",
            "openedx_ai_assistant/vendor/markdown.js",
            "openedx_ai_assistant/assistant.js",
        ):
            fragment.add_javascript_url(lms.static_asset_url(asset))
        return fragment
