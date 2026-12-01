"""The assistant page: ``AiAssistantTab.render_to_fragment``, as the LMS course-tab view calls it.

``CourseTabView`` (``lms/djangoapps/courseware/views/views.py``) renders a tab
page with ``tab.render_to_fragment(request, course)`` and places the fragment's
``head_html()``, ``body_html()`` and ``foot_html()`` into ``courseware/tab-view.html``.
An ``Http404`` raised by the fragment is re-raised by its ``handle_exceptions``.
The tab class comes from the ``openedx.course_tab`` entry point; edx-platform is
the source-verified fake installed by ``tests/conftest.py``.
"""

from html.parser import HTMLParser
from importlib import metadata

import pytest
from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.contrib.staticfiles import finders
from django.http import Http404
from django.test import Client, RequestFactory
from opaque_keys.edx.keys import CourseKey

from tests import fake_lms

COURSE_ID = "course-v1:edX+Demo+2025"
COURSE_KEY = CourseKey.from_string(COURSE_ID)
OTHER_COURSE_KEY = CourseKey.from_string("course-v1:edX+Other+2025")

API_KEY = "sk-course-secret-value"
BASE_URL = "https://gateway.internal.example.com/v1"
MODEL_NAME = "provider-model-id-7"
CONTEXT_TEXT = "Course-team prompt that stays server side."

COMPLETE_SETTINGS = {
    "ai_assistant": {
        "base_url": BASE_URL,
        "model_name": MODEL_NAME,
        "api_key": API_KEY,
        "max_tokens": 321,
        "context_text": CONTEXT_TEXT,
    }
}

pytestmark = pytest.mark.django_db


@pytest.fixture
def tab():
    (entry_point,) = [
        ep
        for ep in metadata.entry_points(group="openedx.course_tab")
        if ep.name == "ai_assistant"
    ]
    return entry_point.load()({})


@pytest.fixture
def make_user(django_user_model):
    def make(username="learner", **fields):
        return django_user_model.objects.create_user(username=username, **fields)

    return make


@pytest.fixture
def learner(make_user):
    user = make_user()
    fake_lms.enroll(user, COURSE_KEY)
    return user


def add_course(course_key=COURSE_KEY, other_course_settings=COMPLETE_SETTINGS, **fields):
    return fake_lms.add_course(
        fake_lms.FakeCourse(id=course_key, other_course_settings=other_course_settings, **fields)
    )


def tab_request(user):
    request = RequestFactory().get(f"/courses/{COURSE_ID}/tab/ai_assistant/")
    request.user = user
    return request


def page_html(fragment):
    """Everything the tab page receives from the fragment."""
    return fragment.head_html() + fragment.body_html() + fragment.foot_html()


class Element:
    def __init__(self, tag, attrs, parent):
        self.tag = tag
        self.attrs = dict(attrs)
        self.parent = parent
        self.children = []
        self.text_parts = []

    @property
    def text(self):
        parts = list(self.text_parts)
        for child in self.children:
            parts.append(child.text)
        return " ".join(" ".join(parts).split())

    def iter(self):
        yield self
        for child in self.children:
            yield from child.iter()


class Tree(HTMLParser):
    VOID = {"input", "br", "hr", "img", "meta", "link"}

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = Element("#root", [], None)
        self.current = self.root
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        element = Element(tag, attrs, self.current)
        self.current.children.append(element)
        if tag not in self.VOID:
            self.current = element

    def handle_endtag(self, tag):
        node = self.current
        while node is not self.root and node.tag != tag:
            node = node.parent
        if node is not self.root:
            self.current = node.parent

    def handle_data(self, data):
        self.current.text_parts.append(data)

    def find_all(self, tag=None, **attrs):
        return [
            element
            for element in self.root.iter()
            if (tag is None or element.tag == tag)
            and all(element.attrs.get(name) == value for name, value in attrs.items())
        ]

    def find(self, tag=None, **attrs):
        (element,) = self.find_all(tag, **attrs)
        return element


def assistant_root(fragment):
    return Tree(fragment.body_html()).find(**{"class": "openedx-ai-assistant"})


# --- rendered page ----------------------------------------------------------------


def test_tab_renders_the_assistant_page_for_an_enrolled_learner(tab, learner):
    course = add_course()

    fragment = tab.render_to_fragment(tab_request(learner), course)

    root = assistant_root(fragment)
    assert root.attrs["data-history-url"] == f"/ai_assistant/courses/{COURSE_ID}/history/"
    assert root.attrs["data-ask-url"] == f"/ai_assistant/courses/{COURSE_ID}/ask/"
    assert root.attrs["data-reset-url"] == f"/ai_assistant/courses/{COURSE_ID}/reset/"


