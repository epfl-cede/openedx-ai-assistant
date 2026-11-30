"""Package-owned URLconf for the course-scoped chat endpoints.

The ``courses/<course_key>/ai_assistant/`` prefix (and the URL-parsed
``course_key_string``) comes from the ``PluginURLs`` registration in
``openedx_ai_assistant.apps``; this module only declares the routes after that
prefix. The course key is therefore always read from the URL and never from a
request body (SPEC section 5 / plan section 5).
"""

from django.urls import path

from openedx_ai_assistant import views

app_name = "openedx_ai_assistant"

urlpatterns = [
    path("history/", views.history, name="history"),
    path("ask/", views.ask, name="ask"),
    path("reset/", views.reset, name="reset"),
]
