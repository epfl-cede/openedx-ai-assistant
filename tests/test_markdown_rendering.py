"""Assistant Markdown -> sanitized HTML, as delivered by the history and ask endpoints.

Assistant messages carry ``html``: the model's Markdown rendered and sanitized
on the server (the browser inserts only this HTML; user text stays text).
User messages carry no ``html``. Malicious model output (scripts, event
handlers, ``javascript:`` / ``data:`` URLs, embedded documents) never survives.
Expected HTML strings are written out by hand; the sanitizer is additionally
checked structurally by parsing the returned HTML.
"""

import json
import subprocess
import sys
from html.parser import HTMLParser

import pytest
from opaque_keys.edx.keys import CourseKey

from tests import fake_lms

COURSE_ID = "course-v1:edX+Render+2025"
COURSE_KEY = CourseKey.from_string(COURSE_ID)
SETTINGS = {
    "ai_assistant": {
        "base_url": "https://gateway.example.com/v1",
        "model_name": "provider-model-id",
        "include_course_overview": False,
    }
}

ALLOWED_URL_SCHEMES = ("http:", "https:", "mailto:")

pytestmark = pytest.mark.django_db


@pytest.fixture
def learner_client(client, django_user_model):
    user = django_user_model.objects.create_user(username="learner")
    fake_lms.add_course(fake_lms.FakeCourse(id=COURSE_KEY, other_course_settings=SETTINGS))
    fake_lms.enroll(user, COURSE_KEY)
    client.force_login(user)
    return client


def ask(client, question):
    response = client.post(
        f"/ai_assistant/courses/{COURSE_ID}/ask/",
        data=json.dumps({"question": question}),
        content_type="application/json",
    )
    assert response.status_code == 200
    return response.json()


def history_messages(client):
    response = client.get(f"/ai_assistant/courses/{COURSE_ID}/history/")
    assert response.status_code == 200
    return response.json()["messages"]


def answer_html(client, gateway, markdown_text):
    gateway.queue_answer(markdown_text)
    return ask(client, "Please answer.")["answer"]["html"]


