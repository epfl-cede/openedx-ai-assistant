"""Operator documentation: ``README.md`` (SPEC sections 3, 4, 5, 10).

The README is what operators and course staff follow, so its copyable Advanced
Settings JSON must be accepted by the package's own validator
(``configuration.parse_assistant_settings``) and its install/rollback steps must
name the real app label, distribution and ``openai`` requirement. Sections are
found by their ``##``/``###`` headings.
"""

import json
import re
import tomllib
from pathlib import Path

from openedx_ai_assistant.configuration import (
    AssistantConfig,
    parse_assistant_settings,
)

REPO_DIR = Path(__file__).resolve().parents[1]
README = (REPO_DIR / "README.md").read_text(encoding="utf-8")

SECTION_KEYS = (
    "base_url",
    "api_key",
    "model_name",
    "max_tokens",
    "context_text",
    "include_course_overview",
)


def section(title):
    """Body of the README section whose heading is exactly ``title`` (up to the next heading of the same or a higher level)."""
    heading = re.search(rf"^(#+) {re.escape(title)}\s*$", README, re.MULTILINE)
    assert heading, f"README has no section titled {title!r}"
    level = len(heading.group(1))
    following = re.compile(rf"^#{{1,{level}}} ", re.MULTILINE)
    end = following.search(README, heading.end())
    return README[heading.end() : end.start() if end else len(README)]


def json_blocks(text):
    return re.findall(r"^```json\n(.*?)^```", text, re.MULTILINE | re.DOTALL)


def flat(text):
    """Text with Markdown line wrapping collapsed to single spaces."""
    return " ".join(text.split())


# --- Advanced Settings (SPEC section 3) ---------------------------------------


def test_copyable_advanced_settings_json_is_accepted_by_the_validator():
    blocks = json_blocks(section("Course configuration (Advanced Settings)"))
    assert len(blocks) == 1, "expected exactly one copyable JSON example"

    other_course_settings = json.loads(blocks[0])

    assert list(other_course_settings) == ["ai_assistant"]
    assert set(other_course_settings["ai_assistant"]) == set(SECTION_KEYS)
    assert parse_assistant_settings(other_course_settings) == AssistantConfig(
        base_url="https://gateway.example.com/v1",
        model_name="provider-model-id",
        api_key="replace-with-the-course-gateway-key",
        max_tokens=500,
        context_text=(
            "You are a helpful teaching assistant. Provide concise, factual answers."
        ),
        include_course_overview=True,
    )


def test_settings_reference_gives_each_key_its_default_and_rule():
    reference = flat(section("Settings reference"))

    for key in SECTION_KEYS:
        assert f"`{key}`" in reference
    assert "`500`" in reference and "1 to 4000" in reference
    assert "`true`" in reference
    assert "`your-openai-api-key-here`" in reference
    assert "You are a helpful teaching assistant. Provide concise, factual answers." in reference
    assert "at most 4000 characters" in reference
    assert "Unknown keys are ignored" in reference


def test_configuration_errors_give_course_staff_a_fix_for_every_key():
    fixes = flat(section("Fixing configuration errors"))

    for key in SECTION_KEYS:
        if key != "api_key":  # any string is valid; documented as a provider_auth fix
            assert f"`{key}`" in fixes
    assert "The AI Assistant is not configured for this course yet." in fixes
    assert (
        "The AI Assistant is unavailable because of a course configuration problem."
        in fixes
    )
    assert "never clamped" in fixes


def test_studio_needs_other_course_settings_enabled():
    configuration = flat(section("Course configuration (Advanced Settings)"))

    assert "`FEATURES['ENABLE_OTHER_COURSE_SETTINGS']`" in configuration
    assert "Other Course Settings" in configuration


def test_when_the_tab_appears_names_membership_and_required_keys():
    when = flat(section("When the tab appears"))

    for expected in (
        "**AI Assistant**",
        "priority 45",
        "enrolled",
        "staff",
        "`base_url`",
        "`model_name`",
        "anonymous",
    ):
        assert expected in when


# --- Dependencies, install, migrations, rollback (SPEC sections 5, 10) -------


