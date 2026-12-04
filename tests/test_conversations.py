"""Persistent history, reset, and moderated multi-turn ask behavior."""

import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection

from openedx_ai_assistant import conversations, lms

COURSE_A = "course-v1:Example+One+2026"
COURSE_B = "course-v1:Example+Two+2026"


@pytest.fixture(autouse=True)
def empty_database():
    get_user_model().objects.all().delete()
    yield
    get_user_model().objects.all().delete()


@pytest.fixture
def learner():
    return get_user_model().objects.create_user(username="learner")


@pytest.fixture
def other_learner():
    return get_user_model().objects.create_user(username="other-learner")


@pytest.fixture
def configured_course(monkeypatch):
    course = SimpleNamespace(
        other_course_settings={
            "ai_assistant": {
                "base_url": "https://gateway.example.com/v1",
                "model_name": "provider-model",
                "context_text": "Teach this course accurately.",
            }
        }
    )
    monkeypatch.setattr(lms, "get_course_block", lambda course_key: course)
    monkeypatch.setattr(
        lms,
        "get_public_course_overview",
        lambda course_key: SimpleNamespace(
            display_name="Responsible Computing",
            display_org_with_default="Example University",
        ),
    )
    return course


class FakeProvider:
    """Observable provider boundary; it never performs network I/O."""

    def __init__(self, calls, answer="provider answer", failure=None):
        self.calls = calls
        self.answer = answer
        self.failure = failure

    def moderate(self, question):
        self.calls.append(("moderate", question))
        if self.failure:
            raise self.failure

    def complete(self, messages):
        self.calls.append(("complete", messages))
        return self.answer


def test_history_is_scoped_and_reset_wins_over_late_completion(learner, other_learner):
    late_request = conversations.start_conversation(learner, COURSE_A)
    conversations.append_completion(
        learner, COURSE_A, late_request.generation, "mine", "first answer"
    )
    other_user_request = conversations.start_conversation(other_learner, COURSE_A)
    other_course_request = conversations.start_conversation(learner, COURSE_B)
    conversations.append_completion(
        other_learner,
        COURSE_A,
        other_user_request.generation,
        "other user",
        "other answer",
    )
    conversations.append_completion(
        learner,
        COURSE_B,
        other_course_request.generation,
        "other course",
        "course answer",
    )

    assert conversations.get_history(learner, COURSE_A) == [
        {"role": "user", "content": "mine"},
        {"role": "assistant", "content": "first answer"},
    ]
    assert conversations.get_history(other_learner, COURSE_A) == [
        {"role": "user", "content": "other user"},
        {"role": "assistant", "content": "other answer"},
    ]
    assert conversations.get_history(learner, COURSE_B) == [
        {"role": "user", "content": "other course"},
        {"role": "assistant", "content": "course answer"},
    ]

    conversations.reset(learner, COURSE_A)
    assert not conversations.append_completion(
        learner,
        COURSE_A,
        late_request.generation,
        "late question",
        "late answer",
    )
    assert conversations.get_history(learner, COURSE_A) == []
    assert conversations.get_history(other_learner, COURSE_A) != []
    assert conversations.get_history(learner, COURSE_B) != []


def test_history_keeps_only_the_last_50_messages(learner):
    request = conversations.start_conversation(learner, COURSE_A)
    for index in range(26):
        assert conversations.append_completion(
            learner,
            COURSE_A,
            request.generation,
            f"question-{index:02}",
            f"answer-{index:02}",
        )

    expected = []
    for index in range(1, 26):
        expected.extend(
            [
                {"role": "user", "content": f"question-{index:02}"},
                {"role": "assistant", "content": f"answer-{index:02}"},
            ]
        )
    history = conversations.get_history(learner, COURSE_A)
    assert history == expected
    assert len(history) == 50


def test_assistant_reply_is_truncated_before_storage(learner):
    request = conversations.start_conversation(learner, COURSE_A)
    conversations.append_completion(
        learner, COURSE_A, request.generation, "long answer", "x" * 16001
    )

    assert conversations.get_history(learner, COURSE_A) == [
        {"role": "user", "content": "long answer"},
        {"role": "assistant", "content": "x" * 16000},
    ]


def test_concurrent_completions_append_both_pairs(learner):
    request = conversations.start_conversation(learner, COURSE_A)
    ready = threading.Barrier(3)

    def append(label):
        ready.wait()
        return conversations.append_completion(
            learner,
            COURSE_A,
            request.generation,
            f"question-{label}",
            f"answer-{label}",
        )

    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(append, "first")
        second = workers.submit(append, "second")
        ready.wait()
        assert first.result(timeout=5)
        assert second.result(timeout=5)

    history = conversations.get_history(learner, COURSE_A)
    assert len(history) == 4
    for label in ("first", "second"):
        question = {"role": "user", "content": f"question-{label}"}
        answer = {"role": "assistant", "content": f"answer-{label}"}
        assert question in history
        assert answer in history
        assert history.index(answer) == history.index(question) + 1


