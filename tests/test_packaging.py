"""Packaging and LMS registration, through the installed distribution metadata.

edx-platform discovers the plugin only through entry points:
- ``openedx.course_tab`` (``openedx/core/lib/course_tabs.py``) for the tab type;
- ``lms.djangoapp`` (``lms/envs/common.py`` ``get_plugin_apps``, ``lms/urls.py``
  ``get_plugin_url_patterns``) for the Django app and its URLs.
The real ``edx_django_utils.plugins`` functions the LMS calls are used here.
"""

import re
from importlib import metadata

from django.apps import AppConfig, apps
from django.urls import URLResolver
from edx_django_utils.plugins import get_plugin_apps, get_plugin_url_patterns

DISTRIBUTION = "openedx-ai-assistant"
LMS_PROJECT_TYPE = "lms.djangoapp"


def _entry_point(group, name):
    matches = [ep for ep in metadata.entry_points(group=group) if ep.name == name]
    assert len(matches) == 1, f"expected one {group}:{name} entry point, got {matches}"
    return matches[0]


def test_course_tab_entry_point_registers_ai_assistant_tab():
    entry_point = _entry_point("openedx.course_tab", "ai_assistant")

    assert entry_point.value == "openedx_ai_assistant.tabs:AiAssistantTab"
    assert entry_point.dist.metadata["Name"] == DISTRIBUTION


def test_lms_djangoapp_entry_point_loads_plugin_app_config():
    entry_point = _entry_point(LMS_PROJECT_TYPE, "openedx_ai_assistant")
    app_config_class = entry_point.load()

    assert entry_point.dist.metadata["Name"] == DISTRIBUTION
    assert issubclass(app_config_class, AppConfig)
    assert app_config_class.name == "openedx_ai_assistant"


def test_lms_plugin_discovery_adds_the_app():
    assert "openedx_ai_assistant.apps.OpenedxAiAssistantConfig" in get_plugin_apps(
        LMS_PROJECT_TYPE
    )
    assert type(apps.get_app_config("openedx_ai_assistant")).__name__ == (
        "OpenedxAiAssistantConfig"
    )


def test_lms_plugin_discovery_mounts_urls_under_ai_assistant_namespace():
    resolvers = [
        pattern
        for pattern in get_plugin_url_patterns(LMS_PROJECT_TYPE)
        if isinstance(pattern, URLResolver)
        and pattern.namespace == "openedx_ai_assistant"
    ]

    assert len(resolvers) == 1
    resolver = resolvers[0]
    assert resolver.pattern.regex.pattern == "^ai_assistant/"
    assert resolver.urlconf_module.__name__ == "openedx_ai_assistant.urls"


def test_distribution_declares_no_chatgpt_xblock_dependency():
    requirements = metadata.requires(DISTRIBUTION) or []

    assert requirements, "distribution metadata should declare its dependencies"
    forbidden = [
        requirement
        for requirement in requirements
        if re.search(r"chatgpt[-_.]?xblock", requirement, re.IGNORECASE)
    ]
    assert forbidden == []