def declared_openai_requirement():
    pyproject = tomllib.loads((REPO_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    (requirement,) = [
        dependency
        for dependency in pyproject["project"]["dependencies"]
        if re.match(r"openai\b", dependency)
    ]
    return requirement


def test_openai_conflict_and_upgrade_step_match_the_declared_dependency():
    compatibility = flat(section("Compatibility and dependencies"))
    installation = section("Installation")

    assert declared_openai_requirement() == "openai>=1,<3"
    assert "`openai==0.28.1`" in compatibility
    assert "only conflict" in compatibility
    assert 'pip install -U "openai>=1,<3"' in installation


def test_installation_runs_migrations_collectstatic_and_restart():
    installation = flat(section("Installation"))

    assert "pip install openedx-ai-assistant" in installation
    assert "./manage.py lms migrate openedx_ai_assistant" in installation
    assert "collectstatic" in installation
    assert "restart" in installation.lower()
    assert "No edx-platform settings or URL changes" in installation


def test_rollback_reverses_the_migration_and_uninstalls():
    rollback = flat(section("Rollback"))

    assert "./manage.py lms migrate openedx_ai_assistant zero" in rollback
    assert "pip uninstall openedx-ai-assistant" in rollback
    assert "remove the `ai_assistant` section" in rollback


def test_no_xblock_and_no_mfe_rebuild_required():
    text = flat(README)

    assert "`chatgpt-xblock` is not required" in text
    assert "No MFE rebuild" in text


def test_no_instruction_installs_the_xblock():
    install_lines = [
        line for line in README.splitlines() if re.search(r"pip install|INSTALLED_APPS", line)
    ]

    assert install_lines
    for line in install_lines:
        assert not re.search(r"chatgpt|xblock", line, re.IGNORECASE), line


def test_readme_never_claims_shared_state_with_the_xblock():
    lowered = flat(README).lower()

    assert "shares" not in lowered and "shared state" not in lowered


# --- Limits, operations, verification (SPEC sections 4, 8, 10) ---------------


def test_limits_section_lists_every_fixed_limit():
    limits = flat(section("Limits"))

    for expected in (
        "30 s",
        "`max_retries` 0",
        "1 to 4000 characters",
        "16000 characters",
        "last 50 messages",
        "last 20 stored messages",
        "2500 characters",
        "30 chapters",
        "12 subsections",
    ):
        assert expected in limits


def test_overview_description_names_every_kind_of_skipped_block():
    when = flat(section("When the tab appears"))

    for expected in ("staff-only", "hidden", "not yet released", "content group or cohort"):
        assert expected in when


def test_storage_note_does_not_claim_account_retirement_deletes_conversations():
    # Open edX retires (scrubs) accounts instead of deleting auth_user rows, so the
    # cascade on user deletion does not remove a retired learner's conversations.
    storage = flat(section("Behaviour and data"))

    assert "Rows are deleted with the user account" not in storage
    assert "retire" in storage


def test_known_limitations_cover_retirement_with_a_manual_deletion_step():
    limitations = flat(section("Known limitations"))

    assert "USER_RETIRE_LMS_MISC" in limitations
    assert (
        './manage.py lms shell -c "from openedx_ai_assistant.models import Conversation; '
        'Conversation.objects.filter(user_id=<user_id>).delete()"'
    ) in limitations
    for expected in ("rate limit", "translat", "real LMS", "one hour"):
        assert expected in limitations


def test_logging_note_warns_about_debug_level_sdk_logging():
    operations = flat(section("Logging"))

    assert "DEBUG" in operations
    assert "`openai`" in operations and "`httpx`" in operations


def test_manual_real_lms_checks_are_listed_and_not_claimed_as_run():
    manual = section("Manual verification in a real LMS")
    steps = re.findall(r"^\d+\. ", manual, re.MULTILINE)

    assert len(steps) >= 5
    assert "not run by `scripts/test.sh`" in flat(manual)


def test_single_test_command_is_documented():
    development = flat(section("Development and tests"))

    assert "`scripts/test.sh`" in development
    assert "Docker" in development
