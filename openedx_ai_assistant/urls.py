"""Course-scoped chat endpoints, mounted by the LMS under ``ai_assistant/``."""

from django.urls import path

from openedx_ai_assistant import views

app_name = "openedx_ai_assistant"

urlpatterns = [
    path("courses/<str:course_id>/history/", views.history, name="history"),
    path("courses/<str:course_id>/ask/", views.ask, name="ask"),
    path("courses/<str:course_id>/reset/", views.reset, name="reset"),
]
