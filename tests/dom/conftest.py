"""Browser seam (SPEC section 8, seam 4): the real assistant page in Chromium.

The page is the real fragment output (``AiAssistantTab.render_to_fragment``,
Django test settings, edx-platform faked by ``tests/fake_lms.py``) placed in a
document shaped like ``courseware/tab-view.html``, with the shipped
``static/`` CSS/JS. Every browser request is answered by ``LmsHttp`` through
Playwright's ``page.route``: the page, the static files, and mocked chat
endpoints whose assistant ``html`` comes from the real ``render_markdown``.
"""

import json
import os
from importlib import metadata
from urllib.parse import urlsplit

import pytest
from django.contrib.staticfiles import finders
from django.test import RequestFactory
from opaque_keys.edx.keys import CourseKey

from openedx_ai_assistant.errors import AssistantError
from openedx_ai_assistant.rendering import render_markdown
from tests import fake_lms

# Playwright's sync API runs an asyncio loop in the test thread; Django's
# async-safety guard would otherwise refuse the test's own ORM calls.
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

ORIGIN = "http://lms.test"
COURSE_ID = "course-v1:edX+Demo+2025"
COURSE_KEY = CourseKey.from_string(COURSE_ID)
PAGE_PATH = f"/courses/{COURSE_ID}/tab/ai_assistant/"
HISTORY_PATH = f"/ai_assistant/courses/{COURSE_ID}/history/"
ASK_PATH = f"/ai_assistant/courses/{COURSE_ID}/ask/"
RESET_PATH = f"/ai_assistant/courses/{COURSE_ID}/reset/"

SETTINGS = {
    "ai_assistant": {
        "base_url": "https://gateway.internal.example.com/v1",
        "model_name": "provider-model-id",
        "api_key": "sk-course-secret-value",
    }
}

CONTENT_TYPES = {".css": "text/css", ".js": "application/javascript"}


def user_message(content):
    return {"role": "user", "content": content}


def assistant_message(content):
    """An assistant message as the endpoints send it: sanitized HTML from the real renderer."""
    return {"role": "assistant", "content": content, "html": render_markdown(content)}


def answer_reply(question, answer):
    return 200, {"question": user_message(question), "answer": assistant_message(answer)}


def error_reply(code):
    error = AssistantError(code)
    return error.status, {"error": {"code": error.code, "message": error.message}}


class RecordedRequest:
    def __init__(self, request):
        self.method = request.method
        self.path = urlsplit(request.url).path
        self.headers = request.headers
        self.body = request.post_data


class LmsHttp:
    """The LMS as the browser sees it; chat replies are queued by the test.

    An ask or reset reply is ``(status, json)``, ``(status, text)``, ``"abort"``
    (network failure) or ``"hold"`` (kept pending until ``release_ask`` /
    ``release_reset``). A reset with no queued reply succeeds like the real
    endpoint. ``extra_files`` maps further paths to ``(content_type, body)``.
    """

    def __init__(self, page_html):
        self.page_html = page_html
        self.history_reply = (200, {"messages": []})
        self.ask_replies = []
        self.held_asks = []
        self.reset_replies = []
        self.held_resets = []
        self.extra_files = {}
        self.requests = []

    def requests_to(self, path):
        return [request for request in self.requests if request.path == path]

    def handle(self, route, request):
        recorded = RecordedRequest(request)
        self.requests.append(recorded)
        if recorded.path == PAGE_PATH:
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=self.page_html)
        elif recorded.path.startswith("/static/"):
            self._static(route, recorded.path[len("/static/"):])
        elif recorded.path == HISTORY_PATH and recorded.method == "GET":
            self._reply(route, self.history_reply)
        elif recorded.path == ASK_PATH and recorded.method == "POST":
            reply = self.ask_replies.pop(0)
            if reply == "hold":
                self.held_asks.append(route)
            else:
                self._reply(route, reply)
        elif recorded.path == RESET_PATH and recorded.method == "POST":
            reply = self.reset_replies.pop(0) if self.reset_replies else (200, {"messages": []})
            if reply == "hold":
                self.held_resets.append(route)
            else:
                self._reply(route, reply)
        elif recorded.path in self.extra_files:
            content_type, body = self.extra_files[recorded.path]
            route.fulfill(status=200, content_type=content_type, body=body)
        else:
            route.fulfill(status=404, body="")

    def release_ask(self, reply):
        self._reply(self.held_asks.pop(0), reply)

    def release_reset(self, reply):
        self._reply(self.held_resets.pop(0), reply)

    def _static(self, route, relative_path):
        found = finders.find(relative_path)
        if found is None:
            route.fulfill(status=404, body="")
            return
        with open(found, encoding="utf-8") as static_file:
            body = static_file.read()
        content_type = CONTENT_TYPES[os.path.splitext(relative_path)[1]]
        route.fulfill(status=200, content_type=content_type, body=body)

    @staticmethod
    def _reply(route, reply):
        if reply == "abort":
            route.abort("connectionfailed")
            return
        status, body = reply
        if isinstance(body, str):
            route.fulfill(status=status, content_type="text/html", body=body)
        else:
            route.fulfill(status=status, content_type="application/json", body=json.dumps(body))


