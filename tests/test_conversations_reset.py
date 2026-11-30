"""Slice 17: ``conversations.reset`` clears one conversation server-side.

Observable behavior under test (SPEC section 2 / section 8 seam 3 / plan
section 6 row 17):

- ``reset(user, course_key)`` deletes every stored message for exactly
  ``(user, course_key)`` and removes/resets the per-conversation head row so a
  fresh conversation starts again at ``seq`` 1;
- the reset is scoped strictly to ``(user, course_key)``: another user's
  messages in the same course and the same user's messages in another course
  are never touched;
- after reset, a subsequent ``chat`` persists its first turn at ``seq`` 1 and 2
  (no resurrection of previously cleared rows and no sequence reuse from the
  old head).

Rows are inserted through the slice 6 models only to set up the server state;
the reset behavior is asserted through the public ``reset``/``history``/``chat``
interfaces plus the documented head-row invariant.
"""

from __future__ import annotations

import pytest
from opaque_keys.edx.keys import CourseKey

from openedx_ai_assistant.configuration import Configuration
from openedx_ai_assistant.conversations import chat, history, reset
from openedx_ai_assistant.models import Conversation, ConversationMessage

COURSE_ID = "course-v1:Test+Course+2024"
OTHER_COURSE_ID = "course-v1:Test+Other+2024"


def _config():
    return Configuration(
        base_url="https://gateway.example.com/v1",
        model_name="provider-model-id",
        api_key="",
        max_tokens=500,
        context_text="You are a helpful teaching assistant.",
        include_course_overview=False,
    )


class RecordingProvider:
    """Fake assistant provider returning a fixed assistant reply."""

    def __init__(self, reply="assistant reply"):
        self.reply = reply

    def moderate(self, text):
        return None

    def complete(self, messages):
        return self.reply


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def other_learner(db, django_user_model):
    return django_user_model.objects.create_user(username="other-learner")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


@pytest.fixture
def other_course_key():
    return CourseKey.from_string(OTHER_COURSE_ID)


def _seed_turn(user, course_key, seq, question, answer):
    ConversationMessage.objects.create(
        user=user, course_key=course_key, seq=seq, role="user", content=question
    )
    ConversationMessage.objects.create(
        user=user,
        course_key=course_key,
        seq=seq + 1,
        role="assistant",
        content=answer,
    )


def test_reset_clears_messages_and_deletes_head(learner, course_key):
    Conversation.objects.create(user=learner, course_key=course_key, next_seq=7)
    _seed_turn(learner, course_key, 5, "old question", "old answer")

    reset(learner, course_key)

    assert history(learner, course_key) == []
    assert not Conversation.objects.filter(
        user=learner, course_key=course_key
    ).exists()


def test_reset_scoped_strictly_to_user_and_course(
    learner, other_learner, course_key, other_course_key
):
    Conversation.objects.create(user=learner, course_key=course_key, next_seq=3)
    _seed_turn(learner, course_key, 1, "learner course A", "learner course A reply")
    _seed_turn(
        other_learner,
        course_key,
        1,
        "other learner course A",
        "other learner course A reply",
    )
    _seed_turn(
        learner, other_course_key, 1, "learner course B", "learner course B reply"
    )

    reset(learner, course_key)

    assert history(learner, course_key) == []
    assert history(other_learner, course_key) == [
        {"role": "user", "content": "other learner course A"},
        {"role": "assistant", "content": "other learner course A reply"},
    ]
    assert history(learner, other_course_key) == [
        {"role": "user", "content": "learner course B"},
        {"role": "assistant", "content": "learner course B reply"},
    ]


def test_reset_fresh_chat_starts_at_seq_1(learner, course_key):
    Conversation.objects.create(user=learner, course_key=course_key, next_seq=9)
    _seed_turn(learner, course_key, 7, "stale question", "stale answer")

    reset(learner, course_key)
    answer = chat(
        learner,
        course_key,
        "new question",
        provider=RecordingProvider(reply="new answer"),
        configuration=_config(),
    )

    assert answer == "new answer"
    messages = list(
        ConversationMessage.objects.filter(
            user=learner, course_key=course_key
        ).order_by("seq")
    )
    assert [message.seq for message in messages] == [1, 2]
    assert [(message.role, message.content) for message in messages] == [
        ("user", "new question"),
        ("assistant", "new answer"),
    ]
