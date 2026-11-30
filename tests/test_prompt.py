"""Slice 12: system-prompt + public course-overview construction.

Observable behavior under test (SPEC section 2/4, plan section 6 row 12):

- ``conversations.chat`` builds the provider ``messages`` list as a
  ``system`` message carrying the configured ``context_text``, then (when
  ``include_course_overview`` is true and an overview is available) a second
  ``system`` message with a bounded public course overview (title,
  description, and chapter/subsection outline), then the stored history, then
  the new user question;
- the overview is sourced through the ``lms.py`` adapters
  ``get_course_overview_with_access`` (authorized ``CourseOverview``: title +
  description) and ``get_course`` (structure outline), both faked here;
- the prompt never contains the API key, provider URL, settings JSON, or
  other instructor-only/credential material, and never claims the assistant
  knows the last unit viewed or any per-unit learner position;
- an unavailable overview is optional enrichment and never blocks the request.

The provider is a fake that captures the messages handed to ``complete``; no
real OpenAI client, network, or edx-platform import is involved.
"""

from __future__ import annotations

import pytest
from opaque_keys.edx.keys import CourseKey

import openedx_ai_assistant.lms as lms
from openedx_ai_assistant.configuration import Configuration
from openedx_ai_assistant.conversations import chat

COURSE_ID = "course-v1:Test+Course+2024"
CONTEXT_TEXT = "You are a helpful teaching assistant. Provide concise, factual answers."
BASE_URL = "https://gateway.example.com/v1"
API_KEY = "sk-course-key-secret"


def _config(**overrides) -> Configuration:
    values = {
        "base_url": BASE_URL,
        "model_name": "provider-model-id",
        "api_key": API_KEY,
        "max_tokens": 500,
        "context_text": CONTEXT_TEXT,
        "include_course_overview": True,
    }
    values.update(overrides)
    return Configuration(**values)


class CapturingProvider:
    """Fake assistant provider that records the messages sent to ``complete``."""

    def __init__(self, reply="assistant reply"):
        self.reply = reply
        self.messages = None

    def moderate(self, text):
        return None

    def complete(self, messages):
        self.messages = messages
        return self.reply


class FakeOverview:
    """Fake ``CourseOverview`` returned by ``get_course_overview_with_access``."""

    display_name = "Introduction to Botany"
    short_description = "<p>Learn how plants work.</p>"


class FakeBlock:
    """Fake modulestore block with a display name and child blocks."""

    def __init__(self, name, children=()):
        self.display_name = name
        self.children = list(children)

    def get_children(self):
        return self.children


def _fake_course():
    """Course block with two chapters, each carrying one subsection."""
    return FakeBlock(
        "Introduction to Botany",
        [
            FakeBlock("Week 1", [FakeBlock("Lesson 1: Leaves")]),
            FakeBlock("Week 2", [FakeBlock("Lesson 2: Stems")]),
        ],
    )


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


def _fake_overview_adapters(monkeypatch, overview=FakeOverview(), course=None):
    monkeypatch.setattr(
        lms, "get_course_overview_with_access", lambda user, action, key: overview
    )
    monkeypatch.setattr(
        lms, "get_course", lambda key: course if course is not None else _fake_course()
    )


@pytest.mark.django_db(transaction=True)
def test_system_prompt_contains_context_text_and_public_overview(
    learner, course_key, monkeypatch
):
    _fake_overview_adapters(monkeypatch)
    # Seed one prior turn so the built payload includes history.
    chat(
        learner,
        course_key,
        "earlier question",
        provider=CapturingProvider("earlier reply"),
        configuration=_config(include_course_overview=False),
    )

    provider = CapturingProvider("assistant reply")
    answer = chat(
        learner,
        course_key,
        "Explain photosynthesis",
        provider=provider,
        configuration=_config(),
    )

    assert answer == "assistant reply"
    messages = provider.messages

    # First a system message with the teaching-assistant context_text.
    assert messages[0] == {"role": "system", "content": CONTEXT_TEXT}

    # A second system message carries the public course overview.
    system_texts = [m["content"] for m in messages if m["role"] == "system"]
    joined = "\n".join(system_texts)
    assert "General information about this course:" in joined
    assert "Course: Introduction to Botany" in joined
    assert "Description: Learn how plants work." in joined
    assert "Course structure:" in joined
    assert "- Week 1: Lesson 1: Leaves" in joined
    assert "- Week 2: Lesson 2: Stems" in joined

    # History sits between the system prompt and the new question, and the new
    # question is the final message.
    assert [m["role"] for m in messages] == [
        "system",
        "system",
        "user",
        "assistant",
        "user",
    ]
    assert [m["content"] for m in messages[2:]] == [
        "earlier question",
        "earlier reply",
        "Explain photosynthesis",
    ]

    # Only the three allowed roles ever appear.
    assert {m["role"] for m in messages} <= {"system", "user", "assistant"}


@pytest.mark.django_db(transaction=True)
def test_system_prompt_never_contains_credentials_or_settings_json(
    learner, course_key, monkeypatch
):
    _fake_overview_adapters(monkeypatch)

    provider = CapturingProvider("assistant reply")
    chat(
        learner,
        course_key,
        "Explain photosynthesis",
        provider=provider,
        configuration=_config(),
    )

    all_text = "\n".join(m["content"] for m in provider.messages)
    # Credentials / provider URL / configuration surface never leak into the
    # prompt, even though they are present on the Configuration.
    assert API_KEY not in all_text
    assert "sk-course-key" not in all_text
    assert BASE_URL not in all_text
    assert "other_course_settings" not in all_text
    assert '"ai_assistant"' not in all_text
    assert "model_name" not in all_text
    assert "max_tokens" not in all_text
    assert "your-openai-api-key-here" not in all_text

    # The prompt never claims to know the last unit viewed or any per-unit
    # learner position.
    lowered = all_text.lower()
    assert "currently viewing" not in lowered
    assert "last unit" not in lowered
    assert "course page" not in lowered


@pytest.mark.django_db(transaction=True)
def test_overview_is_omitted_when_disabled(learner, course_key, monkeypatch):
    overview_calls = []

    def fake_overview(user, action, key):
        overview_calls.append(key)
        return FakeOverview()

    monkeypatch.setattr(lms, "get_course_overview_with_access", fake_overview)
    monkeypatch.setattr(lms, "get_course", lambda key: _fake_course())

    provider = CapturingProvider("assistant reply")
    chat(
        learner,
        course_key,
        "Explain photosynthesis",
        provider=provider,
        configuration=_config(include_course_overview=False),
    )

    # The toggle must not even fetch the overview.
    assert overview_calls == []
    assert all(
        "General information about this course:" not in m["content"]
        for m in provider.messages
    )
    # The teaching-assistant system message is still present.
    assert provider.messages[0] == {"role": "system", "content": CONTEXT_TEXT}


@pytest.mark.django_db(transaction=True)
def test_overview_failure_is_optional_enrichment(learner, course_key, monkeypatch):
    def fail_overview(user, action, key):
        raise RuntimeError("modulestore unavailable")

    monkeypatch.setattr(lms, "get_course_overview_with_access", fail_overview)

    provider = CapturingProvider("assistant reply")
    answer = chat(
        learner,
        course_key,
        "Explain photosynthesis",
        provider=provider,
        configuration=_config(),
    )

    # The request still completes with just the teaching-assistant prompt.
    assert answer == "assistant reply"
    assert provider.messages == [
        {"role": "system", "content": CONTEXT_TEXT},
        {"role": "user", "content": "Explain photosynthesis"},
    ]
