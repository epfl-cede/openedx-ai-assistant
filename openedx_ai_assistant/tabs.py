"""``openedx.course_tab`` entry point for the AI Assistant course tab.

The tab reaches edx-platform base classes through the ``lms.py`` adapters
(SPEC section 8 / plan section 2.4); it never imports edx-platform modules
directly. Public attributes are consumed by Open edX's ``openedx.course_tab``
plugin manager. Enablement semantics are added in the tab enablement slice.
"""

from openedx_ai_assistant.lms import EnrolledTab, TabFragmentViewMixin


class AIAssistantTab(TabFragmentViewMixin, EnrolledTab):
    """Native dynamic course tab for the AI Assistant."""

    type = "ai_assistant"
    title = "AI Assistant"
    priority = 45
    is_dynamic = True
