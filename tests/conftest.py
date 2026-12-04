"""Configure Django and initialize the lightweight test database."""

import os

import django
import pytest
from django.conf import settings
from django.core.management import call_command

if not settings.configured:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tests.settings")
    django.setup()


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    """Exercise the shipped migrations without requiring an LMS installation."""
    call_command("migrate", verbosity=0, interactive=False)
