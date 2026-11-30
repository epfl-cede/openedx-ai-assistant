"""Slice 13: SPEC section 4 limits enforced in ``conversations.py``.

Observable behavior under test (SPEC section 4 / plan section 6 row 13):

- question validation: 1..4000 characters after strip; blank and
  whitespace-only rejected; oversized rejected, never truncated;
- stored message size: assistant replies over 16000 characters are truncated
  deterministically before storage;
- stored history: the last 50 messages per ``(user, course_key)`` are kept,
  older rows are dropped;
- provider payload: system prompt, then the last 20 stored history messages,
  then the new question (only ``system``/``user``/``assistant`` roles);
- course-overview caps: 2500 characters, 30 chapters, 12 subsections/chapter.

The provider and the ``lms.py`` adapters are faked; every assertion is about
observable output (rejection errors, persisted history, the captured provider
payload), never implementation internals. Expected values are independent
literals, not imported from the implementation.
"""

from __future__ import annotations

import pytest
from opaque_keys.edx.keys import CourseKey

import openedx_ai_assistant.lms as lms
from openedx_ai_assistant.configuration import Configuration
from openedx_ai_assistant.conversations import InvalidQuestionError, chat, history
from openedx_ai_assistant.models import ConversationMessage

COURSE_ID = "course-v1:Test+Course+2024"
CONTEXT_TEXT = "You are a helpful teaching assistant."


def _config(**overrides) -> Configuration:
    values = {
        "base_url": "https://gateway.example.com/v1",
        "model_name": "provider-model-id",
        "api_key": "",
        "max_tokens": 500,
        "context_text": CONTEXT_TEXT,
        "include_course_overview": False,
    }
    values.update(overrides)
    return Configuration(**values)


class CapturingProvider:
    """Fake provider: records calls and captures the completion payload."""

    def __init__(self, reply="assistant reply"):
        self.reply = reply
        self.calls = []
        self.messages = None

    def moderate(self, text):
        self.calls.append(("moderate", text))
        return None

    def complete(self, messages):
        self.calls.append(("complete", messages))
        self.messages = messages
        return self.reply


class FakeOverview:
    """Fake ``CourseOverview`` returned by ``get_course_overview_with_access``."""

    def __init__(self, display_name="Course Title", short_description="Description"):
        self.display_name = display_name
        self.short_description = short_description


class FakeBlock:
    """Fake modulestore block with a display name and child blocks."""

    def __init__(self, name, children=()):
        self.display_name = name
        self.children = list(children)

    def get_children(self):
        return self.children


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


def _overview_body(messages):
    """Return the overview text of the overview ``system`` message, if any."""
    for message in messages:
        if message["role"] == "system" and message["content"].startswith(
            "General information about this course:\n"
        ):
            return message["content"][len("General information about this course:\n"):]
    return ""


# --- Question length and blank/whitespace rejection -------------------------


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("blank", ["", "   ", "\t\n "])
def test_blank_and_whitespace_only_questions_are_rejected(
    blank, learner, course_key
):
    provider = CapturingProvider()

    with pytest.raises(InvalidQuestionError):
        chat(learner, course_key, blank, provider=provider, configuration=_config())

    # Rejected before moderation/completion, and nothing is persisted.
    assert provider.calls == []
    assert history(learner, course_key) == []


@pytest.mark.django_db(transaction=True)
def test_question_over_4000_chars_is_rejected_never_truncated(
    learner, course_key
):
    provider = CapturingProvider()
    question = "x" * 4001

    with pytest.raises(InvalidQuestionError):
        chat(learner, course_key, question, provider=provider, configuration=_config())

    # Never truncated and forwarded: the provider is never called at all.
    assert provider.calls == []
    assert history(learner, course_key) == []


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("question", ["x", "x" * 4000])
def test_question_at_min_and_max_is_accepted_verbatim(
    question, learner, course_key
):
    provider = CapturingProvider("reply")

    answer = chat(
        learner, course_key, question, provider=provider, configuration=_config()
    )

    assert answer == "reply"
    assert history(learner, course_key) == [
        {"role": "user", "content": question},
        {"role": "assistant", "content": "reply"},
    ]


# --- Stored message size ----------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_assistant_reply_over_16000_chars_is_truncated_before_storage(
    learner, course_key
):
    full_reply = "x" * 16000 + "OVERFLOW"
    provider = CapturingProvider(full_reply)

    answer = chat(
        learner, course_key, "q", provider=provider, configuration=_config()
    )

    # The returned answer matches what is stored (deterministic prefix cut).
    assert answer == "x" * 16000
    stored = history(learner, course_key)
    assert stored[1]["content"] == "x" * 16000
    assert "OVERFLOW" not in stored[1]["content"]


