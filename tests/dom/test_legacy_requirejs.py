"""Legacy LMS smoke test: the assistant on a page that loads RequireJS first.

Legacy LMS pages load ``require.js`` (edx-platform ``package.json``
``requirejs`` 2.3.7) and ``RequireJS-namespace-undefine.js`` before page
assets (``lms/envs/common.py`` ``base_vendor_js``); other pages keep
RequireJS's ``define``/``require`` globals. In both cases the plugin must load
without console errors, without confusing RequireJS (an anonymous ``define``
would make the page's next ``require`` call fail) and without adding globals.

``require.js`` comes from the npm registry tarball, verified against a pinned
sha256 and cached in ``.cache/requirejs/``; the namespace shim is the
edx-platform file exported at ``EDX_PLATFORM_SHA`` by ``scripts/test.sh``
(``EDX_PLATFORM_BASELINE``). Missing inputs fail the test.
"""

import hashlib
import io
import os
import tarfile
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import expect

from tests.dom.conftest import answer_reply, render_page

REQUIREJS_VERSION = "2.3.7"
REQUIREJS_URL = f"https://registry.npmjs.org/requirejs/-/requirejs-{REQUIREJS_VERSION}.tgz"
REQUIREJS_SHA256 = "31f3330c978fb28684622fe71165dc946432cf0210b2ea8a1ca0233e70f2737d"
REQUIREJS_CACHE = Path(__file__).resolve().parents[2] / ".cache" / "requirejs"
NAMESPACE_UNDEFINE_PATH = "common/static/js/RequireJS-namespace-undefine.js"

JS = "application/javascript"


@pytest.fixture(scope="session")
def require_js():
    """``package/require.js`` from the pinned npm tarball."""
    tarball = REQUIREJS_CACHE / f"requirejs-{REQUIREJS_VERSION}.tgz"
    if not tarball.exists():
        REQUIREJS_CACHE.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(REQUIREJS_URL, timeout=60) as response:
            tarball.write_bytes(response.read())
    data = tarball.read_bytes()
    assert hashlib.sha256(data).hexdigest() == REQUIREJS_SHA256, f"unexpected {tarball}"
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        return archive.extractfile("package/require.js").read().decode("utf-8")


@pytest.fixture(scope="session")
def namespace_undefine_js():
    """edx-platform's ``RequireJS-namespace-undefine.js`` at ``EDX_PLATFORM_SHA``."""
    baseline = os.environ.get("EDX_PLATFORM_BASELINE")
    assert baseline, "EDX_PLATFORM_BASELINE is not set (run scripts/test.sh)"
    return (Path(baseline) / NAMESPACE_UNDEFINE_PATH).read_text(encoding="utf-8")


# Runs after the plugin, like the LMS page scripts that call require() later.
PAGE_REQUIRE_CALL = """<script>
(window.require || window.RequireJS.require)([], function () { window.__legacyRequireDone = true; });
</script>"""


@pytest.mark.parametrize("namespaced", [False, True], ids=["requirejs-globals", "requirejs-namespaced"])
def test_assistant_works_after_requirejs_without_console_errors(
    assistant, require_js, namespace_undefine_js, namespaced
):
    head_before = '<script src="/legacy/require.js"></script>'
    if namespaced:
        head_before += '<script src="/legacy/RequireJS-namespace-undefine.js"></script>'
    head_before += "<script>window.__globalsBefore = Object.keys(window);</script>"
    assistant.lms.extra_files = {
        "/legacy/require.js": (JS, require_js),
        "/legacy/RequireJS-namespace-undefine.js": (JS, namespace_undefine_js),
    }
    assistant.lms.page_html = render_page(
        assistant.user, head_before=head_before, body_after=PAGE_REQUIRE_CALL
    )
    assistant.lms.ask_replies.append(answer_reply("Does it work?", "It **works**."))

    assistant.open()

    expect(assistant.transcript).to_have_text("No messages yet. Ask your first question below.")
    assistant.question.fill("Does it work?")
    assistant.send.click()
    expect(assistant.bubbles).to_have_text(["Does it work?", "It works."])
    assistant.page.wait_for_function("window.__legacyRequireDone === true")
    loader = "window.RequireJS" if namespaced else "window"
    assert assistant.page.evaluate(f"typeof {loader}.define") == "function"
    new_globals = assistant.page.evaluate(
        "window.__globalsBefore && Object.keys(window).filter("
        "key => !window.__globalsBefore.includes(key) && !key.startsWith('__'))"
    )
    assert new_globals == []
    assert assistant.console_errors == []
    assert assistant.page_errors == []
