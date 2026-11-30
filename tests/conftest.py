"""Lightweight Django database settings for source-backed adapter tests."""

import tempfile
from pathlib import Path

import django
from django.conf import settings
from django.core.management import call_command
import pytest


if not settings.configured:
    settings.configure(
        SECRET_KEY="tests-only",
        DATABASES={
            "default": {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": str(Path(tempfile.mkdtemp()) / "assistant.sqlite3"),
            }
        },
        INSTALLED_APPS=[
            "django.contrib.auth",
            "django.contrib.contenttypes",
            "django.contrib.sessions",
            "openedx_ai_assistant",
        ],
        MIDDLEWARE=[
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
            "django.middleware.csrf.CsrfViewMiddleware",
        ],
        ROOT_URLCONF="tests.urls",
        ALLOWED_HOSTS=["testserver"],
        TEMPLATES=[{
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "DIRS": [
                str(Path(__file__).resolve().parents[1]
                    / "openedx_ai_assistant" / "templates")
            ],
        }],
        DEFAULT_AUTO_FIELD="django.db.models.AutoField",
        USE_TZ=True,
    )
    django.setup()


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    """Exercise the shipped migrations without requiring an LMS installation."""
    call_command("migrate", verbosity=0, interactive=False)