class _Elements(HTMLParser):
    """Every start tag with its attributes, in document order."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    handle_startendtag = handle_starttag


def elements(html):
    return _Elements(html).elements


# --- the HTTP contract: assistant messages have html, user messages do not ---------


def test_ask_answer_carries_rendered_html_next_to_the_raw_markdown(learner_client, gateway):
    gateway.queue_answer("**Mitochondria** make *ATP*.")

    body = ask(learner_client, "What do mitochondria do?")

    assert body["answer"] == {
        "role": "assistant",
        "content": "**Mitochondria** make *ATP*.",
        "html": "<p><strong>Mitochondria</strong> make <em>ATP</em>.</p>",
    }


def test_ask_question_has_no_html_even_when_it_contains_markup(learner_client, gateway):
    body = ask(learner_client, "<b>Is this bold?</b> **or this?**")

    assert body["question"] == {"role": "user", "content": "<b>Is this bold?</b> **or this?**"}


def test_history_renders_assistant_messages_and_leaves_user_messages_as_text(learner_client, gateway):
    gateway.queue_answer("1. Light\n2. Water")
    ask(learner_client, "<i>What</i> does photosynthesis need?")

    assert history_messages(learner_client) == [
        {"role": "user", "content": "<i>What</i> does photosynthesis need?"},
        {
            "role": "assistant",
            "content": "1. Light\n2. Water",
            "html": "<ol>\n<li>Light</li>\n<li>Water</li>\n</ol>",
        },
    ]


def test_history_html_matches_the_ask_html(learner_client, gateway):
    answer = answer_html(learner_client, gateway, "Use `print()` in **Python**.")

    assert history_messages(learner_client)[-1]["html"] == answer


# --- Markdown rendering -----------------------------------------------------------


@pytest.mark.parametrize(
    ("markdown_text", "expected_html"),
    [
        ("Plain answer.", "<p>Plain answer.</p>"),
        ("a < b & c > d", "<p>a &lt; b &amp; c &gt; d</p>"),
        ("# Heading\n\nText", "<h1>Heading</h1>\n<p>Text</p>"),
        ("- one\n- two", "<ul>\n<li>one</li>\n<li>two</li>\n</ul>"),
        ("Call `len(x)`.", "<p>Call <code>len(x)</code>.</p>"),
        (
            "```\nif a < b:\n    pass\n```",
            "<pre><code>if a &lt; b:\n    pass\n</code></pre>",
        ),
        ("> Quoted", "<blockquote>\n<p>Quoted</p>\n</blockquote>"),
        (
            "| a | b |\n|---|---|\n| 1 | 2 |",
            "<table>\n<thead>\n<tr>\n<th>a</th>\n<th>b</th>\n</tr>\n</thead>\n"
            "<tbody>\n<tr>\n<td>1</td>\n<td>2</td>\n</tr>\n</tbody>\n</table>",
        ),
        (
            "See [the docs](https://docs.example.com/guide).",
            '<p>See <a href="https://docs.example.com/guide" rel="noopener noreferrer nofollow">'
            "the docs</a>.</p>",
        ),
    ],
    ids=["paragraph", "escaped-text", "heading", "list", "inline-code", "fenced-code", "quote", "table", "link"],
)
def test_assistant_markdown_is_rendered(learner_client, gateway, markdown_text, expected_html):
    assert answer_html(learner_client, gateway, markdown_text) == expected_html


# --- sanitization -----------------------------------------------------------------


MALICIOUS_ANSWERS = {
    "script-tag": "Hello <script>alert('xss')</script> world",
    "script-block": "<script>\ndocument.cookie\n</script>",
    "img-onerror": '<img src="x" onerror="alert(1)">',
    "svg-onload": '<svg onload="alert(1)"><circle r="1"/></svg>',
    "inline-handler": '<p onclick="alert(1)" onmouseover="alert(2)">Click</p>',
    "style-attribute": '<p style="position:fixed;top:0">Overlay</p>',
    "style-tag": "<style>body { display: none }</style>Text",
    "iframe": '<iframe src="https://evil.example.com"></iframe>',
    "object-embed": '<object data="x.swf"></object><embed src="x.swf">',
    "form": '<form action="https://evil.example.com"><input name="password"><button>Go</button></form>',
    "markdown-javascript-link": "[click me](javascript:alert(1))",
    "html-javascript-link": '<a href="javascript:alert(1)">click me</a>',
    "mixed-case-javascript-link": '<a href="JaVaScRiPt:alert(1)">click me</a>',
    "entity-obfuscated-javascript-link": '<a href="java&#x09;script:alert(1)">click me</a>',
    "markdown-data-link": "[open](data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==)",
    "html-data-link": '<a href="data:text/html,<script>alert(1)</script>">open</a>',
    "markdown-image-data": "![x](data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=)",
    "markdown-image-tracker": "![x](https://evil.example.com/track?c=secret)",
    "vbscript-link": '<a href="vbscript:msgbox(1)">x</a>',
    "meta-refresh": '<meta http-equiv="refresh" content="0;url=https://evil.example.com">',
    "base-tag": '<base href="https://evil.example.com/">',
    "link-target": '<a href="https://example.com" target="_top" rel="opener">x</a>',
}


@pytest.mark.parametrize("markdown_text", MALICIOUS_ANSWERS.values(), ids=MALICIOUS_ANSWERS.keys())
def test_malicious_assistant_output_is_sanitized(learner_client, gateway, markdown_text):
    html = answer_html(learner_client, gateway, markdown_text)
    lowered = html.lower()

    for tag, attributes in elements(html):
        assert tag in {"p", "a", "strong", "em", "code", "pre", "ul", "ol", "li", "br"}, html
        assert not any(name.startswith("on") for name in attributes), html
        assert "style" not in attributes and "target" not in attributes, html
        if tag == "a" and "href" in attributes:
            assert attributes["href"].lower().startswith(ALLOWED_URL_SCHEMES), html
            assert attributes["rel"] == "noopener noreferrer nofollow", html
    for fragment in ("<script", "alert(", "document.cookie", "javascript:", "data:", "vbscript:", "display: none"):
        assert fragment not in lowered, html


def test_safe_text_around_removed_markup_is_kept(learner_client, gateway):
    html = answer_html(learner_client, gateway, "Hello <script>alert('xss')</script> world")

    assert html == "<p>Hello  world</p>"


def test_mailto_and_http_links_are_kept(learner_client, gateway):
    html = answer_html(learner_client, gateway, "[Mail](mailto:staff@example.com) or [site](http://example.com)")

    assert [attributes["href"] for tag, attributes in elements(html) if tag == "a"] == [
        "mailto:staff@example.com",
        "http://example.com",
    ]


def test_stored_content_keeps_the_raw_model_text(learner_client, gateway):
    raw = "Hello <script>alert('xss')</script> world"
    gateway.queue_answer(raw)
    ask(learner_client, "Say hello.")

    assert history_messages(learner_client)[-1]["content"] == raw


# --- the renderer the DOM suite uses ----------------------------------------------


def test_render_markdown_is_the_html_the_endpoints_deliver(learner_client, gateway):
    from openedx_ai_assistant.rendering import render_markdown

    text = "## Steps\n\n1. **Mix**\n2. [Read](https://example.com) <img src=x onerror=alert(1)>"

    assert answer_html(learner_client, gateway, text) == render_markdown(text)


def test_render_markdown_needs_no_django_or_lms():
    """``rendering`` is importable without Django settings or edx-platform (plan D1)."""
    probe = (
        "import sys\n"
        "from openedx_ai_assistant.rendering import render_markdown\n"
        "print(render_markdown('*hi*'))\n"
        "print([m for m in sys.modules if m == 'django' or m.startswith(('django.', 'openedx_ai_assistant.lms'))])\n"
    )

    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True)

    assert result.stdout.splitlines() == ["<p><em>hi</em></p>", "[]"]
