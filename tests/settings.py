"""Lightweight Django settings for the plugin test suite (SQLite, no LMS)."""

SECRET_KEY = "openedx-ai-assistant-tests-only"
DEBUG = False
USE_TZ = True

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "openedx_ai_assistant",
]

# The LMS loads app-directory Django templates (``MakoAppDirectoriesLoader``) and
# collects app ``static/`` directories (``AppDirectoriesFinder``).
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
    }
]
STATIC_URL = "/static/"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
        # LMS parity: openedx/envs/common.py sets ATOMIC_REQUESTS = True.
        "ATOMIC_REQUESTS": True,
    }
}

MIDDLEWARE = [
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

ROOT_URLCONF = "tests.urls"
