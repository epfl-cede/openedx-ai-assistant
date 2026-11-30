"""Mount package endpoints under their LMS course prefix for client tests."""

from django.urls import include, re_path


urlpatterns = [
    re_path(
        r"^courses/(?P<course_id>[^/]+)/ai-assistant/",
        include("openedx_ai_assistant.urls"),
    ),
]
