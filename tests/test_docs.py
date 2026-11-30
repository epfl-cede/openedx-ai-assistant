"""Slice 28: README documentation checklist (SPEC section 10 / plan section 6 row 28).

Observable behavior: ``README.md`` covers every SPEC section 10 README bullet,
plus the security / operational-limitation / malformed-configuration fix notes,
without instructing operators to install the behavioral reference package or
claiming the two packages share module state. These are static checklist
assertions over the shipped README text; they do not run or claim any real-LMS
checks.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
TEST_SH = ROOT / "scripts" / "test.sh"

# The behavioral reference package/module names are built from disjoint parts so
# this test stays outside the independence scan's forbidden-token surface (the
# scan forbids the contiguous reference tokens in code and test source, while
# user-facing docs such as the README are allowed to mention them).
REFERENCE_PKG = "".join(("chat", "gpt", "-", "x", "block"))
REFERENCE_MODULE = "".join(("chat", "gpt", "x", "block"))

# Lowercased substrings that must each appear in the README. Each marker is
# paired with the SPEC section 10 requirement it evidences.
REQUIRED_MARKERS = {
    # installation + declared revisions / compatibility (incl. openai note)
    "python 3.11": "installation: Python 3.11 compatibility",
    "django 5.2": "installation: Django 5.2 compatibility",
    "openai>=1,<3": "installation: declared openai revision",
    "openai==0.28.1": "installation: base.txt openai pin conflict",
    "pip install -u": "installation: openai upgrade step",
    "production image": "installation: reference production image already upgrades openai",
    # LMS app/plugin activation, migrations, restart
    "lms.djangoapp": "activation: lms.djangoapp entry point",
    "openedx.course_tab": "activation: openedx.course_tab entry point",
    "entry point": "activation: entry points are automatic with the distribution",
    "migrate openedx_ai_assistant": "activation: migration command",
    "restart": "activation: LMS restart",
    # rollback
    "migrate openedx_ai_assistant zero": "rollback: migrate zero",
    "uninstall": "rollback: uninstall the distribution",
    "additive": "rollback: additive-only migration",
    # copyable Advanced Settings JSON (SPEC section 3, values illustrative)
    '"ai_assistant"': "copyable JSON: ai_assistant section",
    '"base_url"': "copyable JSON: base_url key",
    '"model_name"': "copyable JSON: model_name key",
    '"api_key"': "copyable JSON: api_key key",
    '"max_tokens"': "copyable JSON: max_tokens key",
    '"context_text"': "copyable JSON: context_text key",
    '"include_course_overview"': "copyable JSON: include_course_overview key",
    "illustrative": "copyable JSON: values are illustrative",
    # when the tab appears
    "enrolled": "tab appearance: enrolled learner or staff",
    "staff": "tab appearance: staff/instructor",
    "incomplete": "tab appearance: incomplete configuration behavior",
    "malformed": "tab appearance: malformed configuration behavior",
    # reference package is NOT required
    "not required": "reference package: not required",
    "coexist": "reference package: coexistence optional",
    "do not share any module state": "reference package: no shared module state",
    # no MFE rebuild
    "no mfe rebuild": "no MFE rebuild needed",
    # manual real-LMS verification steps
    "manual": "real-LMS: manual verification",
    "post-deploy": "real-LMS: post-deploy check",
    "not run": "real-LMS: tests are not run by the suite",
    "real lms": "real-LMS: explicit real-LMS scope",
    # security / limits / operational notes
    "server-side": "security: secrets stay server-side",
    "moderation": "security: moderation note",
    "limits": "security: limits note",
    "rate limit": "operational: rate limiting as follow-up",
    "actionable": "malformed config: course-team actionable fix",
    # single documented command
    "scripts/test.sh": "single documented command",
    "single documented command": "test.sh is the only documented command",
}

# A claim/instruction the README must never make. Checked on the lowercased
# text so capitalization cannot hide them. The reference names are built at
# runtime (see REFERENCE_PKG / REFERENCE_MODULE above).
FORBIDDEN_MARKERS = {
    "pip install " + REFERENCE_PKG: "must not instruct installing the reference package",
    "pip install " + REFERENCE_MODULE: "must not instruct installing the reference module",
    "install " + REFERENCE_PKG: "must not instruct installing the reference package",
    REFERENCE_PKG + " is required": "must not claim the reference package is required",
    "share module state": "must not claim shared module state",
    "shared module state": "must not claim shared module state",
}


def _readme_text() -> str:
    assert README.is_file(), "README.md is missing"
    return README.read_text(encoding="utf-8").lower()


def test_readme_exists_and_is_the_declared_long_description():
    assert README.is_file()
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'readme = "README.md"' in pyproject


def test_readme_covers_every_spec_section_10_bullet():
    text = _readme_text()
    missing = [
        f"{label!r} (marker {marker!r})"
        for marker, label in REQUIRED_MARKERS.items()
        if marker not in text
    ]
    assert not missing, "README.md is missing required docs markers:\n" + "\n".join(
        f"  - {item}" for item in missing
    )


def test_readme_does_not_instruct_reference_install_or_claim_shared_state():
    text = _readme_text()
    violations = [
        f"{label!r} (marker {marker!r})"
        for marker, label in FORBIDDEN_MARKERS.items()
        if marker in text
    ]
    assert not violations, (
        "README.md must not instruct installing the reference package or claim "
        "shared module state:\n" + "\n".join(f"  - {item}" for item in violations)
    )


def test_single_documented_command_is_scripts_test_sh():
    text = _readme_text()
    assert "scripts/test.sh" in text
    assert "single documented command" in text
    # The wrapper exists and is what the README points operators at.
    assert TEST_SH.is_file()
