"""Slice 7: ``conversations.history`` reads server-side conversation truth.

Observable behavior under test (SPEC section 2 / plan section 6 row 7):

- for a new conversation (no stored rows), ``history(user, course_key)``
  returns an empty list;
- for a conversation with stored messages, ``history`` returns them as
  ``{"role": ..., "content": ...}`` dicts in ascending ``seq`` order;
- the returned messages are scoped to exactly ``(user, course_key)``: another
  user's messages in the same course and the same user's messages in another
  course are never included.

The messages are inserted directly through the slice 6 models only to set up
the observable state; the behavior is asserted through the application
interface ``history`` (SPEC section 8 seam 3: verify via the interface, not
the model internals).
"""

from __future__ import annotations

import pytest
from opaque_keys.edx.keys import CourseKey

from openedx_ai_assistant.conversations import history
from openedx_ai_assistant.models import ConversationMessage

COURSE_ID = "course-v1:Test+Course+2024"
OTHER_COURSE_ID = "course-v1:Test+Other+2024"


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


def test_new_conversation_history_is_empty(learner, course_key):
    assert history(learner, course_key) == []


def test_history_returns_seq_ordered_messages_scoped_to_user_and_course(
    learner, other_learner, course_key, other_course_key
):
    ConversationMessage.objects.create(
        user=learner, course_key=course_key, seq=2, role="assistant", content="second"
    )
    ConversationMessage.objects.create(
        user=learner, course_key=course_key, seq=1, role="user", content="first"
    )
    # A different user in the same course must not leak into this history.
    ConversationMessage.objects.create(
        user=other_learner,
        course_key=course_key,
        seq=1,
        role="user",
        content="other user",
    )
    # The same user in a different course must not leak into this history.
    ConversationMessage.objects.create(
        user=learner,
        course_key=other_course_key,
        seq=1,
        role="user",
        content="other course",
    )

    assert history(learner, course_key) == [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "second"},
    ]
