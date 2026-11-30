"""Application interface for a user's conversation in one course.

Callers (the HTTP views) have already authorized the user for the course
(``access.authorize``); this module owns prompt building, persistence and
their limits.
"""

import logging
from dataclasses import dataclass

from django.db import transaction

from openedx_ai_assistant import providers
from openedx_ai_assistant.errors import AssistantError
from openedx_ai_assistant.models import Conversation, Message

log = logging.getLogger(__name__)

STORED_HISTORY_LIMIT = 50
QUESTION_MAX_LENGTH = 4000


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


def ask(user, course_key, config, question):
    """Answer ``question`` in the user's conversation and store both messages.

    Returns the stored ``(question, answer)`` ``ChatMessage`` pair. Raises
    ``AssistantError`` (``question_blank``, ``question_too_long``) before
    anything is stored or sent, and ``content_flagged`` / ``provider_*`` from
    the gateway with nothing stored. The gateway sees the course's system prompt,
    the stored conversation and the question — never browser-supplied history.
    """
    question = question.strip()
    if not question:
        raise AssistantError("question_blank")
    if len(question) > QUESTION_MAX_LENGTH:
        raise AssistantError("question_too_long")

    conversation, _ = Conversation.objects.get_or_create(user=user, course_key=course_key)
    stored = list(conversation.messages.order_by("id"))
    prompt = (
        [{"role": "system", "content": config.context_text}]
        + [{"role": message.role, "content": message.content} for message in stored]
        + [{"role": Message.USER, "content": question}]
    )
    try:
        answer = providers.reply(config, prompt)
    except AssistantError as error:
        # Code and course only: never exception text, URL, key or gateway bodies.
        log.warning("openedx_ai_assistant provider failure code=%s course=%s", error.code, course_key)
        raise

    with transaction.atomic():
        Message.objects.create(conversation=conversation, role=Message.USER, content=question)
        Message.objects.create(conversation=conversation, role=Message.ASSISTANT, content=answer)
    return ChatMessage(Message.USER, question), ChatMessage(Message.ASSISTANT, answer)
