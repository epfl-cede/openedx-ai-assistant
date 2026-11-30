"""Slice 1: packaging metadata and LMS registration entry points.

These tests assert the *observable* distribution metadata without importing
edx-platform:

- distribution name and Python requirement;
- the ``openedx.course_tab`` entry point ``ai_assistant``;
- the ``lms.djangoapp`` entry point ``openedx_ai_assistant``;
- package data for templates / static / migrations;
- no ``chatgpt-xblock`` / ``chatgptxblock`` dependency, import, or vendored
  ``ai_endpoint`` module.
"""

from __future__ import annotations

import importlib.metadata
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = ROOT / "openedx_ai_assistant"
PYPROJECT = ROOT / "pyproject.toml"

FORBIDDEN_DEP_SUBSTRINGS = ("chatgpt-xblock", "chatgptxblock")
FORBIDDEN_SOURCE_SUBSTRINGS = ("chatgptxblock", "ai_endpoint")


def _load_pyproject() -> dict:
    if not PYPROJECT.exists():
        raise AssertionError(
            "pyproject.toml is missing: distribution metadata is not declared"
        )
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


def test_project_metadata():
    project = _load_pyproject()["project"]
    assert project["name"] == "openedx-ai-assistant"
    assert project["requires-python"] == ">=3.11"
    assert project["version"]


def test_course_tab_entry_point():
    entry_points = _load_pyproject()["project"]["entry-points"]
    course_tab = entry_points["openedx.course_tab"]
    assert course_tab["ai_assistant"] == "openedx_ai_assistant.tabs:AIAssistantTab"


def test_lms_djangoapp_entry_point():
    entry_points = _load_pyproject()["project"]["entry-points"]
    lms_djangoapp = entry_points["lms.djangoapp"]
    assert (
        lms_djangoapp["openedx_ai_assistant"]
        == "openedx_ai_assistant.apps:AIAssistantConfig"
    )


def test_package_data_declared():
    data = _load_pyproject()
    package_data = data["tool"]["setuptools"]["package-data"]
    patterns = package_data["openedx_ai_assistant"]
    joined = "\n".join(patterns)
    for required in ("templates", "static", "migrations"):
        assert required in joined, f"package data must include {required}"


def test_expected_dependencies_declared():
    dependencies = " ".join(_load_pyproject()["project"]["dependencies"]).lower()
    assert "django" in dependencies
    assert "openai" in dependencies


def test_no_forbidden_dependency():
    data = _load_pyproject()
    dependencies = list(data["project"].get("dependencies", []))
    for group in data["project"].get("optional-dependencies", {}).values():
        dependencies.extend(group)
    for dependency in dependencies:
        lowered = dependency.lower()
        for forbidden in FORBIDDEN_DEP_SUBSTRINGS:
            assert forbidden not in lowered, f"forbidden dependency: {dependency}"


def test_package_skeleton_exists():
    assert PACKAGE_DIR.is_dir(), "openedx_ai_assistant package directory is missing"
    for module in ("__init__.py", "apps.py", "tabs.py"):
        assert (PACKAGE_DIR / module).is_file(), f"missing package module {module}"


def test_no_forbidden_import_or_vendored_module():
    assert PACKAGE_DIR.is_dir(), "openedx_ai_assistant package directory is missing"
    python_files = sorted(PACKAGE_DIR.rglob("*.py"))
    assert python_files, "no Python modules found in openedx_ai_assistant/"
    for path in python_files:
        source = path.read_text(encoding="utf-8").lower()
        for forbidden in FORBIDDEN_SOURCE_SUBSTRINGS:
            assert forbidden not in source, f"{forbidden!r} found in {path}"
    assert not (PACKAGE_DIR / "ai_endpoint.py").exists(), (
        "vendored ai_endpoint.py must not exist"
    )


def test_entry_point_targets_importable():
    from django.apps import AppConfig

    from openedx_ai_assistant.apps import AIAssistantConfig
    from openedx_ai_assistant.tabs import AIAssistantTab

    assert isinstance(AIAssistantConfig, type)
    assert issubclass(AIAssistantConfig, AppConfig)
    assert AIAssistantConfig.name == "openedx_ai_assistant"
    assert isinstance(AIAssistantTab, type)


def test_installed_entry_points_resolve():
    entry_points = importlib.metadata.entry_points()
    course_tab = {
        ep.name: ep.value for ep in entry_points.select(group="openedx.course_tab")
    }
    lms_djangoapp = {
        ep.name: ep.value for ep in entry_points.select(group="lms.djangoapp")
    }
    assert (
        course_tab.get("ai_assistant")
        == "openedx_ai_assistant.tabs:AIAssistantTab"
    )
    assert (
        lms_djangoapp.get("openedx_ai_assistant")
        == "openedx_ai_assistant.apps:AIAssistantConfig"
    )