@pytest.mark.parametrize("member", ["course staff", "global staff"])
def test_tab_renders_for_staff_who_are_not_enrolled(tab, make_user, member):
    course = add_course()
    if member == "course staff":
        user = make_user("instructor")
        fake_lms.make_staff(user, COURSE_KEY)
    else:
        user = make_user("staff", is_staff=True)

    fragment = tab.render_to_fragment(tab_request(user), course)

    assert assistant_root(fragment).attrs["data-ask-url"] == f"/ai_assistant/courses/{COURSE_ID}/ask/"


def test_page_carries_a_csrf_token_accepted_by_the_chat_posts(tab, learner):
    course = add_course()
    request = tab_request(learner)

    fragment = tab.render_to_fragment(request, course)

    token = assistant_root(fragment).attrs["data-csrf-token"]
    client = Client(enforce_csrf_checks=True)
    client.force_login(learner)
    # The CSRF cookie the tab page response sets (``CourseTabView`` is ``ensure_csrf_cookie``).
    client.cookies[settings.CSRF_COOKIE_NAME] = request.META["CSRF_COOKIE"]
    reset_url = assistant_root(fragment).attrs["data-reset-url"]
    assert client.post(reset_url).status_code == 403
    assert client.post(reset_url, HTTP_X_CSRFTOKEN=token).json() == {"messages": []}


def test_page_loads_the_shipped_stylesheet_and_script(tab, learner):
    course = add_course()

    fragment = tab.render_to_fragment(tab_request(learner), course)

    head = Tree(fragment.head_html())
    foot = Tree(fragment.foot_html())
    (stylesheet,) = head.find_all("link", rel="stylesheet")
    (script,) = foot.find_all("script")
    assert stylesheet.attrs["href"] == "/static/openedx_ai_assistant/assistant.css"
    assert script.attrs["src"] == "/static/openedx_ai_assistant/assistant.js"
    assert finders.find("openedx_ai_assistant/assistant.css") is not None
    assert finders.find("openedx_ai_assistant/assistant.js") is not None


def test_page_has_no_inline_script(tab, learner):
    course = add_course()

    fragment = tab.render_to_fragment(tab_request(learner), course)

    scripts = Tree(page_html(fragment)).find_all("script")
    assert scripts and all(script.attrs.get("src") and not script.text for script in scripts)
    assert all(
        not name.startswith("on")
        for element in Tree(fragment.body_html()).root.iter()
        for name in element.attrs
    )


def test_page_names_the_assistant_and_the_course(tab, learner):
    course = add_course(display_name="Linear Algebra I")

    fragment = tab.render_to_fragment(tab_request(learner), course)

    root = assistant_root(fragment)
    (heading,) = [element for element in root.iter() if element.tag in {"h1", "h2", "h3"}]
    assert heading.text == "AI Assistant"
    assert "Linear Algebra I" in root.text


def test_course_name_is_escaped(tab, learner):
    course = add_course(display_name='<script>alert("x")</script> & <b>Co</b>')

    fragment = tab.render_to_fragment(tab_request(learner), course)

    body = fragment.body_html()
    assert "<script>alert" not in body
    assert "<b>Co</b>" not in body
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; &lt;b&gt;Co&lt;/b&gt;" in body


def test_question_field_and_buttons_are_labelled(tab, learner):
    course = add_course()

    fragment = tab.render_to_fragment(tab_request(learner), course)

    tree = Tree(fragment.body_html())
    form = tree.find("form")
    (textarea,) = [element for element in form.iter() if element.tag == "textarea"]
    label = tree.find("label", **{"for": textarea.attrs["id"]})
    assert label.text == "Your question"
    # No maxlength: the browser would silently cut an oversized question (SPEC section 4: rejected, never truncated).
    assert "maxlength" not in textarea.attrs
    assert "required" in textarea.attrs
    buttons = {button.text: button.attrs for button in tree.find_all("button")}
    assert buttons["Send"]["type"] == "submit"
    assert buttons["New conversation"]["type"] == "button"
    assert buttons["Start new conversation"]["type"] == "button"
    assert buttons["Cancel"]["type"] == "button"


def test_reset_confirmation_is_hidden_until_requested(tab, learner):
    course = add_course()

    fragment = tab.render_to_fragment(tab_request(learner), course)

    tree = Tree(fragment.body_html())
    (confirmation,) = [
        element
        for element in tree.root.iter()
        if "Start new conversation" in element.text and "hidden" in element.attrs
    ]
    assert "The current conversation will be deleted." in confirmation.text


