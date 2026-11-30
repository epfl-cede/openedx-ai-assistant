"""Pytest bootstrap for the Playwright DOM suite.

Renders the real shipped Django template with Django's configured template
engine (``render_to_string``, the same path the Python suite uses) and provides
Playwright Chromium fixtures. The DOM suite lives outside ``tests/`` so the
Python-only suite never imports Playwright.
"""

from __future__ import annotations

from pathlib import Path

import django
import pytest
from django.conf import settings

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = REPO_ROOT / "openedx_ai_assistant" / "templates"

COURSE_KEY = "course-v1:Test+Course+2024"

if not settings.configured:
    # Minimal Django settings: the template's `{% static %}` tag only needs
    # ``STATIC_URL``, and a DjangoTemplates backend is required so the engine
    # registers Django's built-in ``static`` template-tag library. No
    # INSTALLED_APPS means no edx-platform import and no app template dirs.
    settings.configure(
        INSTALLED_APPS=[],
        STATIC_URL="/static/",
        TEMPLATES=[
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "DIRS": [str(TEMPLATES_DIR)],
                "APP_DIRS": False,
            }
        ],
    )

django.setup()


def render_fragment(state="ready", course_key=COURSE_KEY, message=None):
    """Render the real shipped fragment template with the real Django engine."""
    from django.template.loader import render_to_string

    return render_to_string(
        "openedx_ai_assistant/fragment.html",
        {"state": state, "course_key": course_key, "message": message},
    )


@pytest.fixture
def rendered_html():
    return render_fragment(state="ready", course_key=COURSE_KEY)


@pytest.fixture(scope="session")
def playwright():
    from playwright.sync_api import sync_playwright

    manager = sync_playwright().start()
    yield manager
    manager.stop()


@pytest.fixture(scope="session")
def browser(playwright):
    browser = playwright.chromium.launch(headless=True)
    yield browser
    browser.close()


@pytest.fixture
def page(browser):
    context = browser.new_context()
    page = context.new_page()
    # Collect console errors and uncaught page exceptions so tests can assert
    # the page loads with no RequireJS/global-init/resource errors.
    page.errors = []
    page.on(
        "console",
        lambda msg: page.errors.append(msg.text) if msg.type == "error" else None,
    )
    page.on("pageerror", lambda exc: page.errors.append(str(exc)))
    yield page
    context.close()
