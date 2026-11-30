"""Slice 10: ``conversations.chat`` provider-failure path.

Observable behavior under test (SPEC section 2/4/10, plan section 6 row 10):

- a provider/SDK failure surfaces as the package-owned stable ``ProviderError``
  with a fixed, learner-safe message (no exception classes, raw bodies, or
  stack traces);
- the failure persists **nothing**: history is unchanged (no fabricated
  assistant message, no orphaned user message), so the question remains
  repeatable;
- the slice 9 happy path stays green.
"""

from __future__ import annotations

import pytest
from opaque_keys.edx.keys import CourseKey

from openedx_ai_assistant.configuration import Configuration
from openedx_ai_assistant.conversations import chat, history
from openedx_ai_assistant.providers import (
    PROVIDER_ERROR_MESSAGE,
    ProviderError,
)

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


class WorkingProvider:
    """Fake provider that succeeds with a fixed reply."""

    def __init__(self, reply):
        self.reply = reply

    def moderate(self, text):
        return None

    def complete(self, messages):
        return self.reply


class FailingProvider:
    """Fake provider that raises an arbitrary external failure."""

    def __init__(self, exc):
        self.exc = exc

    def moderate(self, text):
        return None

    def complete(self, messages):
        raise self.exc


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


@pytest.mark.django_db(transaction=True)
def test_chat_provider_failure_raises_stable_safe_error(learner, course_key):
    provider = FailingProvider(
        RuntimeError("gateway 500: <html>internal body</html>")
    )

    with pytest.raises(ProviderError) as exc_info:
        chat(learner, course_key, "hello", provider=provider, configuration=_config())

    assert str(exc_info.value) == PROVIDER_ERROR_MESSAGE
    # The stable boundary must never leak the raw class/message/body.
    assert "500" not in str(exc_info.value)
    assert "RuntimeError" not in str(exc_info.value)
    assert "internal body" not in str(exc_info.value)
    assert exc_info.value.__cause__ is None


@pytest.mark.django_db(transaction=True)
def test_chat_provider_failure_persists_nothing_and_question_is_repeatable(
    learner, course_key
):
    chat(
        learner,
        course_key,
        "prior question",
        provider=WorkingProvider("prior reply"),
        configuration=_config(),
    )
    before = history(learner, course_key)

    with pytest.raises(ProviderError):
        chat(
            learner,
            course_key,
            "repeatable question",
            provider=FailingProvider(RuntimeError("boom")),
            configuration=_config(),
        )

    # Nothing changed: no fabricated assistant message and no orphaned user
    # message from the failed attempt.
    assert history(learner, course_key) == before

    # The failed question is still askable and persists exactly one new turn.
    answer = chat(
        learner,
        course_key,
        "repeatable question",
        provider=WorkingProvider("repeatable reply"),
        configuration=_config(),
    )
    assert answer == "repeatable reply"
    assert history(learner, course_key) == [
        {"role": "user", "content": "prior question"},
        {"role": "assistant", "content": "prior reply"},
        {"role": "user", "content": "repeatable question"},
        {"role": "assistant", "content": "repeatable reply"},
    ]
