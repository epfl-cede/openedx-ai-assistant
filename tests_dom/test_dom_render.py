"""Slice 20: DOM render of the real shipped page against a mocked HTTP layer.

Observable behavior (SPEC section 2 UX / section 8 seam 4 / plan section 6
row 20):

- the real shipped HTML template output plus the real shipped JS/CSS renders
  the initial history from the ``history/`` endpoint as user/assistant bubbles;
- an empty history renders the empty state;
- user text is plain text (escaped, never interpreted as HTML);
- assistant Markdown is sanitized: ``marked`` runs first, then DOMPurify
  strips scripts, ``javascript:`` URLs, and ``onerror``/``onclick`` handlers.

The HTTP layer is mocked by :class:`tests_dom.mock_server.MockLMSServer`; the
page itself is the real template output served over HTTP.
"""

from __future__ import annotations

from pathlib import Path

from tests_dom.mock_server import MockLMSServer

REPO_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS_DIR = REPO_ROOT / "artifacts"


def _goto_ready(page, server):
    page.goto(server.url, wait_until="load")
    page.wait_for_selector(
        ".ai-assistant-message, .ai-assistant-empty", timeout=5000
    )


def test_initial_history_renders_bubbles(page, rendered_html):
    server = MockLMSServer(
        rendered_html,
        history_payload={
            "messages": [
                {"role": "user", "content": "What is 2+2?"},
                {"role": "assistant", "content": "The answer is **4**."},
            ]
        },
    ).start()
    try:
        _goto_ready(page, server)

        assert page.locator(".ai-assistant-message").count() == 2
        assert (
            page.locator(".ai-assistant-message--user .ai-assistant-message-bubble").inner_text()
            == "What is 2+2?"
        )
        assert (
            page.locator(".ai-assistant-message--assistant .ai-assistant-message-bubble strong").inner_text()
            == "4"
        )
        # The real vendored renderer and sanitizer actually loaded.
        assert page.evaluate(
            "typeof window.marked !== 'undefined' && "
            "typeof window.DOMPurify !== 'undefined'"
        )
        assert page.errors == []

        ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(ARTIFACTS_DIR / "dom-slice-20.png"))
    finally:
        server.stop()


def test_empty_history_renders_empty_state(page, rendered_html):
    server = MockLMSServer(rendered_html, history_payload={"messages": []}).start()
    try:
        _goto_ready(page, server)

        empty = page.locator(".ai-assistant-empty")
        assert empty.count() == 1
        assert "No messages yet" in empty.inner_text()
        assert page.locator(".ai-assistant-message").count() == 0
        assert page.errors == []
    finally:
        server.stop()


def test_user_text_is_escaped_plain_text(page, rendered_html):
    payload = (
        "<script>window.__pwned = true;</script>"
        "<img src=x onerror=window.__pwned=true>"
    )
    server = MockLMSServer(
        rendered_html,
        history_payload={"messages": [{"role": "user", "content": payload}]},
    ).start()
    try:
        _goto_ready(page, server)

        bubble = page.locator(".ai-assistant-message--user .ai-assistant-message-bubble")
        assert bubble.inner_text() == payload
        assert page.locator(".ai-assistant-message--user script").count() == 0
        assert page.locator(".ai-assistant-message--user img").count() == 0
        assert page.evaluate("() => window.__pwned === undefined")
        assert page.errors == []
    finally:
        server.stop()


def test_assistant_markdown_is_sanitized(page, rendered_html):
    content = (
        "**bold** and <script>window.__pwned = true;</script> "
        'and <a href="javascript:alert(1)" onclick="alert(2)">bad link</a> '
        'and <img src="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=" onerror="window.__pwned = true"> '
        "and [safe link](https://example.com/page)"
    )
    server = MockLMSServer(
        rendered_html,
        history_payload={"messages": [{"role": "assistant", "content": content}]},
    ).start()
    try:
        _goto_ready(page, server)

        bubble = page.locator(
            ".ai-assistant-message--assistant .ai-assistant-message-bubble"
        )
        assert bubble.locator("strong").inner_text() == "bold"
        assert bubble.locator("a[href='https://example.com/page']").count() == 1
        assert bubble.locator("script").count() == 0
        assert bubble.locator("[onclick]").count() == 0
        assert bubble.locator("[onerror]").count() == 0
        assert bubble.locator("a[href^='javascript:']").count() == 0
        assert page.evaluate("() => window.__pwned === undefined")
        assert page.errors == []
    finally:
        server.stop()
