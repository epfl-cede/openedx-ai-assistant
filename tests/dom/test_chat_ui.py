"""Chat behaviour of the assistant page (shipped template + JS/CSS) in Chromium.

History, empty state, asking, one request at a time, failure recovery,
keyboard sending and learner text kept as text. The chat endpoints are
mocked by ``LmsHttp`` (``tests/dom/conftest.py``).
"""

import json

import pytest
from playwright.sync_api import expect

from tests.dom.conftest import (
    ASK_PATH,
    HISTORY_PATH,
    answer_reply,
    assistant_message,
    error_reply,
    user_message,
)

EMPTY_STATE = "No messages yet. Ask your first question below."
THINKING = "Thinking…"
GENERIC_ASK_ERROR = "Error sending question to server. Please try again."
HISTORY_ERROR = "Could not load the conversation history. Please reload the page."
TIMEOUT_ERROR = "The request timed out and was cancelled. Please try again."

PREVIOUS_EXCHANGE = [user_message("Earlier question"), assistant_message("Earlier *answer*")]


def text_content(locator):
    return locator.evaluate("element => element.textContent")


# --- history ----------------------------------------------------------------------


def test_empty_history_shows_the_empty_state(assistant):
    assistant.open()

    expect(assistant.transcript).to_have_text(EMPTY_STATE)
    expect(assistant.bubbles).to_have_count(0)
    (request,) = assistant.lms.requests_to(HISTORY_PATH)
    assert request.method == "GET"


def test_history_is_rendered_in_order_with_assistant_markdown(assistant):
    assistant.lms.history_reply = (
        200,
        {
            "messages": [
                user_message("What is **2+2**?"),
                assistant_message("It is **4**."),
                user_message("And 3+3?"),
                assistant_message("- six\n- 6"),
            ]
        },
    )

    assistant.open()

    expect(assistant.bubbles).to_have_text(["What is **2+2**?", "It is 4.", "And 3+3?", "six 6"])
    for index, role in enumerate(["user", "assistant", "user", "assistant"]):
        expect(assistant.bubbles.nth(index)).to_have_class(
            f"openedx-ai-assistant__message openedx-ai-assistant__message--{role}"
        )
    expect(assistant.bubbles.nth(0).locator("strong")).to_have_count(0)
    expect(assistant.bubbles.nth(1).locator("strong")).to_have_text("4")
    expect(assistant.bubbles.nth(3).locator("li")).to_have_text(["six", "6"])
    expect(assistant.page.get_by_text(EMPTY_STATE)).to_have_count(0)


def test_history_error_shows_the_server_message(assistant):
    assistant.lms.history_reply = error_reply("misconfigured")

    assistant.open()

    expect(assistant.error).to_have_text(
        "The AI Assistant is unavailable because of a course configuration problem. "
        "Please contact the course team."
    )


def test_history_network_failure_shows_a_generic_error(assistant):
    assistant.lms.history_reply = "abort"

    assistant.open()

    expect(assistant.error).to_have_text(HISTORY_ERROR)


# --- asking -----------------------------------------------------------------------


def test_ask_posts_the_question_and_appends_question_and_answer(assistant):
    assistant.lms.ask_replies.append(
        answer_reply("What is a vector?", "A **vector** has magnitude and direction.")
    )
    assistant.open()
    expect(assistant.transcript).to_have_text(EMPTY_STATE)

    assistant.question.fill("What is a vector?")
    assistant.send.click()

    expect(assistant.bubbles).to_have_text(
        ["What is a vector?", "A vector has magnitude and direction."]
    )
    expect(assistant.bubbles.nth(1).locator("strong")).to_have_text("vector")
    expect(assistant.page.get_by_text(EMPTY_STATE)).to_have_count(0)
    expect(assistant.question).to_have_value("")
    expect(assistant.question).to_be_focused()
    expect(assistant.status).to_have_text("")
    expect(assistant.error).to_have_text("")
    (request,) = assistant.lms.requests_to(ASK_PATH)
    token = assistant.root.get_attribute("data-csrf-token")
    assert token
    assert request.method == "POST"
    assert request.headers["x-csrftoken"] == token
    assert request.headers["content-type"] == "application/json"
    assert json.loads(request.body) == {"question": "What is a vector?"}


