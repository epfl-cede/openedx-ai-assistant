"""Slice 2: ``lms.py`` adapter seam + signature verification against the
pinned edx-platform baseline.

The observable behavior under test:

1. ``openedx_ai_assistant.lms`` re-exports exactly the edx-platform symbols in
   IMPLEMENTATION_PLAN.md section 2.4, and nothing else.
2. Every wrapped callable exists in the baseline source at the recorded
   ``file:line`` with the parameters the adapter relies on, and the fakes
   injected by ``tests.settings`` have identical signatures.
"""

from __future__ import annotations

import ast
import importlib
import inspect
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = ROOT / "tests" / "fixtures" / "edx_platform"

RECORDED_EDX_PLATFORM_SHA = "83d5f8ad8406100c592860326a9b41d0d1ab5933"

# Each entry maps an ``lms.py`` adapter name to the edx-platform symbol it
# re-exports and the baseline ``file:line`` recorded in the plan. For class
# adapters, ``class_line``/``method``/``method_line`` target the member method
# whose signature the adapter relies on. ``signature`` is the canonical
# parameter string the adapter expects (self/cls omitted).
ADAPTER_SPECS = [
    {
        "adapter": "EnrolledTab",
        "module": "lms.djangoapps.courseware.tabs",
        "symbol": "EnrolledTab",
        "file": "lms/djangoapps/courseware/tabs.py",
        "class_line": 21,
        "method": "is_enabled",
        "method_line": 26,
        "signature": "(course, user=None)",
    },
    {
        "adapter": "TabFragmentViewMixin",
        "module": "xmodule.tabs",
        "symbol": "TabFragmentViewMixin",
        "file": "xmodule/tabs.py",
        "class_line": 246,
        "method": "render_to_fragment",
        "method_line": 287,
        "signature": "(request, course, **kwargs)",
    },
    {
        "adapter": "EdxFragmentView",
        "module": "openedx.core.djangoapps.plugin_api.views",
        "symbol": "EdxFragmentView",
        "file": "openedx/core/djangoapps/plugin_api/views.py",
        "class_line": 19,
        "method": None,
        "method_line": None,
        "signature": None,
    },
    {
        "adapter": "CourseEnrollment",
        "module": "common.djangoapps.student.models",
        "symbol": "CourseEnrollment",
        "file": "common/djangoapps/student/models/course_enrollment.py",
        "class_line": 297,
        "method": "is_enrolled",
        "method_line": 898,
        "signature": "(user, course_key)",
    },
    {
        "adapter": "has_access",
        "module": "lms.djangoapps.courseware.access",
        "symbol": "has_access",
        "file": "lms/djangoapps/courseware/access.py",
        "class_line": None,
        "method": "has_access",
        "method_line": 126,
        "signature": "(user, action, obj, course_key=None)",
    },
    {
        "adapter": "get_course",
        "module": "lms.djangoapps.courseware.courses",
        "symbol": "get_course",
        "file": "lms/djangoapps/courseware/courses.py",
        "class_line": None,
        "method": "get_course",
        "method_line": 83,
        "signature": "(course_id, depth=0)",
    },
    {
        "adapter": "get_course_with_access",
        "module": "lms.djangoapps.courseware.courses",
        "symbol": "get_course_with_access",
        "file": "lms/djangoapps/courseware/courses.py",
        "class_line": None,
        "method": "get_course_with_access",
        "method_line": 99,
        "signature": (
            "(user, action, course_key, depth=0, check_if_enrolled=False, "
            "check_survey_complete=True, check_if_authenticated=False, "
            "allow_not_started_courses=False)"
        ),
    },
    {
        "adapter": "get_course_overview_with_access",
        "module": "lms.djangoapps.courseware.courses",
        "symbol": "get_course_overview_with_access",
        "file": "lms/djangoapps/courseware/courses.py",
        "class_line": None,
        "method": "get_course_overview_with_access",
        "method_line": 139,
        "signature": "(user, action, course_key, check_if_enrolled=False)",
    },
]

# ``CourseKeyField`` is re-exported directly from ``opaque_keys`` (a declared
# dependency), not from edx-platform (plan section 2.4 decision).
COURSE_KEY_FIELD_ADAPTER = (
    "CourseKeyField",
    "opaque_keys.edx.django.models",
    "CourseKeyField",
)

COURSE_KEY_FIELD_WRAPPER_LINE = 67
COURSE_OVERVIEW_IMPORT_LINE = 23
COURSE_OVERVIEW_ID_LINE = 73


def _fixture_source(relpath: str) -> str:
    return (FIXTURE_ROOT / relpath).read_text(encoding="utf-8")


def _find_node(source: str, line: int, *node_types: type) -> ast.AST:
    tree = ast.parse(source)
    matches = [
        node
        for node in ast.walk(tree)
        if getattr(node, "lineno", None) == line and isinstance(node, node_types)
    ]
    if len(matches) != 1:
        raise AssertionError(
            f"expected exactly one {node_types} at line {line}, got {len(matches)}"
        )
    return matches[0]


