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

The provider payload is built here too: a teaching-assistant ``system``
message (from the validated ``Configuration``), an optional public course
overview ``system`` message (title, description, and chapter/subsection
outline, sourced through the ``lms.py`` adapters), the stored history, then
the new user question. Only the roles ``system``/``user``/``assistant`` ever
appear, and the prompt never contains credentials, provider URLs, settings
JSON, or per-unit learner position.
"""

import re

from django.db import IntegrityError, transaction

from openedx_ai_assistant import lms
from openedx_ai_assistant.models import Conversation, ConversationMessage
from openedx_ai_assistant.providers import to_provider_error

# Public course-overview bounds (SPEC section 4 / plan section 4.2). These
# constants are owned by this package and ported from the behavioral
# reference, never imported from an upstream dependency.
COURSE_OVERVIEW_MAX_CHARS = 2500
COURSE_OVERVIEW_MAX_CHAPTERS = 30
COURSE_OVERVIEW_MAX_SUBSECTIONS = 12
COURSE_OVERVIEW_TITLE_CHARS = 200
COURSE_OVERVIEW_DESCRIPTION_CHARS = 500
COURSE_OVERVIEW_BLOCK_NAME_CHARS = 120
COURSE_OVERVIEW_SYSTEM_PREFIX = "General information about this course:\n"

# SPEC section 4 question bounds (measured after strip).
QUESTION_MIN_LENGTH = 1
QUESTION_MAX_LENGTH = 4000
INVALID_QUESTION_MESSAGE = (
    "Please enter a question between 1 and 4000 characters."
)

# SPEC section 4 stored/provider bounds.
STORED_MESSAGE_MAX_LENGTH = 16000
STORED_HISTORY_MAX_MESSAGES = 50
PROVIDER_HISTORY_MAX_MESSAGES = 20


class InvalidQuestionError(Exception):
    """A question is blank, whitespace-only, or longer than 4000 characters.

    The question is rejected before moderation/completion and before any
    persistence; it is never truncated or coerced (SPEC section 4).
    """

    def __init__(self, message=INVALID_QUESTION_MESSAGE):
        super().__init__(message)
        self.message = message


def validate_question(question):
    """Return the stripped question, or raise :class:`InvalidQuestionError`.

    Length is measured after strip; blank and whitespace-only input is
    rejected as too short and oversized input is rejected as too long, never
    truncated.
    """
    if not isinstance(question, str):
        raise InvalidQuestionError()
    stripped = question.strip()
    if not QUESTION_MIN_LENGTH <= len(stripped) <= QUESTION_MAX_LENGTH:
        raise InvalidQuestionError()
    return stripped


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


def reset(user, course_key):
    """Clear the stored conversation for ``(user, course_key)``.

    Deletes every message for exactly that user and course, then deletes the
    per-conversation head row so the next ``chat`` starts a fresh conversation
    at ``seq`` 1 (SPEC section 2 / plan section 6 row 17). No other user or
    course is touched, and cleared rows are never resurrected: a later
    ``history`` call simply returns an empty list.
    """
    with transaction.atomic():
        ConversationMessage.objects.filter(
            user=user, course_key=course_key
        ).delete()
        Conversation.objects.filter(user=user, course_key=course_key).delete()


def chat(user, course_key, question, provider=None, configuration=None):
    """Run one assistant turn and persist exactly the user+assistant messages.

    ``configuration`` is the validated :class:`Configuration` value object
    resolved by the HTTP view; it supplies the system-prompt ``context_text``
    and the ``include_course_overview`` toggle used to build the provider
    payload.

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
    if configuration is None:
        raise TypeError(
            "chat() requires a validated Configuration for prompt construction"
        )

    question = validate_question(question)

    messages = _build_messages(user, course_key, question, configuration)

    # Provider phase (no transaction open): moderation before completion.
    try:
        provider.moderate(question)
        assistant_text = provider.complete(messages)
    except Exception as exc:  # noqa: BLE001 - provider boundary, persist nothing
        raise to_provider_error(exc) from None

    # Truncate the assistant reply deterministically before storage (SPEC
    # section 4). The user question is already bounded by validate_question.
    assistant_text = assistant_text[:STORED_MESSAGE_MAX_LENGTH]

    # Commit phase: short atomic block that locks the head and appends two
    # strictly-increasing rows. Never spans the provider call.
    _append_turn(user, course_key, question, assistant_text)
    return assistant_text


def _build_messages(user, course_key, question, configuration):
    """Build the provider payload: system prompt, optional overview, history.

    Order (SPEC section 4): the teaching-assistant ``system`` message, an
    optional public course-overview ``system`` message, the stored history,
    then the new user question. Only ``system``/``user``/``assistant`` roles
    are produced.
    """
    messages = [{"role": "system", "content": configuration.context_text}]

    if configuration.include_course_overview:
        overview = _course_overview_text(user, course_key)
        if overview:
            messages.append(
                {"role": "system", "content": COURSE_OVERVIEW_SYSTEM_PREFIX + overview}
            )

    messages.extend(history(user, course_key)[-PROVIDER_HISTORY_MAX_MESSAGES:])
    messages.append({"role": "user", "content": question})
    return messages


