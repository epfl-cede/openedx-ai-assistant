"""The shipped migrations match the models and can be rolled back (SPEC section 10)."""

import pytest
from django.core.management import call_command
from django.db import connection

TABLES = {"openedx_ai_assistant_conversation", "openedx_ai_assistant_message"}


def plugin_tables():
    return TABLES & set(connection.introspection.table_names())


@pytest.mark.django_db
def test_models_have_no_missing_migrations():
    # --check exits non-zero (SystemExit) when a migration would be created.
    call_command("makemigrations", "openedx_ai_assistant", "--check", "--dry-run", verbosity=0)


@pytest.mark.django_db(transaction=True)
def test_migrations_roll_back_to_zero_and_forward_again():
    # README "Rollback": ./manage.py lms migrate openedx_ai_assistant zero
    assert plugin_tables() == TABLES

    call_command("migrate", "openedx_ai_assistant", "zero", verbosity=0)
    assert plugin_tables() == set()

    call_command("migrate", "openedx_ai_assistant", verbosity=0)
    assert plugin_tables() == TABLES
