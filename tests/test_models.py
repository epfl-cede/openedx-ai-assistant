"""Slice 6: ``Conversation``/``ConversationMessage`` persistence models.

Observable behavior under test (SPEC section 6 / plan section 4.1):

- ``Conversation`` has the per-``(user, course_key)`` head fields, the
  course-key field, the default ``next_seq``, an ``updated_at`` timestamp, and
  a ``unique_together (user, course_key)`` constraint.
- ``ConversationMessage`` has the indexed user FK, course-key field, sequence,
  role choices, bounded text ``content``, ``created`` timestamp, a
  ``unique_together (user, course_key, seq)`` constraint, and a composite
  ``(user, course_key, seq)`` index.
- The committed ``0001_initial`` migration matches the models exactly
  (``makemigrations --check`` reports no drift).

No API key or configuration secret is a model field.
"""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, models
from opaque_keys.edx.django.models import CourseKeyField
from opaque_keys.edx.keys import CourseKey

from openedx_ai_assistant.models import Conversation, ConversationMessage

COURSE_ID = "course-v1:Test+Course+2024"


# --- model definition (no database access) ---------------------------------


def test_conversation_fields_and_constraints():
    user_field = Conversation._meta.get_field("user")
    assert user_field.remote_field.model == get_user_model()
    assert user_field.remote_field.on_delete == models.CASCADE

    course_key_field = Conversation._meta.get_field("course_key")
    assert isinstance(course_key_field, CourseKeyField)
    # Regression: edx-opaque-keys==3.0.0 (pinned by edx-platform ulmo) has no
    # default max_length, so an unset max_length raises Django's fields.E120
    # system check on MySQL (Docker build failure). The committed 0001_initial
    # migration already declares max_length=255; the model must match it.
    assert course_key_field.max_length == 255

    next_seq_field = Conversation._meta.get_field("next_seq")
    assert isinstance(next_seq_field, models.PositiveBigIntegerField)
    assert next_seq_field.default == 1

    updated_at_field = Conversation._meta.get_field("updated_at")
    assert isinstance(updated_at_field, models.DateTimeField)
    assert updated_at_field.auto_now is True

    assert Conversation._meta.unique_together == (("user", "course_key"),)


def test_conversation_message_fields_and_constraints():
    user_field = ConversationMessage._meta.get_field("user")
    assert user_field.remote_field.model == get_user_model()
    assert user_field.db_index is True

    course_key_field = ConversationMessage._meta.get_field("course_key")
    assert isinstance(course_key_field, CourseKeyField)
    assert course_key_field.max_length == 255

    seq_field = ConversationMessage._meta.get_field("seq")
    assert isinstance(seq_field, models.PositiveBigIntegerField)

    role_field = ConversationMessage._meta.get_field("role")
    assert role_field.choices == list(ConversationMessage.ROLE_CHOICES)

    content_field = ConversationMessage._meta.get_field("content")
    assert isinstance(content_field, models.TextField)

    created_field = ConversationMessage._meta.get_field("created")
    assert isinstance(created_field, models.DateTimeField)
    assert created_field.auto_now_add is True

    assert ConversationMessage._meta.unique_together == (
        ("user", "course_key", "seq"),
    )

    composite_indexes = [
        index
        for index in ConversationMessage._meta.indexes
        if index.fields == ["user", "course_key", "seq"]
    ]
    assert composite_indexes, "expected a composite (user, course_key, seq) index"


def test_no_secret_fields():
    field_names = {field.name for field in Conversation._meta.fields}
    field_names.update(field.name for field in ConversationMessage._meta.fields)
    for secret_name in ("api_key", "base_url", "model_name", "settings"):
        assert secret_name not in field_names


# --- persistence behavior (database access) ---------------------------------


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


def test_roundtrip_conversation_and_message(learner, course_key):
    conversation = Conversation.objects.create(user=learner, course_key=course_key)
    assert conversation.next_seq == 1
    assert conversation.updated_at is not None

    reloaded = Conversation.objects.get(user=learner, course_key=course_key)
    assert reloaded.course_key == course_key
    assert reloaded.next_seq == 1

    message = ConversationMessage.objects.create(
        user=learner,
        course_key=course_key,
        seq=1,
        role="user",
        content="hello",
    )
    assert message.role == "user"
    assert message.content == "hello"
    assert message.created is not None

    reloaded_message = ConversationMessage.objects.get(
        user=learner, course_key=course_key, seq=1
    )
    assert reloaded_message.role == "user"
    assert reloaded_message.content == "hello"


def test_conversation_unique_user_and_course(learner, course_key):
    Conversation.objects.create(user=learner, course_key=course_key)
    with pytest.raises(IntegrityError):
        Conversation.objects.create(user=learner, course_key=course_key)


def test_message_unique_user_course_and_seq(learner, course_key):
    Conversation.objects.create(user=learner, course_key=course_key)
    ConversationMessage.objects.create(
        user=learner, course_key=course_key, seq=1, role="user", content="first"
    )
    with pytest.raises(IntegrityError):
        ConversationMessage.objects.create(
            user=learner,
            course_key=course_key,
            seq=1,
            role="assistant",
            content="duplicate sequence",
        )


# --- migration determinism --------------------------------------------------


def test_makemigrations_check_reports_no_drift(db, capsys):
    """The committed migration must match the models (deterministic additive)."""
    try:
        call_command(
            "makemigrations",
            "openedx_ai_assistant",
            check=True,
            dry_run=True,
            verbosity=1,
        )
    except SystemExit as exc:
        captured = capsys.readouterr()
        pytest.fail(
            "makemigrations --check reported migration drift "
            f"(exit {exc.code}):\n{captured.out}{captured.err}"
        )