def test_initial_migration_is_reversible_and_restorable(learner):
    tables = {"openedx_ai_assistant_conversation", "openedx_ai_assistant_message"}

    call_command("migrate", "openedx_ai_assistant", "zero", verbosity=0)
    assert tables.isdisjoint(connection.introspection.table_names())

    call_command("migrate", "openedx_ai_assistant", "0001_initial", verbosity=0)
    assert tables.issubset(connection.introspection.table_names())
    assert conversations.get_history(learner, COURSE_A) == []


def test_ask_moderates_then_sends_bounded_server_history_and_persists_pair(
    learner, configured_course
):
    snapshot = conversations.start_conversation(learner, COURSE_A)
    for index in range(12):
        assert conversations.append_completion(
            learner,
            COURSE_A,
            snapshot.generation,
            f"stored question {index}",
            f"stored answer {index}",
        )
    calls = []
    provider = FakeProvider(calls, answer="new answer")

    result = conversations.ask(
        learner,
        COURSE_A,
        "  Should I verify generated claims?  ",
        provider_factory=lambda config, overview: provider,
    )

    prompt = (
        "Teach this course accurately.\n"
        "General information about this course:\n"
        "Course: Responsible Computing\nOrganization: Example University"
    )
    assert result.answer == "new answer"
    assert calls == [
        ("moderate", "Should I verify generated claims?"),
        (
            "complete",
            [{"role": "system", "content": prompt}]
            + [
                {"role": role, "content": f"stored {kind} {index}"}
                for index in range(2, 12)
                for role, kind in (("user", "question"), ("assistant", "answer"))
            ]
            + [
                {
                    "role": "user",
                    "content": "Should I verify generated claims?",
                }
            ],
        ),
    ]
    assert len(calls[1][1]) == 22
    assert conversations.get_history(learner, COURSE_A)[-2:] == [
        {"role": "user", "content": "Should I verify generated claims?"},
        {"role": "assistant", "content": "new answer"},
    ]


@pytest.mark.parametrize("question", ["x", "x" * 4000])
def test_ask_accepts_inclusive_question_boundaries(
    learner, configured_course, question
):
    provider = FakeProvider([])

    conversations.ask(
        learner,
        COURSE_A,
        question,
        provider_factory=lambda config, overview: provider,
    )

    assert conversations.get_history(learner, COURSE_A)[-1] == {
        "role": "assistant",
        "content": "provider answer",
    }


@pytest.mark.parametrize(
    "question",
    ["", "   \n\t", "x" * 4001, None, 123],
)
def test_ask_rejects_blank_oversized_and_non_text_questions_without_provider(
    learner, configured_course, question
):
    with pytest.raises(ValueError):
        conversations.ask(
            learner,
            COURSE_A,
            question,
            provider_factory=lambda config, overview: pytest.fail(
                "invalid questions must not construct a provider"
            ),
        )

    assert conversations.get_history(learner, COURSE_A) == []


@pytest.mark.parametrize("stage", ["moderation", "completion"])
def test_provider_failure_does_not_add_or_change_history(
    learner, configured_course, stage
):
    snapshot = conversations.start_conversation(learner, COURSE_A)
    conversations.append_completion(
        learner, COURSE_A, snapshot.generation, "prior question", "prior answer"
    )
    before = conversations.get_history(learner, COURSE_A)
    calls = []

    class FailingProvider(FakeProvider):
        def moderate(self, question):
            self.calls.append(("moderate", question))
            if stage == "moderation":
                raise RuntimeError("synthetic moderation failure")

        def complete(self, messages):
            self.calls.append(("complete", messages))
            raise RuntimeError("synthetic completion failure")

    with pytest.raises(RuntimeError, match="synthetic"):
        conversations.ask(
            learner,
            COURSE_A,
            "new question",
            provider_factory=lambda config, overview: FailingProvider(calls),
        )

    expected_calls = [("moderate", "new question")]
    if stage == "completion":
        expected_calls.append(("complete", calls[1][1]))
    assert calls == expected_calls
    assert conversations.get_history(learner, COURSE_A) == before


def test_reset_during_completion_discards_the_late_reply(learner, configured_course):
    class ResettingProvider(FakeProvider):
        def complete(self, messages):
            self.calls.append(("complete", messages))
            conversations.reset(learner, COURSE_A)
            return self.answer

    result = conversations.ask(
        learner,
        COURSE_A,
        "question racing reset",
        provider_factory=lambda config, overview: ResettingProvider([]),
    )

    assert result is None
    assert conversations.get_history(learner, COURSE_A) == []


