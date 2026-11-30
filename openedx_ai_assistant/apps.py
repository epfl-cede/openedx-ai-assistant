"""LMS Django AppConfig for openedx-ai-assistant.

This module must stay importable without edx-platform (the test container has
no edx-platform on sys.path). It imports only Django. URL registration through
``edx_django_utils.plugins.PluginURLs`` is added with the package-owned routes
in a later slice.
"""

from django.apps import AppConfig


class AIAssistantConfig(AppConfig):
    """Django app configuration for the AI Assistant course tab plugin."""

    name = "openedx_ai_assistant"
    verbose_name = "Open edX AI Assistant"
