"""Slice 21: DOM ask interaction against a mocked HTTP layer.

Observable behavior (SPEC section 2 UX / plan section 6 row 21):

- the composer sends ``{question}`` to the package-owned ``ask/`` endpoint with
  the page's CSRF token, then renders the assistant reply as sanitized Markdown
  (and the user question as plain text);
- while a request is in flight the input and send button are disabled so only
  one request runs at a time;
- Enter sends; Shift+Enter inserts a newline without sending;
- a recoverable provider failure shows a stable error and restores the
  question into the input (the input is re-enabled and nothing is fabricated).
"""

from __future__ import annotations

import json

from tests_dom.mock_server import MockLMSServer

FAILURE_MESSAGE = (
    "The AI assistant is temporarily unavailable. Please try again later."
)


def _goto_ready(page, server):
    page.goto(server.url, wait_until="load")
    page.wait_for_selector(
        ".ai-assistant-message, .ai-assistant-empty", timeout=5000
    )


def test_ask_success_posts_json_with_csrf_and_renders_sanitized_markdown(
    page, rendered_html
):
    answer = (
        "**The answer is 4.** "
        "<script>window.__pwned = true;</script> "
        '<a href="javascript:alert(1)">bad</a>'
    )
    server = MockLMSServer(
        rendered_html,
        ask_payload={"answer": answer},
        csrf_token="slice-21-csrf-token",
    ).start()
    try:
        _goto_ready(page, server)

        page.fill("#ai-assistant-input", "What is 2+2?")
        page.press("#ai-assistant-input", "Enter")
        page.wait_for_selector(".ai-assistant-message--assistant", timeout=5000)

        assert len(server.ask_records) == 1
        record = server.ask_records[0]
        assert record["path"].endswith("/ai_assistant/ask/")
        assert record["content_type"].startswith("application/json")
        assert record["x_csrftoken"] == "slice-21-csrf-token"
        assert json.loads(record["body"]) == {"question": "What is 2+2?"}

        user_bubble = page.locator(
            ".ai-assistant-message--user .ai-assistant-message-bubble"
        )
        assert user_bubble.inner_text() == "What is 2+2?"

        assistant_bubble = page.locator(
            ".ai-assistant-message--assistant .ai-assistant-message-bubble"
        )
        assert assistant_bubble.locator("strong").inner_text() == "The answer is 4."
        assert assistant_bubble.locator("script").count() == 0
        assert assistant_bubble.locator("a[href^='javascript:']").count() == 0
        assert page.evaluate("() => window.__pwned === undefined")

        assert page.locator("#ai-assistant-input").input_value() == ""
        assert page.locator("#ai-assistant-input").is_enabled()
        assert page.locator("#ai-assistant-send").is_enabled()
        assert page.errors == []
    finally:
        server.stop()


def test_loading_state_disables_controls_and_blocks_second_submit(
    page, rendered_html
):
    server = MockLMSServer(
        rendered_html,
        ask_payload={"answer": "**done**"},
        ask_delay=1.0,
    ).start()
    try:
        _goto_ready(page, server)

        page.fill("#ai-assistant-input", "first question")
        page.press("#ai-assistant-input", "Enter")

        page.wait_for_selector("#ai-assistant-input:disabled", timeout=5000)
        assert page.locator("#ai-assistant-send").is_disabled()
        assert "Sending" in page.locator("#ai-assistant-status").inner_text()

        # A second submit while the first is still pending must be ignored.
        page.evaluate(
            "() => document.getElementById('ai-assistant-composer').requestSubmit()"
        )

        page.wait_for_selector(".ai-assistant-message--assistant", timeout=5000)
        assert len(server.ask_records) == 1
        assert page.locator("#ai-assistant-input").is_enabled()
        assert page.locator("#ai-assistant-send").is_enabled()
        assert page.errors == []
    finally:
        server.stop()


def test_shift_enter_inserts_newline_without_sending(page, rendered_html):
    server = MockLMSServer(rendered_html).start()
    try:
        _goto_ready(page, server)

        page.fill("#ai-assistant-input", "line one")
        page.press("#ai-assistant-input", "Shift+Enter")
        page.type("#ai-assistant-input", "line two")

        assert page.locator("#ai-assistant-input").input_value() == (
            "line one\nline two"
        )
        assert server.ask_records == []
        assert page.locator(".ai-assistant-empty").count() == 1
        assert page.errors == []
    finally:
        server.stop()


def test_provider_failure_shows_stable_error_and_restores_question(
    page, rendered_html
):
    server = MockLMSServer(
        rendered_html,
        ask_payload={"error": FAILURE_MESSAGE},
        ask_status=502,
    ).start()
    try:
        _goto_ready(page, server)

        page.fill("#ai-assistant-input", "why did this fail?")
        page.press("#ai-assistant-input", "Enter")

        page.wait_for_function(
            "() => document.getElementById('ai-assistant-status')"
            ".textContent.includes('temporarily unavailable')",
            timeout=5000,
        )
        assert FAILURE_MESSAGE in page.locator("#ai-assistant-status").inner_text()
        assert page.locator("#ai-assistant-input").input_value() == "why did this fail?"
        assert page.locator("#ai-assistant-input").is_enabled()
        assert page.locator("#ai-assistant-send").is_enabled()
        # No fabricated reply or user bubble is added on failure.
        assert page.locator(".ai-assistant-message").count() == 0
        assert page.locator(".ai-assistant-empty").count() == 1
        # The intentional 502 emits a Chromium "Failed to load resource"
        # console message; no uncaught page errors are allowed.
        assert [
            error
            for error in page.errors
            if not error.startswith("Failed to load resource")
        ] == []
    finally:
        server.stop()
