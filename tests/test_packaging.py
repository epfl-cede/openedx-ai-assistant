"""Slice 1: packaging metadata and LMS registration entry points.

These tests assert the *observable* distribution metadata without importing
edx-platform:

- distribution name and Python requirement;
- the ``openedx.course_tab`` entry point ``ai_assistant``;
- the ``lms.djangoapp`` entry point ``openedx_ai_assistant``;
- package data for templates / static / migrations.

The independence/forbidden-dependency scan lives in slice 25
(``scripts/independence_scan.py`` + ``tests/test_independence.py``); it
supersedes the earlier inline forbidden-string checks that used to live here.
"""

from __future__ import annotations

import importlib.metadata
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = ROOT / "openedx_ai_assistant"
PYPROJECT = ROOT / "pyproject.toml"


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


def test_package_skeleton_exists():
    assert PACKAGE_DIR.is_dir(), "openedx_ai_assistant package directory is missing"
    for module in ("__init__.py", "apps.py", "tabs.py"):
        assert (PACKAGE_DIR / module).is_file(), f"missing package module {module}"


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
