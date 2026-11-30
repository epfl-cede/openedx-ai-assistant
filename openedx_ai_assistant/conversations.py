"""Conversation application interface.

The package-owned HTTP views call into this module; it owns persistence,
limits, prompt construction, and provider orchestration. It reads only from
the package's own models (server truth) and never imports edx-platform.

This slice establishes ``history``: the stored messages for ``(user,
course_key)`` returned in ascending ``seq`` order as plain dicts. Later slices
add ``chat``/``reset`` and the bounded-history cap.
"""

from openedx_ai_assistant.models import ConversationMessage


def history(user, course_key):
    """Return the stored conversation messages for ``(user, course_key)``.

    The returned list is ordered by ascending ``seq`` and scoped strictly to
    the given user and course. Each item is ``{"role": "user"|"assistant",
    "content": "..."}``.
    """
    messages = ConversationMessage.objects.filter(
        user=user, course_key=course_key
    ).order_by("seq")

    return [
        {"role": message.role, "content": message.content}
        for message in messages
    ]
