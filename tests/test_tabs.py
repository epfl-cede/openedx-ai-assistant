"""Native course-tab enrollment, visibility, links, and fragment safety."""

from pathlib import Path
from types import SimpleNamespace

import django
import pytest
from django.conf import settings
from django.core.exceptions import PermissionDenied

from openedx_ai_assistant import lms
from openedx_ai_assistant.fragments import AIAssistantFragmentView
from openedx_ai_assistant.tabs import AIAssistantTab

COURSE_KEY = "course-v1:Example+Course+2026"
VALID_SECTION = {
    "base_url": "https://gateway.example.com/v1",
    "model_name": "provider-model-id",
    "staff_only": False,
}


if not settings.configured:
    settings.configure(
        TEMPLATES=[
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "DIRS": [
                    str(
                        Path(__file__).resolve().parents[1]
                        / "openedx_ai_assistant"
                        / "templates"
                    )
                ],
            }
        ],
    )
    django.setup()


class Fragment:
    """Small observable stand-in for web_fragments.fragment.Fragment."""

    def __init__(self, content):
        self.content = content
        self.css_urls = []
        self.javascript_urls = []

    def add_css_url(self, url):
        self.css_urls.append(url)

    def add_javascript_url(self, url):
        self.javascript_urls.append(url)


@pytest.fixture
def course():
    return SimpleNamespace(
        id=COURSE_KEY,
        other_course_settings={"ai_assistant": dict(VALID_SECTION)},
        tabs=[],
    )


@pytest.fixture
def learner():
    return SimpleNamespace(is_authenticated=True, username="learner")


@pytest.fixture
def enabled_lms(monkeypatch, course):
    monkeypatch.setattr(
        lms,
        "is_enrolled_or_staff",
        lambda user, requested: bool(user and user.is_authenticated),
    )
    monkeypatch.setattr(lms, "get_course_block", lambda course_key: course)
    monkeypatch.setattr(lms, "get_authorized_course", lambda user, course_key: course)
    monkeypatch.setattr(
        lms,
        "get_public_course_overview",
        lambda course_key: SimpleNamespace(
            display_name="Responsible Computing",
            display_org_with_default="Example University",
        ),
    )
    monkeypatch.setattr(lms, "make_fragment", Fragment)
    monkeypatch.setattr(lms, "static_asset_url", lambda path: f"/static/{path}")


def test_enrolled_configured_learner_renders_one_ai_assistant_tab(
    enabled_lms, course, learner
):
    assert AIAssistantTab.is_dynamic is True
    assert AIAssistantTab.is_enabled(course, learner)
    assert course.tabs == []

    fragment = AIAssistantFragmentView().render_to_fragment(
        SimpleNamespace(user=learner), COURSE_KEY
    )

    assert "AI Assistant" in fragment.content
    assert "Responsible Computing" in fragment.content
    assert "Example University" in fragment.content


def test_anonymous_and_unenrolled_users_do_not_get_an_enabled_tab(
    monkeypatch, enabled_lms, course
):
    monkeypatch.setattr(lms, "is_enrolled_or_staff", lambda user, requested: False)
    monkeypatch.setattr(lms, "is_direct_course_tab_request", lambda tab_type: False)

    assert not AIAssistantTab.is_enabled(course, None)
    assert not AIAssistantTab.is_enabled(
        course, SimpleNamespace(is_authenticated=False)
    )
    assert not AIAssistantTab.is_enabled(course, SimpleNamespace(is_authenticated=True))


def test_anonymous_direct_course_tab_redirects_to_course_home(
    monkeypatch, enabled_lms, course
):
    class Redirect(Exception):
        pass

    home_url = "/learning/course/course-v1:Example+Course+2026/home"
    anonymous = SimpleNamespace(is_authenticated=False)
    request = SimpleNamespace(user=anonymous)
    monkeypatch.setattr(
        lms,
        "is_direct_course_tab_request",
        lambda tab_type: tab_type == AIAssistantTab.type,
    )
    monkeypatch.setattr(
        lms, "course_home_redirect", lambda course_key: Redirect(home_url)
    )

    assert AIAssistantTab.is_enabled(course, anonymous)
    with pytest.raises(Redirect) as redirect:
        AIAssistantFragmentView().render_to_fragment(request, COURSE_KEY)

    assert str(redirect.value) == home_url