def render_page(user, course_name="Demo Course", head_before="", body_after=""):
    """The tab page document: fragment head/body/foot in a ``tab-view.html``-like shell.

    ``head_before`` goes before the fragment's head resources (where the LMS
    puts its vendor scripts); ``body_after`` goes after the fragment's foot.
    """
    course = fake_lms.add_course(
        fake_lms.FakeCourse(id=COURSE_KEY, display_name=course_name, other_course_settings=SETTINGS)
    )
    (entry_point,) = [
        ep for ep in metadata.entry_points(group="openedx.course_tab") if ep.name == "ai_assistant"
    ]
    request = RequestFactory().get(PAGE_PATH)
    request.user = user
    fragment = entry_point.load()({}).render_to_fragment(request, course)
    return (
        "<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<title>AI Assistant</title>"
        f"{head_before}{fragment.head_html()}</head>"
        f"<body><main>{fragment.body_html()}</main>{fragment.foot_html()}{body_after}</body></html>"
    )


class AssistantPage:
    def __init__(self, page, lms, user):
        self.page = page
        self.lms = lms
        self.user = user
        self.page_errors = []
        self.console_errors = []
        page.on("pageerror", lambda error: self.page_errors.append(str(error)))
        page.on(
            "console",
            lambda message: self.console_errors.append(message.text) if message.type == "error" else None,
        )

    def open(self):
        self.page.route(f"{ORIGIN}/**", self.lms.handle)
        self.page.goto(ORIGIN + PAGE_PATH)

    @property
    def root(self):
        return self.page.locator("section.openedx-ai-assistant")

    @property
    def transcript(self):
        return self.page.locator(".openedx-ai-assistant__messages")

    @property
    def bubbles(self):
        return self.page.locator(
            ".openedx-ai-assistant__message--user, .openedx-ai-assistant__message--assistant"
        )

    @property
    def question(self):
        return self.page.get_by_label("Your question")

    @property
    def send(self):
        return self.page.get_by_role("button", name="Send")

    @property
    def new_conversation(self):
        return self.page.get_by_role("button", name="New conversation", exact=True)

    @property
    def confirm(self):
        return self.page.locator(".openedx-ai-assistant__confirm")

    @property
    def confirm_reset(self):
        return self.page.get_by_role("button", name="Start new conversation")

    @property
    def cancel_reset(self):
        return self.page.get_by_role("button", name="Cancel")

    @property
    def status(self):
        return self.page.locator(".openedx-ai-assistant__status")

    @property
    def error(self):
        return self.page.locator(".openedx-ai-assistant__error[role=alert]")


@pytest.fixture
def assistant(page, db, django_user_model):
    """An enrolled learner's assistant page with the mocked LMS; call ``open()`` after queuing replies."""
    learner = django_user_model.objects.create_user(username="learner")
    fake_lms.enroll(learner, COURSE_KEY)
    assistant_page = AssistantPage(page, LmsHttp(render_page(learner)), learner)
    yield assistant_page
    assert assistant_page.page_errors == []
