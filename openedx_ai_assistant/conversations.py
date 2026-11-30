"""Application interface for a user's conversation in one course.

Callers (the HTTP views) have already authorized the user for the course
(``access.authorize``); this module owns persistence and its limits.
"""

from dataclasses import dataclass

from openedx_ai_assistant.models import Message

STORED_HISTORY_LIMIT = 50


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


def history(user, course_key):
    """The stored messages of ``user`` in ``course_key``, oldest first (at most 50)."""
    newest = Message.objects.filter(
        conversation__user=user, conversation__course_key=course_key
    ).order_by("-id")[:STORED_HISTORY_LIMIT]
    return [ChatMessage(message.role, message.content) for message in reversed(newest)]