@pytest.mark.parametrize("role", ["staff", "instructor"])
def test_course_staff_and_instructor_keep_access(enabled_lms, course, role):
    user = SimpleNamespace(is_authenticated=True, role=role)

    assert AIAssistantTab.is_enabled(course, user)


@pytest.mark.parametrize("role", ["global-staff", "superuser", "staff", "instructor"])
def test_staff_only_tab_and_fragment_allow_privileged_users(
    monkeypatch, enabled_lms, course, role
):
    user = SimpleNamespace(is_authenticated=True, username=role)
    course.other_course_settings["ai_assistant"]["staff_only"] = True
    monkeypatch.setattr(
        lms,
        "is_staff_or_course_team",
        lambda candidate, requested: candidate is user,
    )

    assert AIAssistantTab.is_enabled(course, user)
    fragment = AIAssistantFragmentView().render_to_fragment(
        SimpleNamespace(user=user), COURSE_KEY
    )
    assert "AI Assistant" in fragment.content


@pytest.mark.parametrize("staff_only", [True, None])
def test_staff_only_tab_and_fragment_deny_enrolled_learners(
    monkeypatch, enabled_lms, course, learner, staff_only
):
    section = dict(VALID_SECTION)
    if staff_only is None:
        del section["staff_only"]
    else:
        section["staff_only"] = staff_only
    course.other_course_settings["ai_assistant"] = section
    monkeypatch.setattr(lms, "is_staff_or_course_team", lambda user, requested: False)

    assert not AIAssistantTab.is_enabled(course, learner)
    with pytest.raises(PermissionDenied):
        AIAssistantFragmentView().render_to_fragment(
            SimpleNamespace(user=learner), COURSE_KEY
        )


@pytest.mark.parametrize(
    "section",
    [
        None,
        {"base_url": "https://gateway.example.com/v1"},
        VALID_SECTION | {"max_tokens": 0},
    ],
)
def test_incomplete_or_malformed_configuration_disables_tab(
    enabled_lms, course, learner, section
):
    if section is None:
        course.other_course_settings = {}
    else:
        course.other_course_settings = {"ai_assistant": section}

    assert not AIAssistantTab.is_enabled(course, learner)


def test_configuration_failure_hides_the_tab_instead_of_raising(
    enabled_lms, course, learner, monkeypatch
):
    def unavailable(course_key):
        raise RuntimeError("modulestore unavailable")

    monkeypatch.setattr(lms, "get_course_block", unavailable)

    assert AIAssistantTab.is_enabled(course, learner) is False


def test_link_uses_the_generic_native_course_tab_route(enabled_lms, course):
    tab = AIAssistantTab({})
    calls = []

    def reverse(name, args):
        calls.append((name, args))
        return f"/courses/{args[0]}/tab/{args[1]}/"

    assert tab.link_func(course, reverse) == (
        f"/courses/{COURSE_KEY}/tab/ai_assistant/"
    )
    assert calls == [("course_tab_view", [COURSE_KEY, "ai_assistant"])]
    assert getattr(tab, "view_name", None) is None


def test_tab_delegates_generic_fragment_rendering(enabled_lms, course, learner):
    request = SimpleNamespace(user=learner)
    tab = AIAssistantTab({})

    direct = AIAssistantFragmentView().render_to_fragment(request, COURSE_KEY)
    through_tab = tab.render_to_fragment(request, course)

    assert through_tab.content == direct.content