def test_answers_are_appended_after_the_loaded_history(assistant):
    assistant.lms.history_reply = (200, {"messages": PREVIOUS_EXCHANGE})
    assistant.lms.ask_replies.append(answer_reply("Follow-up?", "Follow-up answer"))
    assistant.open()
    expect(assistant.bubbles).to_have_count(2)

    assistant.question.fill("Follow-up?")
    assistant.send.click()

    expect(assistant.bubbles).to_have_text(
        ["Earlier question", "Earlier answer", "Follow-up?", "Follow-up answer"]
    )


def test_one_request_at_a_time_while_an_answer_is_pending(assistant):
    assistant.lms.ask_replies.append("hold")
    assistant.open()
    expect(assistant.transcript).to_have_text(EMPTY_STATE)
    loading = assistant.page.locator(".openedx-ai-assistant__message--loading")

    assistant.question.fill("First question")
    assistant.send.click()

    expect(assistant.status).to_have_text(THINKING)
    expect(loading).to_be_visible()
    expect(assistant.send).to_be_disabled()
    expect(assistant.bubbles.first).to_have_text("First question")
    assistant.question.fill("Second question")
    assistant.question.press("Enter")
    expect(assistant.send).to_be_disabled()
    assert len(assistant.lms.requests_to(ASK_PATH)) == 1

    assistant.lms.release_ask(answer_reply("First question", "First answer"))

    expect(assistant.bubbles).to_have_text(["First question", "First answer"])
    expect(loading).to_have_count(0)
    expect(assistant.status).to_have_text("")
    expect(assistant.question).to_have_value("Second question")
    expect(assistant.send).to_be_enabled()
    assert len(assistant.lms.requests_to(ASK_PATH)) == 1


@pytest.mark.parametrize(
    "reply, message",
    [
        (error_reply("provider_timeout"), "The AI service did not respond within 30 seconds. Please try again."),
        (
            error_reply("provider_rate_limited"),
            "The AI service is receiving too many requests right now. Please wait a moment and try again.",
        ),
        (
            error_reply("content_flagged"),
            "Your question may contain disallowed content. Please revise your question.",
        ),
        ((403, "<h1>Forbidden (403)</h1><p>CSRF verification failed.</p>"), GENERIC_ASK_ERROR),
        ((500, {"unexpected": True}), GENERIC_ASK_ERROR),
        ((200, {}), GENERIC_ASK_ERROR),
        ("abort", GENERIC_ASK_ERROR),
    ],
    ids=["provider-timeout", "rate-limited", "flagged", "csrf-html", "500-json", "200-no-answer", "network"],
)
def test_failed_ask_shows_the_error_and_restores_the_question(assistant, reply, message):
    assistant.lms.history_reply = (200, {"messages": PREVIOUS_EXCHANGE})
    assistant.lms.ask_replies.append(reply)
    assistant.open()
    expect(assistant.bubbles).to_have_count(2)

    assistant.question.fill("Will this fail?")
    assistant.send.click()

    expect(assistant.error).to_have_text(message)
    expect(assistant.question).to_have_value("Will this fail?")
    # Nothing was stored: the transcript keeps only the server history.
    expect(assistant.bubbles).to_have_text(["Earlier question", "Earlier answer"])
    expect(assistant.page.locator(".openedx-ai-assistant__message--loading")).to_have_count(0)
    expect(assistant.status).to_have_text("")
    expect(assistant.send).to_be_enabled()


def test_oversized_question_is_sent_whole_and_kept_when_the_server_rejects_it(assistant):
    # SPEC section 4: oversized questions are rejected, never truncated -- the
    # browser must not cut a pasted question before the server sees it.
    question = "Why does this proof fail? " + "x" * 4100
    assistant.lms.ask_replies.append(error_reply("question_too_long"))
    assistant.open()
    expect(assistant.transcript).to_have_text(EMPTY_STATE)

    assistant.question.focus()
    assistant.page.keyboard.insert_text(question)
    assistant.send.click()

    expect(assistant.error).to_have_text("Your question is too long. Please use at most 4000 characters.")
    (request,) = assistant.lms.requests_to(ASK_PATH)
    assert json.loads(request.body) == {"question": question}
    expect(assistant.question).to_have_value(question)
    expect(assistant.transcript).to_have_text(EMPTY_STATE)


