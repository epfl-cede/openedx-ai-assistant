"""Slice 9: ``conversations.chat`` happy path with a fake provider.

Observable behavior under test (SPEC section 2/6 / plan section 6 row 9):

- ``chat(user, course_key, question, provider=...)`` runs moderation **before**
  completion, and makes both provider calls **outside** any open database
  transaction;
- on success it persists exactly the new user message and the new assistant
  message for ``(user, course_key)`` — no extras, no drops — with strictly
  increasing ``seq``;
- it returns the assistant reply text.

A fake provider records the call order and the in-transaction state at call
time; no real OpenAI client or network is involved (SPEC section 8 seam 3).
"""

from __future__ import annotations

import pytest
from django.db import connection
from opaque_keys.edx.keys import CourseKey

from openedx_ai_assistant.configuration import Configuration
from openedx_ai_assistant.conversations import chat
from openedx_ai_assistant.models import Conversation, ConversationMessage

COURSE_ID = "course-v1:Test+Course+2024"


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
    """Fake assistant provider: records call order + transaction state."""

    def __init__(self, reply="assistant reply"):
        self.reply = reply
        self.calls = []

    def moderate(self, text):
        self.calls.append(("moderate", text, connection.in_atomic_block))
        return None

    def complete(self, messages):
        self.calls.append(("complete", messages, connection.in_atomic_block))
        return self.reply


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


@pytest.mark.django_db(transaction=True)
def test_chat_moderates_before_completion_outside_transaction(
    learner, course_key
):
    provider = RecordingProvider(reply="assistant reply")

    answer = chat(
        learner, course_key, "hello", provider=provider, configuration=_config()
    )

    assert [call[0] for call in provider.calls] == ["moderate", "complete"]
    assert provider.calls[0][1] == "hello"
    # Both provider calls must happen outside any open DB transaction
    # (the commit-phase lock below must never span the provider call).
    assert [call[2] for call in provider.calls] == [False, False]
    assert answer == "assistant reply"


def test_chat_persists_exactly_user_and_assistant_messages_in_sequence(
    learner, course_key
):
    provider = RecordingProvider(reply="assistant reply")

    answer = chat(
        learner,
        course_key,
        "user question",
        provider=provider,
        configuration=_config(),
    )

    assert answer == "assistant reply"

    messages = list(
        ConversationMessage.objects.filter(
            user=learner, course_key=course_key
        ).order_by("seq")
    )
    assert [(message.role, message.content) for message in messages] == [
        ("user", "user question"),
        ("assistant", "assistant reply"),
    ]

    seqs = [message.seq for message in messages]
    assert seqs == sorted(seqs)
    assert len(seqs) == len(set(seqs))

    conversation = Conversation.objects.get(user=learner, course_key=course_key)
    assert conversation.next_seq == 3


def test_chat_sequences_are_strictly_increasing_across_turns(
    learner, course_key
):
    first = RecordingProvider(reply="first reply")
    second = RecordingProvider(reply="second reply")

    chat(
        learner,
        course_key,
        "first question",
        provider=first,
        configuration=_config(),
    )
    chat(
        learner,
        course_key,
        "second question",
        provider=second,
        configuration=_config(),
    )

    messages = list(
        ConversationMessage.objects.filter(
            user=learner, course_key=course_key
        ).order_by("seq")
    )
    assert [message.seq for message in messages] == [1, 2, 3, 4]
    assert [message.content for message in messages] == [
        "first question",
        "first reply",
        "second question",
        "second reply",
    ]