def _format_ast_params(args: ast.arguments) -> str:
    positional = [arg for arg in list(args.posonlyargs) + list(args.args) if arg.arg not in ("self", "cls")]
    parts: list[str] = []
    num_defaults = len(args.defaults)
    for index, arg in enumerate(positional):
        piece = arg.arg
        if index >= len(positional) - num_defaults:
            default = args.defaults[index - (len(positional) - num_defaults)]
            piece += "=" + ast.unparse(default)
        parts.append(piece)
    if args.vararg:
        parts.append("*" + args.vararg.arg)
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        piece = arg.arg
        if default is not None:
            piece += "=" + ast.unparse(default)
        parts.append(piece)
    if args.kwarg:
        parts.append("**" + args.kwarg.arg)
    return "(" + ", ".join(parts) + ")"


def _ast_signature(source: str, line: int, name: str) -> str:
    node = _find_node(source, line, ast.FunctionDef, ast.AsyncFunctionDef)
    assert node.name == name, f"expected {name!r} at line {line}, got {node.name!r}"
    return _format_ast_params(node.args)


def _inspect_signature(obj: object) -> str:
    signature = inspect.signature(obj)
    parts: list[str] = []
    for name, param in signature.parameters.items():
        if name in ("self", "cls"):
            continue
        if param.kind is inspect.Parameter.VAR_POSITIONAL:
            parts.append("*" + name)
        elif param.kind is inspect.Parameter.VAR_KEYWORD:
            parts.append("**" + name)
        else:
            piece = name
            if param.default is not inspect.Parameter.empty:
                piece += "=" + repr(param.default)
            parts.append(piece)
    return "(" + ", ".join(parts) + ")"


def _fake_callable(spec: dict) -> object:
    module = sys.modules[spec["module"]]
    if spec["class_line"] is not None:
        owner = getattr(module, spec["symbol"])
        return getattr(owner, spec["method"])
    return getattr(module, spec["method"])


def _import_lms():
    return importlib.import_module("openedx_ai_assistant.lms")


def test_edx_platform_sha_pin():
    fixture_sha = (FIXTURE_ROOT / "SHA").read_text(encoding="utf-8").strip()
    assert fixture_sha == RECORDED_EDX_PLATFORM_SHA
    passed_sha = os.environ.get("EDX_PLATFORM_SHA")
    if passed_sha is not None:
        assert passed_sha == RECORDED_EDX_PLATFORM_SHA


def test_lms_exports_exact_adapter_symbols():
    lms = _import_lms()
    expected = {spec["adapter"] for spec in ADAPTER_SPECS}
    expected.add(COURSE_KEY_FIELD_ADAPTER[0])
    assert set(lms.__all__) == expected

    for spec in ADAPTER_SPECS:
        fake_symbol = getattr(sys.modules[spec["module"]], spec["symbol"])
        assert getattr(lms, spec["adapter"]) is fake_symbol

    opaque_models = importlib.import_module("opaque_keys.edx.django.models")
    assert lms.CourseKeyField is getattr(
        opaque_models, COURSE_KEY_FIELD_ADAPTER[2]
    )


def test_adapter_signatures_match_baseline():
    for spec in ADAPTER_SPECS:
        if spec["signature"] is None:
            continue
        source = _fixture_source(spec["file"])
        ast_signature = _ast_signature(source, spec["method_line"], spec["method"])
        assert ast_signature == spec["signature"], (
            f"{spec['adapter']}: baseline {ast_signature!r} != "
            f"expected {spec['signature']!r}"
        )
        fake_signature = _inspect_signature(_fake_callable(spec))
        assert fake_signature == spec["signature"], (
            f"{spec['adapter']}: fake {fake_signature!r} != "
            f"baseline {spec['signature']!r}"
        )


def test_edx_fragment_view_baseline_class():
    spec = next(s for s in ADAPTER_SPECS if s["adapter"] == "EdxFragmentView")
    source = _fixture_source(spec["file"])
    node = _find_node(source, spec["class_line"], ast.ClassDef)
    assert node.name == "EdxFragmentView"
    base_names = [ast.unparse(base) for base in node.bases]
    assert "FragmentView" in base_names


def test_course_key_field_provenance():
    wrapper_source = _fixture_source(
        "openedx/core/djangoapps/xmodule_django/models.py"
    )
    wrapper = _find_node(wrapper_source, COURSE_KEY_FIELD_WRAPPER_LINE, ast.ClassDef)
    assert wrapper.name == "CourseKeyField"
    assert [ast.unparse(base) for base in wrapper.bases] == [
        "opaque_keys.edx.django.models.CourseKeyField"
    ]

    overview_source = _fixture_source(
        "openedx/core/djangoapps/content/course_overviews/models.py"
    )
    import_node = _find_node(
        overview_source, COURSE_OVERVIEW_IMPORT_LINE, ast.ImportFrom
    )
    assert import_node.module == "opaque_keys.edx.django.models"
    assert any(alias.name == "CourseKeyField" for alias in import_node.names)

    id_assignment = _find_node(
        overview_source, COURSE_OVERVIEW_ID_LINE, ast.Assign
    )
    assert len(id_assignment.targets) == 1
    assert id_assignment.targets[0].id == "id"
    call = id_assignment.value
    assert isinstance(call, ast.Call)
    assert call.func.id == "CourseKeyField"
    kwargs = {keyword.arg: ast.unparse(keyword.value) for keyword in call.keywords}
    assert kwargs == {
        "db_index": "True",
        "primary_key": "True",
        "max_length": "255",
    }
