"""Course-scoped chat endpoints registered by the LMS plugin."""

from django.urls import path

from openedx_ai_assistant import views


app_name = "ai_assistant"

urlpatterns = [
    path("history/", views.history, name="history"),
    path("ask/", views.ask, name="ask"),
    path("reset/", views.reset, name="reset"),
]
