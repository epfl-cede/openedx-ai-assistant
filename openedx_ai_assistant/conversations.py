"""Persistent history, bounded appends, and generation-based reset."""

import time
from dataclasses import dataclass

from django.db import OperationalError, connection, transaction
from django.db.models import Max

from openedx_ai_assistant import configuration, lms
from openedx_ai_assistant.models import Conversation, Message

HISTORY_LIMIT = 50
PROVIDER_HISTORY_LIMIT = 20
STORED_MESSAGE_LIMIT = 16000
QUESTION_LIMIT = 4000
COURSE_OVERVIEW_LIMIT = 2500
COURSE_OVERVIEW_CHAPTER_LIMIT = 30
COURSE_OVERVIEW_SUBSECTION_LIMIT = 12


@dataclass(frozen=True)
class ChatResult:
    """The successful pair produced by moderation and completion."""

    question: str
    answer: str


@dataclass(frozen=True)
class ConversationSnapshot:
    """The generation and server history captured before provider work."""

    generation: int
    history: tuple[dict[str, str], ...]


def _messages(conversation, limit):
    messages = conversation.messages.order_by("-sequence")[:limit]
    return [
        {"role": message.role, "content": message.content}
        for message in reversed(messages)
    ]


def get_history(user, course_key):
    """Return only this user's newest 50 messages in chronological order."""
    conversation = Conversation.objects.filter(user=user, course_key=course_key).first()
    if conversation is None:
        return []
    return _messages(conversation, HISTORY_LIMIT)


def start_conversation(user, course_key):
    """Capture a reset generation and recent server history for later work."""
    with transaction.atomic():
        conversation, _ = Conversation.objects.get_or_create(
            user=user, course_key=course_key
        )
        return ConversationSnapshot(
            generation=conversation.generation,
            history=tuple(_messages(conversation, PROVIDER_HISTORY_LIMIT)),
        )


def append_completion(user, course_key, generation, question, answer):
    """Append one pair unless reset advanced the captured generation."""
    attempts = 5 if connection.vendor == "sqlite" else 1
    for attempt in range(attempts):
        try:
            return _append_completion(user, course_key, generation, question, answer)
        except OperationalError as error:
            # SQLite's deferred transactions need a fresh snapshot after a writer.
            if (
                connection.vendor != "sqlite"
                or "database is locked" not in str(error)
                or attempt == attempts - 1
            ):
                raise
            time.sleep(0.01 * (attempt + 1))


def _append_completion(user, course_key, generation, question, answer):
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question must be nonblank text.")
    if len(question) > STORED_MESSAGE_LIMIT:
        raise ValueError("Stored question exceeds 16000 characters.")
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Assistant response must be nonblank text.")

    with transaction.atomic():
        conversation = (
            Conversation.objects.select_for_update()
            .filter(user=user, course_key=course_key)
            .first()
        )
        if conversation is None or conversation.generation != generation:
            return False
        next_sequence = (
            conversation.messages.aggregate(value=Max("sequence"))["value"] or 0
        ) + 1
        Message.objects.bulk_create(
            [
                Message(
                    conversation=conversation,
                    role="user",
                    content=question,
                    sequence=next_sequence,
                ),
                Message(
                    conversation=conversation,
                    role="assistant",
                    content=answer[:STORED_MESSAGE_LIMIT],
                    sequence=next_sequence + 1,
                ),
            ]
        )
        expired = list(
            conversation.messages.order_by("-sequence").values_list("id", flat=True)[
                HISTORY_LIMIT:
            ]
        )
        if expired:
            Message.objects.filter(id__in=expired).delete()
        return True


def _course_overview(course_key):
    """Build bounded, best-effort context from public course display data."""
    lines = []
    try:
        overview = lms.get_public_course_overview(course_key)
        name = getattr(overview, "display_name", "") or ""
        organization = getattr(overview, "display_org_with_default", "") or ""
        if name:
            lines.append(f"Course: {name}")
        if organization:
            lines.append(f"Organization: {organization}")
    except Exception:
        # Optional context must never prevent a learner's request.
        pass

    try:
        structure = lms.get_public_course_structure(course_key)
        structure_lines = []
        for chapter, subsections in structure[:COURSE_OVERVIEW_CHAPTER_LIMIT]:
            line = f"- {chapter}"
            if subsections:
                names = subsections[:COURSE_OVERVIEW_SUBSECTION_LIMIT]
                line += ": " + "; ".join(names)
            structure_lines.append(line)
        if structure_lines:
            lines.extend(["Course structure:", *structure_lines])
    except Exception:
        pass
    return "\n".join(lines)[:COURSE_OVERVIEW_LIMIT]


def _system_prompt(config, overview):
    if not overview:
        return config.context_text
    return f"{config.context_text}\nGeneral information about this course:\n{overview}"


def _openai_provider(config, overview):
    from openedx_ai_assistant.providers import OpenAIProvider

    return OpenAIProvider(config, overview=overview)


def ask(user, course_key, question, *, provider_factory=None):
    """Moderate and complete one question using only snapshotted server history."""
    if not isinstance(question, str):
        raise ValueError("Question must be text.")
    question = question.strip()
    if not 1 <= len(question) <= QUESTION_LIMIT:
        raise ValueError("Question must contain 1 to 4000 non-whitespace characters.")

    resolved = configuration.resolve_course_config(course_key)
    if resolved.status is not configuration.ConfigStatus.CONFIGURED:
        raise ValueError("AI Assistant is not configured for this course.")
    config = resolved.config
    overview = _course_overview(course_key) if config.include_course_overview else ""
    snapshot = start_conversation(user, course_key)
    messages = [
        {"role": "system", "content": _system_prompt(config, overview)},
        *snapshot.history,
        {"role": "user", "content": question},
    ]
    factory = provider_factory or _openai_provider
    provider = factory(config, overview)
    # This snapshot transaction has committed before either external operation.
    provider.moderate(question)
    answer = provider.complete(messages)
    persisted = append_completion(
        user, course_key, snapshot.generation, question, answer
    )
    if not persisted:
        return None
    return ChatResult(question=question, answer=answer[:STORED_MESSAGE_LIMIT])


def reset(user, course_key):
    """Delete only this conversation and invalidate older pending appends."""
    with transaction.atomic():
        conversation = (
            Conversation.objects.select_for_update()
            .filter(user=user, course_key=course_key)
            .first()
        )
        if conversation is None:
            return
        conversation.generation += 1
        conversation.save(update_fields=("generation", "updated_at"))
        conversation.messages.all().delete()
