"""Lightweight Django settings for the ``openedx-ai-assistant`` test suite.

SQLite in-memory, this app plus Django's auth/contenttypes (for the user FK),
and the edx-platform import paths
referenced by ``openedx_ai_assistant.lms`` replaced with source-verified fakes
*before* any package import (SPEC section 8 / plan section 7.2).
"""

import tests.fake_lms as fake_lms

# Must run before ``openedx_ai_assistant.lms`` is imported.
fake_lms.install()

DEBUG = False
SECRET_KEY = "openedx-ai-assistant-test-secret"
ALLOWED_HOSTS = ["testserver"]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "openedx_ai_assistant",
]

DEFAULT_AUTO_FIELD = "django.db.models.AutoField"
USE_TZ = True
