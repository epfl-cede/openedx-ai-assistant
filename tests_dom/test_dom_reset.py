"""Slice 22: DOM New-conversation reset against a mocked HTTP layer.

Observable behavior (SPEC section 2 UX / plan section 6 row 22):

- the shipped page exposes a ``New conversation`` control with an accessible
  name; activating it shows a confirmation UI with explicit, accessible
  ``Cancel`` and ``Start new conversation`` actions;
- cancelling hides the confirmation and leaves the current history/bubbles
  unchanged, with no ``reset/`` request sent;
- confirming POSTs to the package-owned ``reset/`` endpoint with the page's
  CSRF token and, on success, clears the bubbles to the empty state; the
  mocked endpoint records the call and afterwards serves empty history so a
  reload proves the server-side conversation was cleared.
"""

from __future__ import annotations

from tests_dom.mock_server import MockLMSServer

HISTORY = {
    "messages": [
        {"role": "user", "content": "What is 2+2?"},
        {"role": "assistant", "content": "The answer is **4**."},
    ]
}

CONFIRM_DIALOG_NAME = "Start a new conversation?"


def _goto_ready(page, server):
    page.goto(server.url, wait_until="load")
    page.wait_for_selector(
        ".ai-assistant-message, .ai-assistant-empty", timeout=5000
    )


def test_new_conversation_control_exposes_accessible_confirmation(
    page, rendered_html
):
    server = MockLMSServer(rendered_html, history_payload=HISTORY).start()
    try:
        _goto_ready(page, server)

        new_button = page.get_by_role("button", name="New conversation")
        assert new_button.count() == 1

        dialog = page.locator("#ai-assistant-reset-dialog")
        assert dialog.count() == 1
        assert dialog.get_attribute("role") == "dialog"
        assert dialog.is_hidden()

        new_button.click()
        assert dialog.is_visible()
        assert page.get_by_role("dialog", name=CONFIRM_DIALOG_NAME).count() == 1
        assert page.get_by_role("button", name="Cancel").is_visible()
        assert page.get_by_role("button", name="Start new conversation").is_visible()

        # Showing the confirmation is non-destructive.
        assert page.locator(".ai-assistant-message").count() == 2
        assert server.reset_records == []
        assert page.errors == []
    finally:
        server.stop()


def test_cancel_keeps_history_and_sends_no_reset(page, rendered_html):
    server = MockLMSServer(rendered_html, history_payload=HISTORY).start()
    try:
        _goto_ready(page, server)

        page.get_by_role("button", name="New conversation").click()
        page.get_by_role("button", name="Cancel").click()

        dialog = page.locator("#ai-assistant-reset-dialog")
        assert dialog.is_hidden()
        assert page.locator(".ai-assistant-message").count() == 2
        assert page.locator(".ai-assistant-empty").count() == 0
        assert server.reset_records == []
        assert page.errors == []
    finally:
        server.stop()


def test_confirm_posts_reset_with_csrf_and_clears_to_empty(page, rendered_html):
    server = MockLMSServer(
        rendered_html,
        history_payload=HISTORY,
        csrf_token="slice-22-csrf-token",
    ).start()
    try:
        _goto_ready(page, server)

        page.get_by_role("button", name="New conversation").click()
        page.get_by_role("button", name="Start new conversation").click()

        page.wait_for_selector(".ai-assistant-empty", timeout=5000)
        assert page.locator(".ai-assistant-message").count() == 0

        assert len(server.reset_records) == 1
        record = server.reset_records[0]
        assert record["path"].endswith("/ai_assistant/reset/")
        assert record["content_type"].startswith("application/json")
        assert record["x_csrftoken"] == "slice-22-csrf-token"

        # The mocked endpoint now serves empty history (server truth cleared).
        assert server.history_payload == {"messages": []}

        # A reload restores the empty state from the now-empty history endpoint.
        page.reload(wait_until="load")
        page.wait_for_selector(".ai-assistant-empty", timeout=5000)
        assert page.locator(".ai-assistant-message").count() == 0
        assert page.errors == []
    finally:
        server.stop()
