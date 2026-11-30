"""New conversation (reset with confirmation) on the assistant page in Chromium.

The button is offered only once a conversation exists; it asks for
confirmation first; confirming POSTs the reset endpoint and starts empty;
cancelling keeps the history; a reload shows whatever the server has stored.
The chat endpoints are mocked by ``LmsHttp`` (``tests/dom/conftest.py``).
"""

import pytest
from playwright.sync_api import expect

from tests.dom.conftest import (
    ASK_PATH,
    RESET_PATH,
    answer_reply,
    assistant_message,
    error_reply,
    user_message,
)

EMPTY_STATE = "No messages yet. Ask your first question below."
RESET_FAILED = "Could not start a new conversation. Please try again."
CONVERSATION = [user_message("Earlier question"), assistant_message("Earlier *answer*")]


@pytest.fixture
def with_history(assistant):
    """The assistant page opened on a stored two-message conversation."""
    assistant.lms.history_reply = (200, {"messages": CONVERSATION})
    assistant.open()
    expect(assistant.bubbles).to_have_text(["Earlier question", "Earlier answer"])
    return assistant


def test_new_conversation_is_not_offered_without_a_conversation(assistant):
    assistant.open()

    expect(assistant.transcript).to_have_text(EMPTY_STATE)
    expect(assistant.new_conversation).to_be_disabled()
    expect(assistant.confirm).to_be_hidden()


def test_new_conversation_is_offered_once_history_is_loaded(with_history):
    expect(with_history.new_conversation).to_be_enabled()
    expect(with_history.confirm).to_be_hidden()


def test_new_conversation_asks_for_confirmation_without_sending_anything(with_history):
    with_history.new_conversation.click()

    expect(with_history.confirm).to_be_visible()
    expect(with_history.confirm).to_contain_text(
        "Start a new conversation? The current conversation will be deleted."
    )
    expect(with_history.new_conversation).to_be_hidden()
    expect(with_history.cancel_reset).to_be_focused()
    expect(with_history.bubbles).to_have_count(2)
    assert with_history.lms.requests_to(RESET_PATH) == []


def test_cancel_keeps_the_conversation(with_history):
    with_history.new_conversation.click()

    with_history.cancel_reset.click()

    expect(with_history.confirm).to_be_hidden()
    expect(with_history.new_conversation).to_be_visible()
    expect(with_history.new_conversation).to_be_focused()
    expect(with_history.bubbles).to_have_text(["Earlier question", "Earlier answer"])
    assert with_history.lms.requests_to(RESET_PATH) == []


def test_confirm_resets_the_conversation_and_starts_empty(with_history):
    with_history.new_conversation.click()

    with_history.confirm_reset.click()

    expect(with_history.transcript).to_have_text(EMPTY_STATE)
    expect(with_history.bubbles).to_have_count(0)
    expect(with_history.confirm).to_be_hidden()
    expect(with_history.new_conversation).to_be_visible()
    expect(with_history.new_conversation).to_be_disabled()
    expect(with_history.question).to_be_focused()
    expect(with_history.error).to_have_text("")
    (request,) = with_history.lms.requests_to(RESET_PATH)
    token = with_history.root.get_attribute("data-csrf-token")
    assert token
    assert request.method == "POST"
    assert request.headers["x-csrftoken"] == token


def test_reset_is_keyboard_operable(with_history):
    keyboard = with_history.page.keyboard
    with_history.new_conversation.focus()

    keyboard.press("Enter")
    expect(with_history.cancel_reset).to_be_focused()
    keyboard.press("Shift+Tab")
    expect(with_history.confirm_reset).to_be_focused()
    keyboard.press("Enter")

    expect(with_history.transcript).to_have_text(EMPTY_STATE)
    assert len(with_history.lms.requests_to(RESET_PATH)) == 1