@pytest.mark.django_db(transaction=True)
def test_assistant_reply_exactly_16000_chars_is_stored_verbatim(
    learner, course_key
):
    reply = "x" * 16000
    provider = CapturingProvider(reply)

    answer = chat(learner, course_key, "q", provider=provider, configuration=_config())

    assert answer == reply
    assert history(learner, course_key)[1]["content"] == reply


# --- Stored history ---------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_stored_history_keeps_only_last_50_messages(learner, course_key):
    # 26 turns would produce 52 messages; storage must keep only the last 50.
    for i in range(1, 27):
        chat(
            learner,
            course_key,
            f"q{i}",
            provider=CapturingProvider(f"a{i}"),
            configuration=_config(),
        )

    stored = history(learner, course_key)
    assert len(stored) == 50

    # The oldest turn (q1/a1) is dropped; turns 2..26 remain in order.
    expected = []
    for i in range(2, 27):
        expected.append({"role": "user", "content": f"q{i}"})
        expected.append({"role": "assistant", "content": f"a{i}"})
    assert stored == expected

    # The (user, course) row count never exceeds 50.
    assert (
        ConversationMessage.objects.filter(
            user=learner, course_key=course_key
        ).count()
        == 50
    )


# --- Provider payload -------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_provider_payload_uses_last_20_stored_messages_then_new_question(
    learner, course_key
):
    # 15 turns = 30 stored messages, all within the 50-message store bound.
    for i in range(1, 16):
        chat(
            learner,
            course_key,
            f"q{i}",
            provider=CapturingProvider(f"a{i}"),
            configuration=_config(),
        )

    provider = CapturingProvider("final answer")
    chat(
        learner,
        course_key,
        "new question",
        provider=provider,
        configuration=_config(),
    )

    # System prompt, then the last 20 stored messages (turns 6..15), then the
    # new question. Roles are only the three allowed roles.
    expected = [{"role": "system", "content": CONTEXT_TEXT}]
    for i in range(6, 16):
        expected.append({"role": "user", "content": f"q{i}"})
        expected.append({"role": "assistant", "content": f"a{i}"})
    expected.append({"role": "user", "content": "new question"})

    assert provider.messages == expected


# --- Course overview caps ---------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_overview_structure_capped_at_30_chapters_and_12_subsections(
    learner, course_key, monkeypatch
):
    # 40 chapters x 15 subsections; the helper must keep 30 chapters and no
    # more than 12 subsections per chapter. Names are kept tiny so the
    # structure fits inside the 2500-character cap and we observe the
    # chapter/subsection caps directly.
    chapters = [FakeBlock("c", [FakeBlock("s") for _ in range(15)]) for _ in range(40)]
    course = FakeBlock("Course", chapters)
    monkeypatch.setattr(
        lms,
        "get_course_overview_with_access",
        lambda user, action, key: FakeOverview(),
    )
    monkeypatch.setattr(lms, "get_course", lambda key: course)

    provider = CapturingProvider("answer")
    chat(
        learner,
        course_key,
        "q",
        provider=provider,
        configuration=_config(include_course_overview=True),
    )

    structure = _overview_body(provider.messages).split("Course structure:\n", 1)[1]
    chapter_lines = structure.splitlines()
    assert len(chapter_lines) == 30
    for line in chapter_lines:
        subsections = line.split(": ", 1)[1]
        assert subsections.count("; ") + 1 == 12


@pytest.mark.django_db(transaction=True)
def test_overview_text_capped_at_2500_chars(learner, course_key, monkeypatch):
    # Very long block names make the un-capped overview far exceed 2500 chars.
    long_name = "x" * 300
    chapters = [
        FakeBlock(long_name, [FakeBlock(long_name) for _ in range(12)])
        for _ in range(5)
    ]
    course = FakeBlock("Course", chapters)
    monkeypatch.setattr(
        lms,
        "get_course_overview_with_access",
        lambda user, action, key: FakeOverview(long_name, long_name),
    )
    monkeypatch.setattr(lms, "get_course", lambda key: course)

    provider = CapturingProvider("answer")
    chat(
        learner,
        course_key,
        "q",
        provider=provider,
        configuration=_config(include_course_overview=True),
    )

    overview = _overview_body(provider.messages)
    assert overview != ""
    assert len(overview) <= 2500
