"""Persistent per-user, per-course history and reset behavior."""

from concurrent.futures import ThreadPoolExecutor
import threading

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
import pytest

from openedx_ai_assistant import conversations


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


def test_history_is_scoped_and_reset_wins_over_late_completion(
    learner, other_learner
):
    late_request = conversations.start_conversation(learner, COURSE_A)
    conversations.append_completion(
        learner, COURSE_A, late_request.generation, "mine", "first answer"
    )
    other_user_request = conversations.start_conversation(
        other_learner, COURSE_A
    )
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
        expected.extend([
            {"role": "user", "content": f"question-{index:02}"},
            {"role": "assistant", "content": f"answer-{index:02}"},
        ])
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
