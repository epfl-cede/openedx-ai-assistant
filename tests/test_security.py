"""Slice 27: security scan + learner-safe error content.

Observable behavior (SPEC section 10 / plan section 6 row 27):

- the rendered page fragment and every JSON response exclude API key values,
  provider URLs, ``other_course_settings``/settings JSON, exception class
  names, stack traces, and raw provider response bodies — including the error
  cases (incomplete/malformed configuration, provider failure, flagged input);
- learner-safe error messages are FIXED plain string literals (no dynamic
  interpolation of exception text, URLs, or keys);
- model output is sanitized before it can reach the DOM: the shipped JS runs
  DOMPurify before the only ``innerHTML`` insertion and falls back to
  ``textContent``, so raw provider HTML is never injected unsanitized (the
  Playwright DOM suite confirms the rendered result);
- a deterministic security scan walks shipped files + committed test output
  for secret markers, real-looking keys, and provider URLs, and is wired into
  the documented test command.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.test import Client, RequestFactory
from opaque_keys.edx.keys import CourseKey

import openedx_ai_assistant.lms as lms
import openedx_ai_assistant.providers as providers
from openedx_ai_assistant import conversations, views
from openedx_ai_assistant.fragments import AIAssistantFragmentView

ROOT = Path(__file__).resolve().parents[1]
SCAN = ROOT / "scripts" / "security_scan.py"
TEST_SH = ROOT / "scripts" / "test.sh"

COURSE_ID = "course-v1:Test+Course+2024"

# Distinctive sentinel values so any leak is unmistakable. They are only ever
# present in this test module (never shipped) and are what the leak assertions
# prove absent from rendered/JSON output.
SENTINEL_API_KEY = "sk-sentinel-secret-key-9f8e7d6c5b4a"
SENTINEL_BASE_URL = "https://sentinel-gateway.example.com/v1"
SENTINEL_MODEL_NAME = "sentinel-provider-model-id"
SENTINEL_CONTEXT_TEXT = "Sentinel teaching assistant context that must never render."

COMPLETE_CONFIG = {
    "base_url": SENTINEL_BASE_URL,
    "model_name": SENTINEL_MODEL_NAME,
    "api_key": SENTINEL_API_KEY,
    "max_tokens": 500,
    "context_text": SENTINEL_CONTEXT_TEXT,
    "include_course_overview": True,
}
INCOMPLETE_CONFIG = {
    "base_url": SENTINEL_BASE_URL,
    "api_key": SENTINEL_API_KEY,
    # model_name missing -> incomplete configuration.
}
MALFORMED_CONFIG = {
    "base_url": 123,  # wrong type -> malformed configuration.
    "model_name": SENTINEL_MODEL_NAME,
    "api_key": SENTINEL_API_KEY,
}


@pytest.fixture
def learner(db, django_user_model):
    return django_user_model.objects.create_user(username="security-learner")


@pytest.fixture
def course_key():
    return CourseKey.from_string(COURSE_ID)


@pytest.fixture
def rf():
    return RequestFactory()


def _course(course_key, config):
    return SimpleNamespace(
        id=course_key,
        other_course_settings={"ai_assistant": config},
    )


def _install_lms(monkeypatch, *, enrolled=(), staff=(), config=COMPLETE_CONFIG):
    """Fake the LMS adapters reached through ``lms.py``."""
    monkeypatch.setattr(
        lms.CourseEnrollment,
        "is_enrolled",
        lambda user, course_key: course_key in enrolled,
    )
    monkeypatch.setattr(
        lms,
        "has_access",
        lambda user, action, course, course_key: course_key in staff,
    )

    def get_course(course_key, depth=0):
        return _course(course_key, config)

    monkeypatch.setattr(lms, "get_course", get_course)


def _install_fake_openai(monkeypatch, *, reply="assistant reply", error=None, flagged=False):
    """Fake only the external OpenAI SDK; ``AssistantProvider`` stays real."""
    calls = {"moderate": [], "complete": []}

    class FakeCompletions:
        def create(self, **kwargs):
            calls["complete"].append(kwargs)
            if error is not None:
                raise error
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=reply))]
            )

    class FakeModerations:
        def create(self, input=None):
            calls["moderate"].append(input)
            return SimpleNamespace(results=[SimpleNamespace(flagged=flagged)])

    class FakeChat:
        def __init__(self):
            self.completions = FakeCompletions()

    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.moderations = FakeModerations()
            self.chat = FakeChat()

    monkeypatch.setattr(providers, "OpenAI", FakeOpenAI)
    return calls


def _post(client, course_key, payload):
    url = f"/courses/{course_key}/ai_assistant/ask/"
    data = payload if isinstance(payload, str) else json.dumps(payload)
    return client.post(url, data=data, content_type="application/json")


def _render_fragment(rf, user, config, monkeypatch):
    """Render the shipped fragment for one configuration shape."""
    _install_lms(
        monkeypatch,
        enrolled=(CourseKey.from_string(COURSE_ID),),
        config=config,
    )
    request = rf.get(f"/courses/{COURSE_ID}/tab/ai_assistant/")
    request.user = user
    return AIAssistantFragmentView().render_to_fragment(request, course_id=COURSE_ID)


def _assert_no_leak(content, config):
    """Assert no config value or internal error detail reaches ``content``."""
    for value in (
        config.get("api_key"),
        config.get("base_url"),
        config.get("model_name"),
        config.get("context_text"),
    ):
        if isinstance(value, str) and value:
            assert value not in content

    for forbidden in (
        "sentinel",
        "other_course_settings",
        '"ai_assistant"',
        "Traceback (most recent call last)",
        "RuntimeError",
        "ProviderError",
        "FlaggedInputError",
        "MalformedConfiguration",
        "IncompleteConfiguration",
    ):
        assert forbidden not in content


# --- rendered page fragment --------------------------------------------------


@pytest.mark.django_db
def test_fragment_ready_state_never_leaks_configuration(rf, learner, monkeypatch):
    fragment = _render_fragment(rf, learner, COMPLETE_CONFIG, monkeypatch)

    assert 'data-state="ready"' in fragment.content
    assert "https://" not in fragment.content
    _assert_no_leak(fragment.content, COMPLETE_CONFIG)


@pytest.mark.django_db
def test_fragment_not_configured_state_never_leaks_configuration(
    rf, learner, monkeypatch
):
    fragment = _render_fragment(rf, learner, INCOMPLETE_CONFIG, monkeypatch)

    assert 'data-state="not_configured"' in fragment.content
    assert views.NOT_CONFIGURED_MESSAGE in fragment.content
    _assert_no_leak(fragment.content, INCOMPLETE_CONFIG)


@pytest.mark.django_db
def test_fragment_error_state_never_leaks_configuration(rf, learner, monkeypatch):
    fragment = _render_fragment(rf, learner, MALFORMED_CONFIG, monkeypatch)

    assert 'data-state="error"' in fragment.content
    assert views.CONFIGURATION_ERROR_MESSAGE in fragment.content
    _assert_no_leak(fragment.content, MALFORMED_CONFIG)


# --- JSON responses (error cases) -------------------------------------------


@pytest.mark.django_db
def test_ask_provider_failure_is_stable_and_leak_free(
    monkeypatch, learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,), config=COMPLETE_CONFIG)
    raw_error = RuntimeError(
        "raw provider body <html>503</html> "
        f"url={SENTINEL_BASE_URL} key={SENTINEL_API_KEY}"
    )
    _install_fake_openai(monkeypatch, error=raw_error)
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": "hello"})

    assert response.status_code == 502
    assert response.json() == {"error": providers.PROVIDER_ERROR_MESSAGE}
    content = response.content.decode()
    assert "raw provider body" not in content
    _assert_no_leak(content, COMPLETE_CONFIG)


@pytest.mark.django_db
def test_ask_flagged_input_is_stable_and_leak_free(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,), config=COMPLETE_CONFIG)
    _install_fake_openai(monkeypatch, flagged=True)
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": "hello"})

    assert response.status_code == 400
    assert response.json() == {"error": providers.FLAGGED_INPUT_MESSAGE}
    _assert_no_leak(response.content.decode(), COMPLETE_CONFIG)


@pytest.mark.django_db
def test_ask_incomplete_config_returns_fixed_not_configured(
    monkeypatch, learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,), config=INCOMPLETE_CONFIG)
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": "hello"})

    assert response.status_code == 404
    assert response.json() == {"error": views.NOT_CONFIGURED_MESSAGE}
    _assert_no_leak(response.content.decode(), INCOMPLETE_CONFIG)


@pytest.mark.django_db
def test_ask_malformed_config_returns_fixed_safe_error(
    monkeypatch, learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,), config=MALFORMED_CONFIG)
    client = Client()
    client.force_login(learner)

    response = _post(client, str(course_key), {"question": "hello"})

    assert response.status_code == 400
    assert response.json() == {"error": views.CONFIGURATION_ERROR_MESSAGE}
    _assert_no_leak(response.content.decode(), MALFORMED_CONFIG)


@pytest.mark.django_db
def test_history_response_never_leaks_configuration(
    monkeypatch, learner, course_key
):
    _install_lms(monkeypatch, enrolled=(course_key,), config=COMPLETE_CONFIG)
    _install_fake_openai(monkeypatch, reply="assistant reply")
    client = Client()
    client.force_login(learner)

    # Seed one conversation so history is non-empty, then read it back.
    assert _post(client, str(course_key), {"question": "hello"}).status_code == 200
    response = client.get(f"/courses/{course_key}/ai_assistant/history/")

    assert response.status_code == 200
    assert response.json() == {
        "messages": [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "assistant reply"},
        ]
    }
    _assert_no_leak(response.content.decode(), COMPLETE_CONFIG)


@pytest.mark.django_db
def test_reset_response_never_leaks_configuration(monkeypatch, learner, course_key):
    _install_lms(monkeypatch, enrolled=(course_key,), config=COMPLETE_CONFIG)
    client = Client()
    client.force_login(learner)

    response = client.post(
        f"/courses/{course_key}/ai_assistant/reset/",
        data="{}",
        content_type="application/json",
    )

    assert response.status_code == 200
    assert response.json() == {"reset": True}
    _assert_no_leak(response.content.decode(), COMPLETE_CONFIG)


# --- fixed learner-safe error strings ----------------------------------------


def test_learner_error_messages_are_plain_string_literals():
    """Learner-safe messages are AST string constants, never interpolated."""
    cases = {
        "views": (
            "NOT_CONFIGURED_MESSAGE",
            "CONFIGURATION_ERROR_MESSAGE",
            "INVALID_JSON_MESSAGE",
        ),
        "providers": (
            "PROVIDER_ERROR_MESSAGE",
            "FLAGGED_INPUT_MESSAGE",
        ),
        "conversations": (
            "INVALID_QUESTION_MESSAGE",
        ),
    }
    namespaces = {
        "views": views,
        "providers": providers,
        "conversations": conversations,
    }

    for module_name, names in cases.items():
        path = ROOT / "openedx_ai_assistant" / f"{module_name}.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found = {}
        for node in tree.body:
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in names:
                    found[target.id] = node.value

        for name in names:
            assert name in found, f"{module_name}.{name} is not defined"
            value = found[name]
            assert isinstance(value, ast.Constant) and isinstance(value.value, str), (
                f"{module_name}.{name} must be a plain string literal "
                "(no f-string/format/% interpolation)"
            )
            assert value.value == getattr(namespaces[module_name], name)


# --- model-output sanitization (gap-filling static assertion) ----------------


def test_client_js_sanitizes_assistant_output_before_insertion():
    """The shipped JS never injects raw provider HTML into the DOM."""
    js = (
        ROOT
        / "openedx_ai_assistant"
        / "static"
        / "openedx_ai_assistant"
        / "js"
        / "ai-assistant.js"
    )
    source = js.read_text(encoding="utf-8")

    # The single innerHTML insertion is fed the DOMPurify-sanitized output.
    assert source.count("innerHTML") == 1
    assert "bubble.innerHTML = window.DOMPurify.sanitize(rendered);" in source
    assert "DOMPurify.sanitize" in source
    # When DOMPurify is unavailable, the fallback is plain text, never HTML.
    assert "bubble.textContent = markdown;" in source


# --- security scan -----------------------------------------------------------


def _run_scan() -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCAN)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_security_scan_script_exists():
    assert SCAN.is_file(), "scripts/security_scan.py is missing"


def test_documented_command_wires_security_scan():
    text = TEST_SH.read_text(encoding="utf-8")
    assert "security_scan.py" in text, (
        "scripts/test.sh must run the security scan"
    )


def test_security_scan_covers_shipped_and_committed_test_output():
    text = SCAN.read_text(encoding="utf-8")
    for required in ("openedx_ai_assistant", "artifacts", "pyproject.toml"):
        assert required in text, f"scan must cover {required!r}"


def test_security_scan_passes_on_this_checkout():
    result = _run_scan()
    assert result.returncode == 0, (
        f"security scan failed:\n{result.stderr}\n{result.stdout}"
    )
    assert "no secret findings" in result.stdout
