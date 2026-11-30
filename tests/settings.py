"""Lightweight Django settings for the ``openedx-ai-assistant`` test suite.

SQLite temp-file, this app plus Django's auth/contenttypes (for the user FK),
and the edx-platform import paths
referenced by ``openedx_ai_assistant.lms`` replaced with source-verified fakes
*before* any package import (SPEC section 8 / plan section 7.2).
"""

import os
import tempfile

import tests.fake_lms as fake_lms

# Must run before ``openedx_ai_assistant.lms`` is imported.
fake_lms.install()

DEBUG = False
SECRET_KEY = "openedx-ai-assistant-test-secret"
ALLOWED_HOSTS = ["testserver"]
ROOT_URLCONF = "tests.urls"

# The page-fragment slice renders the real shipped template with the Django
# template engine; ``APP_DIRS=True`` discovers
# ``openedx_ai_assistant/templates/``. No context processors are needed because
# ``render_to_string`` receives an explicit context.
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
    }
]

# The shipped template uses `{% static %}` for its CSS/JS/vendor assets. The
# staticfiles app is not installed here, so Django falls back to joining this
# prefix with the asset path (the same absolute ``/static/...`` path the LMS
# static handler serves).
STATIC_URL = "/static/"

# Minimal LMS-like middleware chain for the Django test-client slices: session
# state for ``force_login``, CSRF enforcement (the ask/reset endpoints must not
# be ``@csrf_exempt``; slice 15 asserts a tokenless POST is rejected), and the
# auth middleware that populates ``request.user``.
MIDDLEWARE = [
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]

# A real temp-file SQLite database (not ``:memory:``) so concurrent test
# threads share one database file. ``transaction_mode="IMMEDIATE"`` makes
# ``transaction.atomic()`` acquire the write lock up front, which is the
# SQLite equivalent of the commit-phase ``select_for_update`` lock used on
# MySQL; without it SQLite's deferred transactions raise a table-lock error
# instead of serializing the two concurrent writers (slice 14).
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.path.join(
            tempfile.gettempdir(), "openedx_ai_assistant_test.sqlite3"
        ),
        # Django's SQLite test runner defaults the *test* database name to
        # ``:memory:`` unless ``TEST["NAME"]`` is set; pin it to the same real
        # temp file so every thread/connection opens the same file.
        "TEST": {
            "NAME": os.path.join(
                tempfile.gettempdir(), "openedx_ai_assistant_test.sqlite3"
            )
        },
        "OPTIONS": {"timeout": 30, "transaction_mode": "IMMEDIATE"},
    }
}

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "openedx_ai_assistant",
]

DEFAULT_AUTO_FIELD = "django.db.models.AutoField"
USE_TZ = True