def test_one_request_at_a_time_while_the_reset_is_pending(with_history):
    with_history.lms.reset_replies.append("hold")
    with_history.new_conversation.click()

    with_history.confirm_reset.click()

    expect(with_history.confirm_reset).to_be_disabled()
    expect(with_history.status).to_have_text("Starting a new conversation…")
    with_history.question.fill("Asked during the reset")
    expect(with_history.send).to_be_disabled()
    with_history.question.press("Enter")
    assert with_history.lms.requests_to(ASK_PATH) == []
    assert len(with_history.lms.requests_to(RESET_PATH)) == 1

    with_history.lms.release_reset((200, {"messages": []}))

    expect(with_history.transcript).to_have_text(EMPTY_STATE)
    expect(with_history.status).to_have_text("")
    expect(with_history.send).to_be_enabled()
    expect(with_history.question).to_have_value("Asked during the reset")


@pytest.mark.parametrize(
    "reply, message",
    [
        (error_reply("forbidden"), "You do not have access to the AI Assistant for this course."),
        ((403, "<h1>Forbidden (403)</h1><p>CSRF verification failed.</p>"), RESET_FAILED),
        ("abort", RESET_FAILED),
    ],
    ids=["forbidden", "csrf-html", "network"],
)
def test_failed_reset_keeps_the_conversation_and_shows_the_error(with_history, reply, message):
    with_history.lms.reset_replies.append(reply)
    with_history.new_conversation.click()

    with_history.confirm_reset.click()

    expect(with_history.error).to_have_text(message)
    expect(with_history.bubbles).to_have_text(["Earlier question", "Earlier answer"])
    expect(with_history.confirm).to_be_visible()
    expect(with_history.confirm_reset).to_be_enabled()
    expect(with_history.status).to_have_text("")

    with_history.cancel_reset.click()
    expect(with_history.new_conversation).to_be_enabled()


def test_new_conversation_is_offered_after_the_first_answer(assistant):
    assistant.lms.ask_replies.append(answer_reply("First question", "First answer"))
    assistant.open()
    expect(assistant.new_conversation).to_be_disabled()

    assistant.question.fill("First question")
    assistant.send.click()

    expect(assistant.bubbles).to_have_count(2)
    expect(assistant.new_conversation).to_be_enabled()


def test_new_conversation_is_unavailable_while_an_answer_is_pending(with_history):
    with_history.lms.ask_replies.append("hold")
    with_history.new_conversation.click()
    expect(with_history.confirm).to_be_visible()

    with_history.question.fill("Follow-up")
    with_history.send.click()

    # The pending question belongs to the current conversation: the confirm closes.
    expect(with_history.confirm).to_be_hidden()
    expect(with_history.new_conversation).to_be_disabled()

    with_history.lms.release_ask(answer_reply("Follow-up", "Follow-up answer"))

    expect(with_history.bubbles).to_have_count(4)
    expect(with_history.new_conversation).to_be_enabled()


def test_failed_first_question_does_not_offer_a_new_conversation(assistant):
    assistant.lms.ask_replies.append(error_reply("provider_error"))
    assistant.open()

    assistant.question.fill("Anyone there?")
    assistant.send.click()

    expect(assistant.error).not_to_have_text("")
    expect(assistant.new_conversation).to_be_disabled()


def test_reload_restores_the_stored_conversation(assistant):
    assistant.lms.ask_replies.append(answer_reply("Keep this?", "Kept."))
    assistant.open()
    assistant.question.fill("Keep this?")
    assistant.send.click()
    expect(assistant.bubbles).to_have_text(["Keep this?", "Kept."])

    # What the history endpoint returns after the successful ask.
    assistant.lms.history_reply = (
        200,
        {"messages": [user_message("Keep this?"), assistant_message("Kept.")]},
    )
    assistant.page.reload()

    expect(assistant.bubbles).to_have_text(["Keep this?", "Kept."])
    expect(assistant.new_conversation).to_be_enabled()


def test_reload_after_reset_starts_empty(with_history):
    with_history.new_conversation.click()
    with_history.confirm_reset.click()
    expect(with_history.transcript).to_have_text(EMPTY_STATE)

    # What the history endpoint returns after the reset.
    with_history.lms.history_reply = (200, {"messages": []})
    with_history.page.reload()

    expect(with_history.transcript).to_have_text(EMPTY_STATE)
    expect(with_history.new_conversation).to_be_disabled()
