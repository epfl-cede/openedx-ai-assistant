"""Slice 4: AIAssistantTab attributes and course-tab entry-point discovery.

Observable behavior under test (SPEC section 2 / plan section 6 row 4):

- ``AIAssistantTab`` exposes ``type='ai_assistant'``, ``title='AI Assistant'``,
  ``priority=45``, and ``is_dynamic=True``;
- it subclasses the edx-platform symbols through the ``lms.py`` adapters
  (``TabFragmentViewMixin`` and ``EnrolledTab``), never importing edx-platform
  modules directly;
- the installed ``openedx.course_tab`` entry point ``ai_assistant`` resolves to
  ``openedx_ai_assistant.tabs:AIAssistantTab``.
"""

from __future__ import annotations

import importlib.metadata

from openedx_ai_assistant.lms import EnrolledTab, TabFragmentViewMixin
from openedx_ai_assistant.tabs import AIAssistantTab


def test_tab_class_attributes():
    assert AIAssistantTab.type == "ai_assistant"
    assert AIAssistantTab.title == "AI Assistant"
    assert AIAssistantTab.priority == 45
    assert AIAssistantTab.is_dynamic is True


def test_tab_subclasses_lms_adapters():
    assert issubclass(AIAssistantTab, TabFragmentViewMixin)
    assert issubclass(AIAssistantTab, EnrolledTab)


def test_tab_entry_point_resolves_to_class():
    entry_points = importlib.metadata.entry_points()
    course_tab = {
        ep.name: ep for ep in entry_points.select(group="openedx.course_tab")
    }
    entry_point = course_tab["ai_assistant"]
    assert entry_point.value == "openedx_ai_assistant.tabs:AIAssistantTab"
    assert entry_point.load() is AIAssistantTab
