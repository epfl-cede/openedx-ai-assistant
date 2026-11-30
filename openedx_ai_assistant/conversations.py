"""Conversation application interface.

The package-owned HTTP views call into this module; it owns persistence,
limits, prompt construction, and provider orchestration. It reads only from
the package's own models (server truth) and never imports edx-platform.

``history`` returns the stored messages for ``(user, course_key)`` in
ascending ``seq`` order as plain dicts. ``chat`` runs one assistant turn
(moderation before completion) and, on success, persists exactly the new user
and assistant messages via the two-phase commit strategy (plan section 4.3).
The provider call always happens outside any database transaction; the
per-conversation head lock is acquired only inside the short commit phase
after the provider has returned.
"""

from django.db import IntegrityError, transaction

from openedx_ai_assistant.models import Conversation, ConversationMessage
from openedx_ai_assistant.providers import to_provider_error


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


def chat(user, course_key, question, provider=None):
    """Run one assistant turn and persist exactly the user+assistant messages.

    The provider (injected by the HTTP view, faked in tests) is called with
    moderation first and completion second, both **outside** any database
    transaction. Only after a successful provider call do we enter the short
    commit phase that assigns the next sequence numbers under the
    per-conversation head lock (plan section 4.3). On any provider failure we
    collapse it to the package-owned stable :class:`ProviderError` and persist
    nothing; moderation-flagged input propagates as
    :class:`FlaggedInputError` (blocked: no completion, nothing persisted).
    Either way the question remains repeatable.
    """
    # Provider phase (no transaction open): moderation before completion.
    try:
        provider.moderate(question)
        assistant_text = provider.complete(
            [{"role": "user", "content": question}]
        )
    except Exception as exc:  # noqa: BLE001 - provider boundary, persist nothing
        raise to_provider_error(exc) from None

    # Commit phase: short atomic block that locks the head and appends two
    # strictly-increasing rows. Never spans the provider call.
    _append_turn(user, course_key, question, assistant_text)
    return assistant_text


def _append_turn(user, course_key, question, assistant_text):
    """Append one user+assistant turn under the commit-phase head lock.

    ``get_or_create`` resolves the first-write race on the unique
    ``(user, course_key)`` head row; a single ``IntegrityError`` retry re-runs
    the ``select_for_update`` acquisition once the row exists. Sequence
    assignment happens only here, inside the locked atomic block, so the
    ``(user, course_key, seq)`` unique index is the lost-update invariant.
    """
    for _attempt in range(2):
        try:
            with transaction.atomic():
                conversation, _created = (
                    Conversation.objects.select_for_update().get_or_create(
                        user=user, course_key=course_key
                    )
                )
                seq = conversation.next_seq
                ConversationMessage.objects.create(
                    user=user,
                    course_key=course_key,
                    seq=seq,
                    role=ConversationMessage.ROLE_USER,
                    content=question,
                )
                ConversationMessage.objects.create(
                    user=user,
                    course_key=course_key,
                    seq=seq + 1,
                    role=ConversationMessage.ROLE_ASSISTANT,
                    content=assistant_text,
                )
                conversation.next_seq = seq + 2
                conversation.save(update_fields=["next_seq"])
            return
        except IntegrityError:
            # Unique head-row race on first write; retry once.
            continue
    raise RuntimeError("could not persist the conversation turn")