def test_failed_first_question_brings_back_the_empty_state(assistant):
    assistant.lms.ask_replies.append(error_reply("provider_unreachable"))
    assistant.open()
    expect(assistant.transcript).to_have_text(EMPTY_STATE)

    assistant.question.fill("Anyone there?")
    assistant.send.click()

    expect(assistant.error).to_have_text("Could not reach the AI service. Please try again later.")
    expect(assistant.transcript).to_have_text(EMPTY_STATE)
    expect(assistant.question).to_have_value("Anyone there?")


def test_next_successful_question_clears_the_error(assistant):
    assistant.lms.ask_replies.extend(
        [error_reply("provider_error"), answer_reply("Try again", "Second try worked")]
    )
    assistant.open()
    assistant.question.fill("Try again")
    assistant.send.click()
    expect(assistant.error).not_to_have_text("")

    assistant.send.click()

    expect(assistant.bubbles).to_have_text(["Try again", "Second try worked"])
    expect(assistant.error).to_have_text("")


def test_request_times_out_after_75_seconds_and_restores_the_question(assistant):
    assistant.page.clock.install()
    assistant.lms.ask_replies.append("hold")
    assistant.open()
    expect(assistant.transcript).to_have_text(EMPTY_STATE)

    assistant.question.fill("Slow question")
    assistant.send.click()
    expect(assistant.status).to_have_text(THINKING)
    assistant.page.clock.fast_forward(74_000)
    expect(assistant.status).to_have_text(THINKING)
    expect(assistant.error).to_have_text("")
    assistant.page.clock.fast_forward(1_000)

    expect(assistant.error).to_have_text(TIMEOUT_ERROR)
    expect(assistant.question).to_have_value("Slow question")
    expect(assistant.status).to_have_text("")
    expect(assistant.send).to_be_enabled()


# --- keyboard ---------------------------------------------------------------------


def test_enter_sends_and_shift_enter_inserts_a_newline(assistant):
    assistant.lms.ask_replies.append(answer_reply("line one\nline two", "Two lines received."))
    assistant.open()
    expect(assistant.transcript).to_have_text(EMPTY_STATE)
    keyboard = assistant.page.keyboard

    assistant.question.click()
    keyboard.type("line one")
    keyboard.press("Shift+Enter")
    keyboard.type("line two")

    expect(assistant.question).to_have_value("line one\nline two")
    assert assistant.lms.requests_to(ASK_PATH) == []

    keyboard.press("Enter")

    expect(assistant.bubbles).to_have_count(2)
    (request,) = assistant.lms.requests_to(ASK_PATH)
    assert json.loads(request.body) == {"question": "line one\nline two"}
    assert assistant.bubbles.first.inner_text() == "line one\nline two"


def test_blank_question_is_not_sent(assistant):
    assistant.open()
    expect(assistant.transcript).to_have_text(EMPTY_STATE)
    expect(assistant.send).to_be_disabled()

    assistant.question.fill("   \n  ")
    expect(assistant.send).to_be_disabled()
    assistant.question.press("Enter")

    expect(assistant.error).to_have_text("Please enter a question.")
    expect(assistant.bubbles).to_have_count(0)
    assert assistant.lms.requests_to(ASK_PATH) == []


# --- learner text stays text ----------------------------------------------------------


def test_user_html_is_shown_as_text(assistant):
    payload = '<img src="x" onerror="window.__xss = 1"><b>bold</b> &amp; <script>window.__xss = 2</script>'
    assistant.lms.history_reply = (
        200,
        {"messages": [user_message(payload), assistant_message("Noted.")]},
    )
    assistant.lms.ask_replies.append(answer_reply(payload, "Noted again."))
    assistant.open()
    expect(assistant.bubbles).to_have_count(2)

    assistant.question.fill(payload)
    assistant.send.click()

    expect(assistant.bubbles).to_have_count(4)
    for index in (0, 2):
        bubble = assistant.bubbles.nth(index)
        assert text_content(bubble) == payload
        expect(bubble.locator("img, b, script")).to_have_count(0)
    assert assistant.page.evaluate("window.__xss") is None
