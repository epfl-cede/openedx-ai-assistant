"""Persistent history, bounded appends, and generation-based reset."""

from dataclasses import dataclass
import time

from django.db import OperationalError, connection, transaction
from django.db.models import Max

from openedx_ai_assistant.models import Conversation, Message


HISTORY_LIMIT = 50
PROVIDER_HISTORY_LIMIT = 20
STORED_MESSAGE_LIMIT = 16000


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
    conversation = Conversation.objects.filter(
        user=user, course_key=course_key
    ).first()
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
            return _append_completion(
                user, course_key, generation, question, answer
            )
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
        Message.objects.bulk_create([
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
        ])
        expired = list(
            conversation.messages.order_by("-sequence")
            .values_list("id", flat=True)[HISTORY_LIMIT:]
        )
        if expired:
            Message.objects.filter(id__in=expired).delete()
        return True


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
