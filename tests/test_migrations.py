"""The shipped migrations match the models (no pending schema change)."""

import pytest
from django.core.management import call_command


@pytest.mark.django_db
def test_models_have_no_missing_migrations():
    # --check exits non-zero (SystemExit) when a migration would be created.
    call_command("makemigrations", "openedx_ai_assistant", "--check", "--dry-run", verbosity=0)