def test_transcript_status_and_errors_are_announced(tab, learner):
    course = add_course()

    fragment = tab.render_to_fragment(tab_request(learner), course)

    tree = Tree(fragment.body_html())
    transcript = tree.find(role="log")
    assert transcript.attrs["aria-live"] == "polite"
    assert transcript.attrs["aria-label"] == "Conversation"
    assert tree.find(role="status").attrs["aria-live"] == "polite"
    assert tree.find(role="alert") is not None


def test_disclaimer_names_the_course_information_sent_with_questions(tab, learner):
    course = add_course()

    fragment = tab.render_to_fragment(tab_request(learner), course)

    text = assistant_root(fragment).text
    assert "Responses are generated by an AI model" in text
    assert "general course information (name, dates, description, instructors, structure)" in text
    assert "page" not in text.lower()


def test_disclaimer_omits_course_information_when_the_overview_is_off(tab, learner):
    settings = {"ai_assistant": {**COMPLETE_SETTINGS["ai_assistant"], "include_course_overview": False}}
    course = add_course(other_course_settings=settings)

    fragment = tab.render_to_fragment(tab_request(learner), course)

    text = assistant_root(fragment).text
    assert "Responses are generated by an AI model" in text
    assert "course information" not in text


def test_page_exposes_no_provider_settings(tab, learner):
    course = add_course()

    fragment = tab.render_to_fragment(tab_request(learner), course)

    # The random CSRF token is left out: it could contain a short secret by chance.
    html = page_html(fragment).replace(assistant_root(fragment).attrs["data-csrf-token"], "")
    for secret in (API_KEY, BASE_URL, "gateway.internal.example.com", MODEL_NAME, CONTEXT_TEXT, "321"):
        assert secret not in html
    assert "ai_assistant\":" not in html
    assert "other_course_settings" not in html


def test_page_for_the_placeholder_or_empty_key_renders_without_the_key(tab, learner):
    settings = {
        "ai_assistant": {
            "base_url": BASE_URL,
            "model_name": MODEL_NAME,
            "api_key": "your-openai-api-key-here",
        }
    }
    course = add_course(other_course_settings=settings)

    html = page_html(tab.render_to_fragment(tab_request(learner), course))

    assert "your-openai-api-key-here" not in html
    assert "EMPTY" not in html


# --- refused page -----------------------------------------------------------------


def test_anonymous_user_gets_404_even_on_a_public_course(tab):
    course = add_course(course_visibility="public")

    with pytest.raises(Http404):
        tab.render_to_fragment(tab_request(AnonymousUser()), course)


@pytest.mark.parametrize("visibility", ["private", "public"])
def test_unenrolled_user_gets_404(tab, make_user, visibility):
    course = add_course(course_visibility=visibility)
    outsider = make_user("outsider")

    with pytest.raises(Http404):
        tab.render_to_fragment(tab_request(outsider), course)


def test_learner_of_another_course_gets_404(tab, make_user):
    course = add_course()
    add_course(OTHER_COURSE_KEY)
    learner = make_user()
    fake_lms.enroll(learner, OTHER_COURSE_KEY)
    fake_lms.make_staff(learner, OTHER_COURSE_KEY)

    with pytest.raises(Http404):
        tab.render_to_fragment(tab_request(learner), course)


REFUSED_SETTINGS = {
    "incomplete: no section": {},
    "incomplete: blank model_name": {"ai_assistant": {"base_url": BASE_URL, "model_name": " "}},
    "malformed: max_tokens out of range": {
        "ai_assistant": {"base_url": BASE_URL, "model_name": MODEL_NAME, "max_tokens": 4001}
    },
    "malformed: base_url scheme": {
        "ai_assistant": {"base_url": "ftp://gateway.example.com", "model_name": MODEL_NAME}
    },
}


@pytest.mark.parametrize("member", ["learner", "course staff"])
@pytest.mark.parametrize(
    "other_course_settings", REFUSED_SETTINGS.values(), ids=REFUSED_SETTINGS.keys()
)
def test_members_get_404_when_configuration_is_incomplete_or_malformed(
    tab, make_user, other_course_settings, member
):
    # A tab persisted in course.tabs is rendered without ``is_enabled`` being consulted.
    course = add_course(other_course_settings=other_course_settings)
    user = make_user(member.replace(" ", "_"))
    if member == "learner":
        fake_lms.enroll(user, COURSE_KEY)
    else:
        fake_lms.make_staff(user, COURSE_KEY)

    with pytest.raises(Http404) as refused:
        tab.render_to_fragment(tab_request(user), course)

    assert BASE_URL not in str(refused.value)
    assert "ai_assistant" not in str(refused.value)


def test_course_missing_from_the_modulestore_gets_404(tab, learner):
    course = fake_lms.FakeCourse(id=COURSE_KEY, other_course_settings=COMPLETE_SETTINGS)

    with pytest.raises(Http404):
        tab.render_to_fragment(tab_request(learner), course)