def test_fragment_escapes_public_names_and_exposes_no_configuration(
    monkeypatch, enabled_lms, learner
):
    malicious_name = '<img src=x onerror="alert(1)">'
    secret_values = [
        "sk-course-secret",
        "private-model-name",
        "https://secret-gateway.example/v1",
        "private-context",
    ]
    course = SimpleNamespace(
        id=COURSE_KEY,
        other_course_settings={
            "ai_assistant": {
                "base_url": secret_values[2],
                "api_key": secret_values[0],
                "model_name": secret_values[1],
                "context_text": secret_values[3],
                "staff_only": False,
            }
        },
    )
    monkeypatch.setattr(lms, "get_course_block", lambda course_key: course)
    monkeypatch.setattr(lms, "get_authorized_course", lambda user, key: course)
    monkeypatch.setattr(
        lms,
        "get_public_course_overview",
        lambda course_key: SimpleNamespace(
            display_name=malicious_name,
            display_org_with_default="Example <b>University</b>",
        ),
    )

    fragment = AIAssistantFragmentView().render_to_fragment(
        SimpleNamespace(user=learner), COURSE_KEY
    )

    assert malicious_name not in fragment.content
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in fragment.content
    assert "Example &lt;b&gt;University&lt;/b&gt;" in fragment.content
    for secret in secret_values + ["other_course_settings", "ai_assistant"]:
        assert secret not in fragment.content


def test_fragment_uses_the_authorized_course_key_for_configuration_and_overview(
    monkeypatch, enabled_lms, learner
):
    canonical_key = "course-v1:Example+Canonical+2026"
    course = SimpleNamespace(
        id=canonical_key,
        other_course_settings={"ai_assistant": dict(VALID_SECTION)},
    )
    lookups = []
    monkeypatch.setattr(lms, "get_authorized_course", lambda user, key: course)

    def course_block(course_key):
        lookups.append(("configuration", course_key))
        return course

    def overview(course_key):
        lookups.append(("overview", course_key))
        return SimpleNamespace(
            display_name="Canonical Course", display_org_with_default="Example"
        )

    monkeypatch.setattr(lms, "get_course_block", course_block)
    monkeypatch.setattr(lms, "get_public_course_overview", overview)

    AIAssistantFragmentView().render_to_fragment(
        SimpleNamespace(user=learner), COURSE_KEY
    )

    assert lookups == [
        ("configuration", canonical_key),
        ("overview", canonical_key),
    ]


def test_fragment_exposes_only_same_course_http_endpoint_urls(enabled_lms, learner):
    fragment = AIAssistantFragmentView().render_to_fragment(
        SimpleNamespace(user=learner), COURSE_KEY
    )

    expected_prefix = f"/courses/{COURSE_KEY}/ai-assistant/"
    for action in ("history", "ask", "reset"):
        assert f'data-{action}-url="{expected_prefix}{action}/"' in fragment.content
    assert fragment.css_urls == [
        "/static/openedx_ai_assistant/vendor/katex/katex.min.css",
        "/static/openedx_ai_assistant/assistant.css",
    ]
    assert fragment.javascript_urls == [
        "/static/openedx_ai_assistant/vendor/katex/katex.min.js",
        "/static/openedx_ai_assistant/vendor/markdown.js",
        "/static/openedx_ai_assistant/assistant.js",
    ]


def test_fragment_reauthorizes_and_refuses_disabled_configuration(
    monkeypatch, enabled_lms, course, learner
):
    def deny(user, course_key):
        raise PermissionDenied

    monkeypatch.setattr(lms, "get_authorized_course", deny)
    with pytest.raises(PermissionDenied):
        AIAssistantFragmentView().render_to_fragment(
            SimpleNamespace(user=learner), COURSE_KEY
        )

    monkeypatch.setattr(lms, "get_authorized_course", lambda user, key: course)
    course.other_course_settings = {}
    with pytest.raises(PermissionDenied):
        AIAssistantFragmentView().render_to_fragment(
            SimpleNamespace(user=learner), COURSE_KEY
        )
