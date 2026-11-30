"""``openedx.course_tab`` entry point for the AI Assistant course tab.

The entry-point class only needs to be importable in this slice. Its public
tab attributes (``type``, ``title``, ``priority``, ``is_dynamic``) and
enablement semantics are added in the tab slices.
"""


class AIAssistantTab:
    """Native dynamic course tab for the AI Assistant."""
