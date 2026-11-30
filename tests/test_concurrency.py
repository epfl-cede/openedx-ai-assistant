"""Slice 14: concurrent ``chat`` requests persist without losing updates.

Observable behavior under test (SPEC section 6 / plan section 6 row 14):

- two concurrent ``chat`` requests for the same ``(user, course_key)`` both
  persist their user **and** assistant messages — four rows total, no lost
  update;
- sequence numbers are strictly increasing with no duplicates (the
  ``(user, course_key, seq)`` unique invariant holds);
- the provider call observes no open database transaction (no lock is held
  across the network call).

A ``threading.Barrier`` and a slow fake provider force both requests to be
inside the provider call at the same time, then release together into the
commit phase, which is the real race the two-phase strategy (plan section
4.3) must serialize without dropping a reply.
"""

from __future__ import annotations

import threading

import pytest
from django.db import connection
from opaque_keys.edx.keys import CourseKey

from openedx_ai_assistant.configuration import Configuration
from openedx_ai_assistant.conversations import chat
from openedx_ai_assistant.models import ConversationMessage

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


class SlowBarrierProvider:
    """Fake provider: blocks ``complete`` until every worker has arrived."""

    def __init__(self, barrier, reply):
        self.barrier = barrier
        self.reply = reply
        self.moderate_in_atomic = None
        self.complete_in_atomic = None

    def moderate(self, text):
        self.moderate_in_atomic = connection.in_atomic_block
        return None

    def complete(self, messages):
        self.complete_in_atomic = connection.in_atomic_block
        self.barrier.wait(timeout=20)
        return self.reply


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


@pytest.mark.django_db(transaction=True)
def test_two_concurrent_chats_persist_all_messages_with_unique_seq(
    learner, course_key
):
    barrier = threading.Barrier(2)
    providers = [
        SlowBarrierProvider(barrier, "first reply"),
        SlowBarrierProvider(barrier, "second reply"),
    ]
    errors = []
    answers = {}

    def run(index):
        try:
            answers[index] = chat(
                learner,
                course_key,
                f"question {index}",
                provider=providers[index],
                configuration=_config(),
            )
        except Exception as exc:  # pragma: no cover - captured and asserted
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(index,)) for index in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert errors == []
    assert answers == {0: "first reply", 1: "second reply"}

    # Both provider calls happened outside any open DB transaction: no lock
    # is held across moderation or completion.
    for provider in providers:
        assert provider.moderate_in_atomic is False
        assert provider.complete_in_atomic is False

    messages = list(
        ConversationMessage.objects.filter(
            user=learner, course_key=course_key
        ).order_by("seq")
    )
    assert len(messages) == 4

    roles = [message.role for message in messages]
    assert roles.count("user") == 2
    assert roles.count("assistant") == 2

    seqs = [message.seq for message in messages]
    assert seqs == [1, 2, 3, 4]
    assert len(set(seqs)) == 4

    contents = {message.content for message in messages}
    assert {"first reply", "second reply"} <= contents
