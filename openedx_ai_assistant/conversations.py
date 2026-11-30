"""Application interface for a user's conversation in one course.

Callers (the HTTP views) have already authorized the user for the course
(``access.authorize``); this module owns prompt building, persistence and
their limits.
"""

import logging
from dataclasses import dataclass

from django.db import transaction

from openedx_ai_assistant import course_overview, providers
from openedx_ai_assistant.errors import AssistantError
from openedx_ai_assistant.models import Conversation, Message

log = logging.getLogger(__name__)

STORED_HISTORY_LIMIT = 50
PAYLOAD_HISTORY_LIMIT = 20
STORED_MESSAGE_MAX_LENGTH = 16000
QUESTION_MAX_LENGTH = 4000
COURSE_OVERVIEW_INTRO = "\n\nGeneral information about this course:\n"


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


def history(user, course_key):
    """The stored messages of ``user`` in ``course_key``, oldest first (``ask`` keeps at most 50)."""
    stored = Message.objects.filter(
        conversation__user=user, conversation__course_key=course_key
    ).order_by("id")
    return [ChatMessage(message.role, message.content) for message in stored]


def ask(user, course_key, config, question):
    """Answer ``question`` in the user's conversation and store both messages.

    Returns the stored ``(question, answer)`` ``ChatMessage`` pair. Raises
    ``AssistantError`` (``question_blank``, ``question_too_long``) before
    anything is stored or sent, and ``content_flagged`` / ``provider_*`` from
    the gateway with nothing stored. The gateway sees the course's system prompt
    (``context_text`` plus, if enabled, the public course overview), the last 20
    stored messages and the question — never browser-supplied
    history. The answer is stored (and returned) as its first 16000 characters;
    only the newest 50 messages of the conversation are kept.
    """
    question = question.strip()
    if not question:
        raise AssistantError("question_blank")
    if len(question) > QUESTION_MAX_LENGTH:
        raise AssistantError("question_too_long")

    conversation, _ = Conversation.objects.get_or_create(user=user, course_key=course_key)
    recent = reversed(conversation.messages.order_by("-id")[:PAYLOAD_HISTORY_LIMIT])
    prompt = (
        [{"role": "system", "content": _system_prompt(course_key, config)}]
        + [{"role": message.role, "content": message.content} for message in recent]
        + [{"role": Message.USER, "content": question}]
    )
    try:
        answer = providers.reply(config, prompt)
    except AssistantError as error:
        # Code and course only: never exception text, URL, key or gateway bodies.
        log.warning("openedx_ai_assistant provider failure code=%s course=%s", error.code, course_key)
        raise
    answer = answer[:STORED_MESSAGE_MAX_LENGTH]

    with transaction.atomic():
        Message.objects.create(conversation=conversation, role=Message.USER, content=question)
        Message.objects.create(conversation=conversation, role=Message.ASSISTANT, content=answer)
        _drop_messages_beyond_limit(conversation)
    return ChatMessage(Message.USER, question), ChatMessage(Message.ASSISTANT, answer)


def _system_prompt(course_key, config):
    """The course's ``context_text``, then its public overview when enabled and available."""
    if config.include_course_overview:
        overview = course_overview.course_overview(course_key)
        if overview:
            return config.context_text + COURSE_OVERVIEW_INTRO + overview
    return config.context_text


def _drop_messages_beyond_limit(conversation):
    """Delete all but the newest ``STORED_HISTORY_LIMIT`` messages of ``conversation``."""
    # Boundary id instead of a sliced subquery: MySQL rejects LIMIT inside IN (...).
    oldest_kept_id = list(
        conversation.messages.order_by("-id").values_list("id", flat=True)[
            STORED_HISTORY_LIMIT - 1 : STORED_HISTORY_LIMIT
        ]
    )
    if oldest_kept_id:
        conversation.messages.filter(id__lt=oldest_kept_id[0]).delete()
