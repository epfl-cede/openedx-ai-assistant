"""Verify every wrapped Open edX API against the fixed source revision."""

import ast
import os
import subprocess
from functools import cmp_to_key
from importlib import metadata
from pathlib import Path
from types import SimpleNamespace

from openedx_ai_assistant import lms

ROOT = Path(__file__).resolve().parents[1]
EDX_ROOT = Path(os.environ.get("EDX_PLATFORM_TEST_ROOT", "/edx-platform"))
EDX_SHA = os.environ.get("EDX_PLATFORM_SHA", "83d5f8ad8406100c592860326a9b41d0d1ab5933")


def _source(path):
    result = subprocess.run(
        ["git", "-C", str(EDX_ROOT), "show", f"{EDX_SHA}:{path}"],
        check=True,
        text=True,
        capture_output=True,
    )
    return result.stdout


def _definition(path, name, decorators=(), parent=None):
    tree = ast.parse(_source(path), filename=path)
    scope = tree
    if parent:
        parents = [
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == parent
        ]
        assert len(parents) == 1, (path, parent)
        scope = parents[0]
    candidates = [
        node
        for node in scope.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and node.name == name
    ]
    assert len(candidates) == 1, (path, name)
    node = candidates[0]
    if decorators:
        assert {
            decorator.id
            for decorator in node.decorator_list
            if isinstance(decorator, ast.Name)
        } >= set(decorators)
    if isinstance(node, ast.ClassDef):
        return []
    arguments = node.args.posonlyargs + node.args.args
    return [argument.arg for argument in arguments]


def _execute_definition(path, name, namespace):
    """Execute one unmodified LMS definition with its external APIs injected."""
    tree = ast.parse(_source(path), filename=path)
    definitions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == name
    ]
    assert len(definitions) == 1, (path, name)
    module = ast.fix_missing_locations(ast.Module(body=definitions, type_ignores=[]))
    exec(compile(module, path, "exec"), namespace)


def _keyword(path, function_name, keyword):
    tree = ast.parse(_source(path), filename=path)
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == function_name
    ]
    return any(argument.arg == keyword for call in calls for argument in call.keywords)


def test_course_tab_and_access_adapter_signatures():
    assert _definition(
        "lms/djangoapps/courseware/tabs.py",
        "is_enabled",
        {"classmethod"},
        "EnrolledTab",
    ) == ["cls", "course", "user"]
    assert _definition(
        "lms/djangoapps/courseware/courses.py", "get_course_with_access"
    )[:6] == [
        "user",
        "action",
        "course_key",
        "depth",
        "check_if_enrolled",
        "check_survey_complete",
    ]
    _definition("lms/djangoapps/courseware/exceptions.py", "CourseAccessRedirect")
    assert _definition(
        "common/djangoapps/student/models/course_enrollment.py",
        "is_enrolled",
        {"classmethod"},
        "CourseEnrollment",
    ) == ["cls", "user", "course_key"]
    assert _definition("lms/djangoapps/courseware/access.py", "has_access") == [
        "user",
        "action",
        "obj",
        "course_key",
    ]


def test_fragment_course_store_and_overview_adapter_signatures():
    assert _definition(
        "xmodule/tabs.py", "render_to_fragment", parent="TabFragmentViewMixin"
    )[:3] == ["self", "request", "course"]
    assert _definition("xmodule/modulestore/django.py", "modulestore") == []
    assert _definition(
        "xmodule/modulestore/mixed.py", "get_course", parent="MixedModuleStore"
    ) == ["self", "course_key", "depth"]
    assert _definition(
        "openedx/core/djangoapps/content/course_overviews/models.py",
        "get_from_id",
        {"classmethod"},
        "CourseOverview",
    )[:2] == ["cls", "course_id"]


def test_course_key_field_and_public_visibility_contract():
    assert "CourseKeyField(max_length=255, db_index=True)" in _source(
        "common/djangoapps/course_action_state/models.py"
    )
    assert _keyword(
        "common/djangoapps/course_action_state/models.py",
        "CourseKeyField",
        "max_length",
    )
    assert _keyword(
        "common/djangoapps/course_action_state/models.py",
        "CourseKeyField",
        "db_index",
    )
    assert "visible_to_staff_only = " in _source("xmodule/modulestore/inheritance.py")


def test_registered_route_uses_the_baseline_course_id_capture():
    constants = _source("openedx/core/constants.py")
    assert (
        "COURSE_ID_PATTERN = COURSE_KEY_PATTERN.replace('course_key_string', 'course_id')"
        in constants
    )
    adapter_source = (ROOT / "openedx_ai_assistant" / "lms.py").read_text()
    assert "from openedx.core.constants import COURSE_ID_PATTERN" in adapter_source
    assert "course_id_pattern" in adapter_source


def test_installed_tab_uses_real_lms_dynamic_menu_assembly(monkeypatch):
    """Run the pinned collector and menu functions, not a package-owned substitute."""
    course = SimpleNamespace(
        id="course-v1:Example+Course+2026",
        other_course_settings={
            "ai_assistant": {
                "base_url": "https://gateway.example.com/v1",
                "model_name": "provider-model-id",
            }
        },
        tabs=[SimpleNamespace(type="courseware", priority=10)],
    )
    learner = SimpleNamespace(is_authenticated=True)
    monkeypatch.setattr(lms, "is_enrolled_or_staff", lambda user, requested: True)
    monkeypatch.setattr(lms, "get_course_block", lambda course_key: course)

    class InstalledPlugins:
        @classmethod
        def get_available_plugins(cls):
            entries = metadata.entry_points(group="openedx.course_tab")
            return {entry.name: entry.load() for entry in entries}

    manager_namespace = {
        "PluginManager": InstalledPlugins,
        "cmp_to_key": cmp_to_key,
        "COURSE_TAB_NAMESPACE": "openedx.course_tab",
    }
    _execute_definition(
        "openedx/core/lib/course_tabs.py", "CourseTabPluginManager", manager_namespace
    )

    class PersistedTabs:
        @classmethod
        def iterate_displayable(cls, requested_course, user):
            return list(requested_course.tabs)

    menu_namespace = {
        "CourseTabPluginManager": manager_namespace["CourseTabPluginManager"],
        "CourseTabList": PersistedTabs,
        "user_can_skip_entrance_exam": lambda user, requested_course: True,
        "has_access": lambda *args: False,
        "_": lambda text: text,
    }
    _execute_definition(
        "lms/djangoapps/courseware/tabs.py", "_get_dynamic_tabs", menu_namespace
    )
    _execute_definition(
        "lms/djangoapps/courseware/tabs.py", "get_course_tab_list", menu_namespace
    )

    first_menu = menu_namespace["get_course_tab_list"](learner, course)
    second_menu = menu_namespace["get_course_tab_list"](learner, course)

    assert [tab.type for tab in first_menu] == ["courseware", "ai_assistant"]
    assert [tab.type for tab in second_menu] == ["courseware", "ai_assistant"]
    assert [tab.type for tab in course.tabs] == ["courseware"]
    assistant = first_menu[-1]
    assert assistant.name == "AI Assistant"
    assert (
        assistant.link_func(course, lambda name, args: f"/{name}/{'/'.join(args)}/")
        == "/course_tab_view/course-v1:Example+Course+2026/ai_assistant/"
    )
