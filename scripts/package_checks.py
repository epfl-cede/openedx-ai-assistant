"""Installed-distribution checks for the built wheel/sdist.

Run inside a *fresh* ``python:3.11-slim`` container after ``pip install`` of
the built artifact (SPEC section 8 seam 5). The container has never seen
``chatgpt-xblock``, so these checks prove the plugin imports, validates its
configuration, ships its non-Python assets, and registers its entry points
without any XBlock dependency.
"""

from __future__ import annotations

import importlib.metadata
import importlib.resources

EXPECTED_COURSE_TAB = "openedx_ai_assistant.tabs:AIAssistantTab"
EXPECTED_LMS_DJANGOAPP = "openedx_ai_assistant.apps:AIAssistantConfig"

REQUIRED_PACKAGE_DATA = (
    "migrations/0001_initial.py",
    "migrations/__init__.py",
    "templates/openedx_ai_assistant/fragment.html",
    "static/openedx_ai_assistant/css/ai-assistant.css",
    "static/openedx_ai_assistant/js/ai-assistant.js",
    "static/openedx_ai_assistant/vendor/marked.umd.js",
    "static/openedx_ai_assistant/vendor/purify.min.js",
)


def _check_no_chatgptxblock() -> None:
    try:
        import chatgptxblock  # noqa: F401
    except ImportError:
        return
    raise AssertionError(
        "chatgptxblock is importable in a fresh install; the distribution "
        "must not depend on or vendor the XBlock"
    )


def _check_package_import() -> None:
    import openedx_ai_assistant

    assert openedx_ai_assistant.__version__ == "0.1.0"


def _check_configuration() -> None:
    from openedx_ai_assistant.configuration import (
        IncompleteConfiguration,
        MalformedConfiguration,
        validate_ai_assistant,
    )

    valid = validate_ai_assistant(
        {
            "base_url": "https://gateway.example.com/v1",
            "api_key": "your-openai-api-key-here",
            "model_name": "provider-model-id",
            "max_tokens": 500,
        }
    )
    assert valid.base_url == "https://gateway.example.com/v1"
    assert valid.model_name == "provider-model-id"
    # The reference placeholder key is treated as empty and never sent.
    assert valid.api_key == ""
    assert valid.max_tokens == 500

    try:
        validate_ai_assistant({"base_url": "https://gateway.example.com/v1"})
    except IncompleteConfiguration:
        pass
    else:
        raise AssertionError("missing model_name must be incomplete")

    try:
        validate_ai_assistant(
            {
                "base_url": "https://gateway.example.com/v1",
                "model_name": "provider-model-id",
                "max_tokens": True,
            }
        )
    except MalformedConfiguration:
        pass
    else:
        raise AssertionError("boolean max_tokens must be malformed")


def _check_entry_points() -> None:
    entry_points = importlib.metadata.entry_points()
    course_tab = {
        ep.name: ep.value for ep in entry_points.select(group="openedx.course_tab")
    }
    lms_djangoapp = {
        ep.name: ep.value for ep in entry_points.select(group="lms.djangoapp")
    }
    assert course_tab.get("ai_assistant") == EXPECTED_COURSE_TAB
    assert lms_djangoapp.get("openedx_ai_assistant") == EXPECTED_LMS_DJANGOAPP


def _check_package_data() -> None:
    root = importlib.resources.files("openedx_ai_assistant")
    missing = [rel for rel in REQUIRED_PACKAGE_DATA if not (root / rel).is_file()]
    assert not missing, f"installed distribution is missing package data: {missing}"


if __name__ == "__main__":
    _check_no_chatgptxblock()
    _check_package_import()
    _check_configuration()
    _check_entry_points()
    _check_package_data()
    print("installed-distribution checks passed")