def _course_overview_text(user, course_key):
    """Return bounded public course overview text, or ``""`` when unavailable.

    Title and description come from the authorized ``CourseOverview`` returned
    by ``lms.get_course_overview_with_access``; the chapter/subsection outline
    is ported from the reference ``_course_structure`` using ``lms.get_course``
    (both ``lms.py`` adapters). The overview is optional enrichment: any
    failure simply omits it and never blocks a chat request.
    """
    try:
        overview = lms.get_course_overview_with_access(user, "load", course_key)
    except Exception:  # noqa: BLE001 - optional enrichment, never block a request
        return ""
    if overview is None:
        return ""

    lines = []
    title = _clean_text(
        getattr(overview, "display_name", "") or "", COURSE_OVERVIEW_TITLE_CHARS
    )
    if title:
        lines.append(f"Course: {title}")

    description = _clean_text(
        getattr(overview, "short_description", "") or "",
        COURSE_OVERVIEW_DESCRIPTION_CHARS,
    )
    if description:
        lines.append(f"Description: {description}")

    structure = _course_structure_text(course_key)
    if structure:
        lines.append(structure)

    return "\n".join(lines)[:COURSE_OVERVIEW_MAX_CHARS]


def _course_structure_text(course_key):
    """Render the public chapter/subsection outline, or ``""`` if unavailable.

    Port of the reference ``_course_structure``: each chapter's cleaned
    display name followed by its subsection titles, capped at
    ``COURSE_OVERVIEW_MAX_CHAPTERS`` chapters and
    ``COURSE_OVERVIEW_MAX_SUBSECTIONS`` subsections per chapter.
    """
    try:
        course = lms.get_course(course_key)
    except Exception:  # noqa: BLE001 - optional enrichment
        return ""
    if course is None:
        return ""

    structure = []
    try:
        for chapter in course.get_children():
            chapter_name = _clean_text(
                getattr(chapter, "display_name", "") or "",
                COURSE_OVERVIEW_BLOCK_NAME_CHARS,
            )
            if not chapter_name:
                continue
            subsections = []
            try:
                for sequential in chapter.get_children():
                    subsection_name = _clean_text(
                        getattr(sequential, "display_name", "") or "",
                        COURSE_OVERVIEW_BLOCK_NAME_CHARS,
                    )
                    if subsection_name:
                        subsections.append(subsection_name)
                    if len(subsections) >= COURSE_OVERVIEW_MAX_SUBSECTIONS:
                        break
            except Exception:  # noqa: BLE001 - a broken child is omitted
                pass
            line = f"- {chapter_name}"
            if subsections:
                line += ": " + "; ".join(subsections)
            structure.append(line)
            if len(structure) >= COURSE_OVERVIEW_MAX_CHAPTERS:
                break
    except Exception:  # noqa: BLE001 - a broken outline is omitted
        pass

    return "Course structure:\n" + "\n".join(structure) if structure else ""


def _clean_text(text, limit):
    """Strip tags, squash whitespace, close punctuation gaps, and cap length.

    Port of the reference ``_clean_html`` so course-authored HTML (titles,
    descriptions, block names) never reaches the provider as markup.
    """
    text = re.sub(
        r"<(script|style)[^>]*>.*?</\1>", " ", text or "", flags=re.S | re.I
    )
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,.!?;:])", r"\1", text)
    return text[:limit]


def _append_turn(user, course_key, question, assistant_text):
    """Append one user+assistant turn under the commit-phase head lock.

    Recreated head rows default to ``next_seq=1`` after a reset; the locked
    ``get_or_create`` below therefore starts a fresh conversation at ``seq`` 1.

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
                _trim_history(user, course_key)
            return
        except IntegrityError:
            # Unique head-row race on first write; retry once.
            continue
    raise RuntimeError("could not persist the conversation turn")


def _trim_history(user, course_key):
    """Drop all but the last ``STORED_HISTORY_MAX_MESSAGES`` stored messages.

    Called inside the commit-phase lock right after a successful turn, so the
    storage invariant (a ``(user, course_key)`` never exceeds 50 rows) holds
    even under serialized concurrent appends.
    """
    keep = list(
        ConversationMessage.objects.filter(user=user, course_key=course_key)
        .order_by("-seq")
        .values_list("seq", flat=True)[:STORED_HISTORY_MAX_MESSAGES]
    )
    ConversationMessage.objects.filter(
        user=user, course_key=course_key
    ).exclude(seq__in=keep).delete()
