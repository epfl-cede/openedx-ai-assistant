"""Chromium tests of the real shipped assistant template and static assets."""

import json
import time
from pathlib import Path

import pytest
from django.template.loader import render_to_string
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "openedx_ai_assistant" / "static"
HISTORY_URL = "/courses/course-v1:Example+Course+2026/ai-assistant/history/"
ASK_URL = "/courses/course-v1:Example+Course+2026/ai-assistant/ask/"
RESET_URL = "/courses/course-v1:Example+Course+2026/ai-assistant/reset/"


def document(requirejs=False):
    fragment = render_to_string(
        "openedx_ai_assistant/assistant.html",
        {
            "course_name": "Responsible Computing",
            "course_org": "Example University",
            "history_url": HISTORY_URL,
            "ask_url": ASK_URL,
            "reset_url": RESET_URL,
        },
    )
    legacy = (
        "<script>window.define=function(){};window.define.amd={};"
        "window.requirejs=function(){};window.require=window.requirejs;</script>"
        if requirejs
        else ""
    )
    return f"""<!doctype html><html><head><meta charset="utf-8">
      <meta name="viewport" content="width=device-width,initial-scale=1">
      <title>AI Assistant</title>
      <link rel="stylesheet" href="/static/openedx_ai_assistant/vendor/katex/katex.min.css">
      <link rel="stylesheet" href="/static/openedx_ai_assistant/assistant.css">
      {legacy}</head><body>{fragment}
      <script src="/static/openedx_ai_assistant/vendor/katex/katex.min.js"></script>
      <script src="/static/openedx_ai_assistant/vendor/markdown.js"></script>
      <script src="/static/openedx_ai_assistant/assistant.js"></script>
      </body></html>"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch()
        yield instance
        instance.close()


@pytest.fixture
def page(browser):
    page = browser.new_page(viewport={"width": 1100, "height": 760})
    errors = []
    console_errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "console",
        lambda message: (
            console_errors.append(message.text) if message.type == "error" else None
        ),
    )

    def asset(route):
        relative = route.request.url.split("/static/", 1)[1].split("?", 1)[0]
        path = STATIC / relative
        content_type = "text/css" if path.suffix == ".css" else "text/javascript"
        route.fulfill(path=str(path), content_type=content_type)

    page.route("**/static/**", asset)
    page.ui_errors = errors
    page.console_errors = console_errors
    yield page
    page.close()


def load(page, history=None, requirejs=False):
    page.route(
        "**" + HISTORY_URL,
        lambda route: route.fulfill(json={"messages": history or []}),
    )
    page.route(
        "http://assistant.test/",
        lambda route: route.fulfill(body=document(requirejs), content_type="text/html"),
    )
    page.goto("http://assistant.test/")
    expect(page.locator(".ai-assistant")).to_be_visible()


def test_history_send_failure_reload_and_reset_using_shipped_assets(page):
    history = [
        {"role": "user", "content": "Earlier student question"},
        {"role": "assistant", "content": "Earlier **assistant** answer"},
    ]
    load(page, history)
    expect(page.locator(".ai-assistant-message")).to_have_count(2)
    expect(page.get_by_text("Earlier student question", exact=True)).to_be_visible()
    expect(page.locator(".ai-assistant-message.assistant strong")).to_have_text(
        "assistant"
    )
    assert page.locator(".ai-assistant-empty").count() == 0

    def succeed(route):
        time.sleep(1)
        route.fulfill(json={"question": "New question", "answer": "A useful answer"})

    page.route("**" + ASK_URL, succeed)
    question = page.get_by_label("Ask AI Assistant")
    question.fill("New question")
    during_success = question.evaluate("""element => {
      element.form.requestSubmit();
      const root = element.closest('.ai-assistant');
      return {
        messages: root.querySelectorAll('.ai-assistant-message').length,
        lastMessage: root.querySelector('.ai-assistant-message:last-child .ai-assistant-message-body').textContent,
        questionValue: element.value,
        questionDisabled: element.disabled,
        sendDisabled: root.querySelector('.ai-assistant-send').disabled
      };
    }""")
    assert during_success == {
        "messages": 3,
        "lastMessage": "New question",
        "questionValue": "",
        "questionDisabled": True,
        "sendDisabled": True,
    }
    expect(page.locator(".ai-assistant-message")).to_have_count(4)
    expect(page.get_by_text("A useful answer", exact=True)).to_be_visible()
    expect(question).to_have_value("")
    expect(question).to_be_enabled()
    expect(question).to_be_focused()

    page.unroute("**" + ASK_URL)

    def fail(route):
        time.sleep(1)
        route.fulfill(
            status=502,
            json={
                "error": "connection",
                "message": "The assistant is temporarily unavailable.",
            },
        )

    page.route("**" + ASK_URL, fail)
    question.fill("Question to retry")
    during_failure = question.evaluate("""element => {
      element.form.requestSubmit();
      const root = element.closest('.ai-assistant');
      return {
        messages: root.querySelectorAll('.ai-assistant-message').length,
        lastMessage: root.querySelector('.ai-assistant-message:last-child .ai-assistant-message-body').textContent,
        questionValue: element.value,
        questionDisabled: element.disabled
      };
    }""")
    assert during_failure == {
        "messages": 5,
        "lastMessage": "Question to retry",
        "questionValue": "",
        "questionDisabled": True,
    }
    expect(page.get_by_role("alert")).to_contain_text("temporarily unavailable")
    expect(question).to_have_value("Question to retry")
    expect(question).to_be_enabled()
    expect(question).to_be_focused()
    expect(page.get_by_text("Question to retry", exact=True)).to_have_count(0)
    expect(page.locator(".ai-assistant-message")).to_have_count(4)

    page.once("dialog", lambda dialog: dialog.dismiss())
    page.get_by_role("button", name="New conversation").click()
    expect(page.locator(".ai-assistant-message")).to_have_count(4)
    page.route("**" + RESET_URL, lambda route: route.fulfill(json={"messages": []}))
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="New conversation").click()
    expect(page.locator(".ai-assistant-empty")).to_be_visible()
    expect(page.locator(".ai-assistant-message")).to_have_count(0)

    page.reload()
    expect(page.locator(".ai-assistant-message")).to_have_count(2)
    expect(page.get_by_text("Earlier student question", exact=True)).to_be_visible()
    assert page.ui_errors == []


def test_empty_accessible_layout_and_history_failure(page):
    load(page)

    expect(page.get_by_role("log", name="Conversation")).to_have_attribute(
        "aria-live", "polite"
    )
    expect(page.get_by_role("log", name="Conversation")).to_have_attribute(
        "aria-busy", "false"
    )
    expect(page.get_by_role("status")).to_be_visible()
    expect(page.locator(".ai-assistant-limits")).to_contain_text("50 messages")
    expect(page.locator(".ai-assistant-limits")).to_contain_text("20 messages")
    expect(page.locator(".ai-assistant-history-warning")).to_be_hidden()
    expect(page.get_by_role("button", name="New conversation")).to_be_enabled()
    assert page.get_by_label("Ask AI Assistant").get_attribute("maxlength") is None
    expect(page.locator(".ai-assistant-empty")).to_contain_text("No messages yet")

    page.set_viewport_size({"width": 375, "height": 667})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    question_height = page.get_by_label("Ask AI Assistant").bounding_box()["height"]
    page.get_by_label("Ask AI Assistant").evaluate(
        "element => { element.style.height = (element.offsetHeight + 100) + 'px'; }"
    )
    assert (
        page.get_by_label("Ask AI Assistant").bounding_box()["height"] > question_height
    )
    page.unroute("**" + HISTORY_URL)
    page.route("**" + HISTORY_URL, lambda route: route.fulfill(status=502, json={}))
    page.reload()
    expect(page.get_by_role("alert")).to_contain_text("temporarily unavailable")
    expect(page.get_by_role("button", name="Send")).to_be_enabled()


def test_history_cap_warning_and_oldest_exchange_pruning(page):
    history = []
    for number in range(1, 25):
        history.extend(
            [
                {"role": "user", "content": f"Question {number}"},
                {"role": "assistant", "content": f"Answer {number}"},
            ]
        )
    load(page, history)

    warning = page.locator(".ai-assistant-history-warning")
    expect(warning).to_be_visible()
    expect(warning).to_contain_text("Almost at the history limit")
    expect(page.locator(".ai-assistant-message")).to_have_count(48)

    def answer(route):
        question = json.loads(route.request.post_data)["question"]
        route.fulfill(json={"question": question, "answer": f"Answer to {question}"})

    page.route("**" + ASK_URL, answer)
    question = page.get_by_label("Ask AI Assistant")
    question.fill("Question 25")
    page.get_by_role("button", name="Send").click()

    expect(page.locator(".ai-assistant-message")).to_have_count(50)
    expect(page.get_by_text("Question 1", exact=True)).to_be_visible()
    expect(warning).to_contain_text("History limit reached")

    question.fill("Question 26")
    page.get_by_role("button", name="Send").click()

    expect(page.locator(".ai-assistant-message")).to_have_count(50)
    expect(page.get_by_text("Question 1", exact=True)).to_have_count(0)
    expect(page.get_by_text("Answer 1", exact=True)).to_have_count(0)
    expect(page.get_by_text("Question 2", exact=True)).to_be_visible()
    expect(page.get_by_text("Question 26", exact=True)).to_be_visible()
    expect(page.get_by_text("Answer to Question 26", exact=True)).to_be_visible()
    expect(warning).to_contain_text("permanently remove the oldest exchange")
    assert page.ui_errors == []


def test_oversized_question_is_rejected_before_any_request(page):
    load(page)
    requests = []
    page.route(
        "**" + ASK_URL,
        lambda route: requests.append(route.request) or route.fulfill(json={}),
    )

    question = page.get_by_label("Ask AI Assistant")
    question.fill("x" * 4001)
    page.get_by_role("button", name="Send").click()

    expect(page.get_by_role("alert")).to_contain_text("1 to 4000")
    assert requests == []
    expect(question).to_have_value("x" * 4001)


def test_keyboard_loading_one_flight_and_csrf(page):
    load(page)
    question = page.get_by_label("Ask AI Assistant")
    question.fill("First line")
    question.press("Shift+Enter")
    question.press_sequentially("Second line")
    assert "\n" in question.input_value()

    requests = []

    def answer(route):
        requests.append(
            {
                "body": json.loads(route.request.post_data),
                "csrf": route.request.headers.get("x-csrftoken"),
            }
        )
        time.sleep(1)
        route.fulfill(json={"question": "First line\nSecond line", "answer": "Done"})

    page.route("**" + ASK_URL, answer)
    page.context.add_cookies(
        [
            {
                "name": "csrftoken",
                "value": "test-csrf-token",
                "url": "http://assistant.test/",
            }
        ]
    )
    during_request = question.evaluate("""element => {
      element.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'Enter', bubbles: true, cancelable: true
      }));
      const root = element.closest('.ai-assistant');
      return {
        sendDisabled: root.querySelector('.ai-assistant-send').disabled,
        resetDisabled: root.querySelector('.ai-assistant-new').disabled,
        questionDisabled: element.disabled,
        questionValue: element.value,
        messages: root.querySelectorAll('.ai-assistant-message').length,
        status: root.querySelector('.ai-assistant-status').textContent
      };
    }""")
    assert during_request["sendDisabled"] is True
    assert during_request["resetDisabled"] is True
    assert during_request["questionDisabled"] is True
    assert during_request["questionValue"] == ""
    assert during_request["messages"] == 1
    assert "answering" in during_request["status"]
    question.evaluate(
        "element => element.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cancelable: true}))"
    )
    expect(page.get_by_text("Done", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Send")).to_be_enabled()
    assert requests == [
        {
            "body": {"question": "First line\nSecond line"},
            "csrf": "test-csrf-token",
        }
    ]


def test_assistant_details_and_summary_are_collapsible(page):
    assistant = (
        "Before\n\n<details>\n<summary>Part i) **explained**</summary>\n\n"
        "The **error** is dividing by zero.\n\n</details>\n\nAfter"
    )
    load(page, [{"role": "assistant", "content": assistant}])

    details = page.locator(".ai-assistant-message.assistant details")
    summary = details.locator("summary")
    explanation = details.locator("p")
    expect(details).not_to_have_attribute("open", "")
    expect(summary).to_be_visible()
    expect(summary.locator("strong")).to_have_text("explained")
    expect(explanation).not_to_be_visible()
    expect(explanation.locator("strong")).to_have_text("error")

    summary.click()
    expect(details).to_have_attribute("open", "")
    expect(explanation).to_be_visible()
    expect(page.get_by_text("After", exact=True)).to_be_visible()
    assert page.ui_errors == []


def test_tex_math_is_typeset_and_code_remains_literal(page):
    inline = (
        r"The Error: The argument incorrectly groups terms in an infinite sum: "
        r"$(1 - 1) + (1 - 1) + \ldots = 0$. Compare $a * b * c$."
    )
    display = "$$\n" + r"\int_0^1 x^2\,dx = \frac{1}{3}" + "\n$$"
    load(
        page,
        [
            {
                "role": "assistant",
                "content": (
                    inline
                    + "\n\nPrice: $5 and $10."
                    + "\n\nInline $$a^2+b^2=c^2$$."
                    + "\n\n"
                    + display
                    + "\n\n`$not_math$`"
                ),
            }
        ],
    )

    messages = page.locator(".ai-assistant-message.assistant")
    expect(messages.locator(".katex")).to_have_count(4)
    expect(messages.locator(".katex-display")).to_have_count(2)
    expect(messages.locator(".katex-mathml math")).to_have_count(4)
    expect(messages.locator("em")).to_have_count(0)
    expect(messages.locator("code")).to_have_text("$not_math$")
    expect(messages.locator("code .katex")).to_have_count(0)
    expect(messages).to_contain_text("The Error")
    expect(messages).to_contain_text("Price: $5 and $10.")
    assert page.ui_errors == []


def test_parenthesized_tex_math_is_typeset(page):
    load(
        page,
        [
            {
                "role": "assistant",
                "content": (
                    r"Topology in \(\mathbb{R}^n\)."
                    "\n\n"
                    r"\[\int_0^1 x^2\,dx = \frac{1}{3}\]"
                    "\n\n"
                    r"`\(not_math\)`"
                ),
            }
        ],
    )

    messages = page.locator(".ai-assistant-message.assistant")
    expect(messages.locator(".katex")).to_have_count(2)
    expect(messages.locator(".katex-display")).to_have_count(1)
    expect(messages.locator(".katex-mathml math")).to_have_count(2)
    expect(messages.locator("code")).to_have_text(r"\(not_math\)")
    expect(messages.locator("code .katex")).to_have_count(0)
    expect(messages).not_to_contain_text(r"\(\mathbb{R}^n\)")
    assert page.ui_errors == []


def test_student_html_and_assistant_markdown_are_safely_rendered(page):
    student = '<img src=x onerror="window.studentInjected=true">Student <b>text</b>'
    assistant = (
        '<img src=x onerror="window.assistantInjected=true">'
        "<script>window.scriptInjected=true</script>"
        "**Safe emphasis** [bad](javascript:window.urlInjected=true) "
        "[good](https://example.com/reference)"
    )
    load(
        page,
        [
            {"role": "user", "content": student},
            {"role": "assistant", "content": assistant},
        ],
    )

    expect(
        page.locator(".ai-assistant-message.user .ai-assistant-message-body")
    ).to_have_text(student)
    expect(page.locator(".ai-assistant-message.assistant strong")).to_have_text(
        "Safe emphasis"
    )
    assert (
        page.locator(
            ".ai-assistant-conversation img, .ai-assistant-conversation script"
        ).count()
        == 0
    )
    assert page.locator(".ai-assistant-message.assistant a").count() == 1
    safe_link = page.get_by_role("link", name="good")
    expect(safe_link).to_have_attribute("href", "https://example.com/reference")
    expect(safe_link).to_have_attribute("rel", "noopener noreferrer")
    expect(
        page.get_by_text("bad (javascript:window.urlInjected=true)", exact=False)
    ).to_be_visible()
    assert page.evaluate(
        "[window.studentInjected, window.assistantInjected, window.scriptInjected, window.urlInjected]"
    ) == [None, None, None, None]
    assert page.ui_errors == []


def test_requirejs_legacy_smoke_and_idempotent_assets(page):
    load(page, requirejs=True)
    expect(page.get_by_role("button", name="Send")).to_be_enabled()
    page.add_script_tag(path=str(STATIC / "openedx_ai_assistant" / "assistant.js"))
    expect(page.locator(".ai-assistant-empty")).to_have_count(1)
    expect(page.locator(".ai-assistant")).to_have_attribute(
        "data-ai-assistant-initialized", "true"
    )
    assert page.ui_errors == []
    assert page.console_errors == []
