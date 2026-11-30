"""Slice 23: legacy smoke — RequireJS loaded before the plugin assets.

Observable behavior (SPEC section 2 UX / section 8 seam 4 / plan section 6
row 23):

- a legacy LMS page that loads RequireJS BEFORE the plugin's vendor/JS/CSS
  assets produces NO console errors and the plugin still initializes (the
  container is present and, with an empty history, the empty state renders).

This proves the shipped assets are legacy-safe: ``ai-assistant.js`` is a
plain IIFE that neither calls the AMD ``define`` nor depends on a
module-loader global, and the shipped template neutralizes AMD detection for
the two vendored UMD libraries so they still attach ``window.marked`` /
``window.DOMPurify`` (and DOMPurify's anonymous ``define([], ...)`` never
mismatches RequireJS). RequireJS is pinned to 2.3.6 and vendored as a test
fixture (``tests_dom/fixtures/require.js``); it is a test-only fixture, never
shipped with the plugin.
"""

from __future__ import annotations

from tests_dom.mock_server import MockLMSServer

# Test-only vendored RequireJS 2.3.6 (pinned; source:
# https://requirejs.org/docs/release/2.3.6/comments/require.js). This is NOT
# shipped as a plugin static asset; it exists only to emulate a legacy LMS
# page whose loader script ran before the plugin's own assets.
REQUIREJS_SRC = "/tests_dom/fixtures/require.js"


def _legacy_smoke_html(rendered_html):
    """Wrap the real fragment output with RequireJS loaded *first*."""
    return (
        '<script src="' + REQUIREJS_SRC + '"></script>\n' + rendered_html
    )


def _goto_legacy(page, server):
    page.goto(server.url, wait_until="load")
    page.wait_for_selector(
        ".ai-assistant-empty, .ai-assistant-message", timeout=5000
    )


def test_requirejs_before_plugin_assets_has_no_console_errors(page, rendered_html):
    server = MockLMSServer(_legacy_smoke_html(rendered_html)).start()
    try:
        _goto_legacy(page, server)

        # RequireJS really loaded first and installed its AMD `define`.
        assert page.evaluate("typeof window.requirejs !== 'undefined'")
        assert page.evaluate("typeof window.define === 'function'")

        # No console/page errors: no RequireJS or global-initialization errors.
        assert page.errors == []

        # The vendored renderer/sanitizer still attached as globals (the
        # shipped template neutralizes AMD detection for exactly those two
        # scripts), so the plain browser script never relies on a missing
        # global under a legacy AMD loader.
        assert page.evaluate("typeof window.marked !== 'undefined'")
        assert page.evaluate("typeof window.DOMPurify !== 'undefined'")

        # The plugin container rendered and the plain script initialized:
        # with empty history the empty state is present.
        assert page.locator("#ai-assistant-root").count() == 1
        assert page.locator(".ai-assistant-empty").count() == 1
    finally:
        server.stop()