def test_provider_calls_run_outside_transactions_and_cannot_use_network(
    monkeypatch, learner, configured_course
):
    import socket

    def network_forbidden(*args, **kwargs):
        raise AssertionError("real network access attempted")

    monkeypatch.setattr(socket, "create_connection", network_forbidden)
    monkeypatch.setattr(socket.socket, "connect", network_forbidden)
    observations = []

    class ObservedProvider(FakeProvider):
        def moderate(self, question):
            observations.append(("moderate", connection.in_atomic_block))
            super().moderate(question)

        def complete(self, messages):
            observations.append(("complete", connection.in_atomic_block))
            return super().complete(messages)

    conversations.ask(
        learner,
        COURSE_A,
        "safe question",
        provider_factory=lambda config, overview: ObservedProvider([]),
    )

    assert observations == [("moderate", False), ("complete", False)]


def test_disabled_overview_never_reads_or_sends_course_context(
    monkeypatch, learner, configured_course
):
    configured_course.other_course_settings["ai_assistant"][
        "include_course_overview"
    ] = False
    monkeypatch.setattr(
        lms,
        "get_public_course_overview",
        lambda course_key: pytest.fail("disabled overview was read"),
    )
    calls = []
    provider = FakeProvider(calls)

    conversations.ask(
        learner,
        COURSE_A,
        "question",
        provider_factory=lambda config, overview: provider,
    )

    assert calls[1][1] == [
        {"role": "system", "content": "Teach this course accurately."},
        {"role": "user", "content": "question"},
    ]


def test_course_context_is_best_effort_bounded_and_uses_public_structure(
    monkeypatch, learner, configured_course
):
    monkeypatch.setattr(
        lms,
        "get_public_course_overview",
        lambda course_key: SimpleNamespace(
            display_name="Course " + "n" * 3000,
            display_org_with_default="Public Organization",
        ),
    )
    structure = [
        (str(index), [f"{index}-{child}" for child in range(13)]) for index in range(31)
    ]
    monkeypatch.setattr(lms, "get_public_course_structure", lambda key: structure)
    calls = []

    conversations.ask(
        learner,
        COURSE_A,
        "question",
        provider_factory=lambda config, overview: FakeProvider(calls),
    )

    overview = calls[1][1][0]["content"]
    assert (
        len(overview)
        <= len(
            "Teach this course accurately.\nGeneral information about this course:\n"
        )
        + 2500
    )
    monkeypatch.setattr(
        lms,
        "get_public_course_overview",
        lambda key: SimpleNamespace(
            display_name="Bounded Course", display_org_with_default="Org"
        ),
    )
    calls.clear()
    conversations.ask(
        learner,
        COURSE_A,
        "second question",
        provider_factory=lambda config, overview: FakeProvider(calls),
    )
    context = calls[1][1][0]["content"]
    assert "\n- 29:" in context
    assert "\n- 30:" not in context
    assert "0-11" in context
    assert "0-12" not in context

    def fail_overview(course_key):
        raise RuntimeError("optional overview unavailable")

    monkeypatch.setattr(lms, "get_public_course_overview", fail_overview)
    monkeypatch.setattr(lms, "get_public_course_structure", fail_overview)
    calls.clear()
    conversations.ask(
        learner,
        COURSE_A,
        "third question",
        provider_factory=lambda config, overview: FakeProvider(calls),
    )
    assert calls[1][1][0] == {
        "role": "system",
        "content": "Teach this course accurately.",
    }


def test_staff_only_structure_names_never_reach_provider_payload(
    learner, configured_course
):
    configured_course.get_children = lambda: [
        SimpleNamespace(
            display_name="Confidential chapter",
            visible_to_staff_only=True,
            get_children=lambda: [],
        ),
        SimpleNamespace(
            display_name="Public chapter",
            visible_to_staff_only=False,
            get_children=lambda: [
                SimpleNamespace(
                    display_name="Confidential subsection",
                    visible_to_staff_only=True,
                ),
                SimpleNamespace(
                    display_name="Public subsection",
                    visible_to_staff_only=False,
                ),
            ],
        ),
    ]
    calls = []

    conversations.ask(
        learner,
        COURSE_A,
        "question",
        provider_factory=lambda config, overview: FakeProvider(calls),
    )

    system_prompt = calls[1][1][0]["content"]
    assert "Public chapter" in system_prompt
    assert "Public subsection" in system_prompt
    assert "Confidential chapter" not in system_prompt
    assert "Confidential subsection" not in system_prompt


def test_ask_truncates_the_stored_successful_reply(learner, configured_course):
    result = conversations.ask(
        learner,
        COURSE_A,
        "long response question",
        provider_factory=lambda config, overview: FakeProvider([], "x" * 16001),
    )

    assert len(result.answer) == 16000
    assert conversations.get_history(learner, COURSE_A)[-1]["content"] == "x" * 16000
