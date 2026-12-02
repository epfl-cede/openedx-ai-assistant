"""Signature verification of the edx-platform seam (SPEC section 8; plan section 3).

``openedx_ai_assistant/lms.py`` is the only module importing edx-platform, and the
test suite replaces it with ``tests/fake_lms.py``. edx-platform is never installed
or put on ``sys.path``, so nothing here imports it: the baseline sources exported
by ``scripts/test.sh`` stage 1 at ``EDX_PLATFORM_SHA`` into
``$EDX_PLATFORM_BASELINE`` are parsed with ``ast`` and checked so that

- every import in ``lms.py`` resolves to a name the baseline defines;
- every platform call in ``lms.py`` binds to the baseline signature;
- ``fake_lms`` exposes ``lms.py``'s public names with the same signatures, its
  copies of platform classes are the baseline classes verbatim (docstrings
  aside), and its permission helpers have the baseline signatures;
- the platform contracts the plugin relies on without wrapping still hold.

A drifted baseline or fake fails here. Missing inputs fail; they never skip.
"""

import ast
import copy
import inspect
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from tests import fake_lms

REPO_DIR = Path(__file__).resolve().parent.parent
LMS_SOURCE = REPO_DIR / "openedx_ai_assistant" / "lms.py"
FAKE_LMS_SOURCE = REPO_DIR / "tests" / "fake_lms.py"

COURSEWARE_TABS = "lms/djangoapps/courseware/tabs.py"
XMODULE_TABS = "xmodule/tabs.py"
MIXED_MODULESTORE = "xmodule/modulestore/mixed.py"

# Plan section 3: the platform symbols lms.py wraps, and nothing else.
PLANNED_LMS_IMPORTS = {
    ("lms.djangoapps.courseware.tabs", "EnrolledTab"),
    ("xmodule.tabs", "TabFragmentViewMixin"),
    ("xmodule.modulestore.django", "modulestore"),
    ("xmodule.modulestore.exceptions", "ItemNotFoundError"),
}


# --- source helpers -----------------------------------------------------------

def _baseline_dir():
    baseline = os.environ.get("EDX_PLATFORM_BASELINE")
    assert baseline, "EDX_PLATFORM_BASELINE must point at the exported edx-platform baseline"
    assert os.environ.get("EDX_PLATFORM_SHA"), "EDX_PLATFORM_SHA must name the baseline commit"
    return Path(baseline)


def _baseline_tree(path):
    file = _baseline_dir() / path
    assert file.is_file(), (
        f"baseline {path} not exported to {file}; add it to BASELINE_FILES in scripts/test.sh"
    )
    return ast.parse(file.read_text(), filename=path)


def _baseline_module_path(module):
    base = module.replace(".", "/")
    for candidate in (f"{base}.py", f"{base}/__init__.py"):
        if (_baseline_dir() / candidate).is_file():
            return candidate
    pytest.fail(f"baseline module {module} not exported; add its file to BASELINE_FILES in scripts/test.sh")


def _source_tree(path):
    assert path.is_file(), f"{path} does not exist"
    return ast.parse(path.read_text(), filename=str(path))


def _top_level_names(tree):
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
    return names


def _find(tree, qualname):
    """Find ``Name`` or ``Class.member`` among top-level (then class-level) statements."""
    scope = tree
    for part in qualname.split("."):
        matches = [
            node for node in scope.body
            if (getattr(node, "name", None) == part)
            or (isinstance(node, ast.Assign) and any(getattr(t, "id", None) == part for t in node.targets))
        ]
        assert len(matches) == 1, f"expected exactly one definition of {qualname}, found {len(matches)}"
        scope = matches[0]
    return scope


def _without_docstrings(node):
    node = copy.deepcopy(node)
    for child in ast.walk(node):
        body = getattr(child, "body", None)
        if (
            isinstance(child, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            child.body = body[1:] or [ast.Pass()]
    return node


def _class_members(classdef):
    """``{member name: ast dump without docstrings}`` for methods and class attributes."""
    members = {}
    for node in _without_docstrings(classdef).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            members[node.name] = ast.dump(node)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                members[target.id] = ast.dump(node)
    return members


def _dict_value(dict_node, key):
    """Value node for a literal ``key`` in a parsed dict display."""
    assert isinstance(dict_node, ast.Dict), f"expected a dict literal, got {ast.unparse(dict_node)[:80]}"
    keys = [ast.literal_eval(k) if k is not None else None for k in dict_node.keys]
    assert key in keys, f"{key!r} not in {keys}"
    return dict_node.values[keys.index(key)]


def _keyword(call, name):
    """Value node of keyword argument ``name`` in a parsed call."""
    assert isinstance(call, ast.Call), f"expected a call, got {ast.unparse(call)[:80]}"
    values = [k.value for k in call.keywords if k.arg == name]
    assert len(values) == 1, f"{ast.unparse(call)[:80]} has no single {name}= keyword"
    return values[0]


def _default(node):
    try:
        return ast.literal_eval(node)
    except ValueError:
        return ast.unparse(node)


def _signature(funcdef, *, drop_first=False):
    """``inspect.Signature`` of a parsed function (literal defaults, no annotations)."""
    args = funcdef.args
    positional = args.posonlyargs + args.args
    defaults = [inspect.Parameter.empty] * (len(positional) - len(args.defaults))
    defaults += [_default(d) for d in args.defaults]
    params = []
    for index, (arg, default) in enumerate(zip(positional, defaults)):
        kind = (
            inspect.Parameter.POSITIONAL_ONLY if index < len(args.posonlyargs)
            else inspect.Parameter.POSITIONAL_OR_KEYWORD
        )
        params.append(inspect.Parameter(arg.arg, kind, default=default))
    if args.vararg:
        params.append(inspect.Parameter(args.vararg.arg, inspect.Parameter.VAR_POSITIONAL))
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        params.append(inspect.Parameter(
            arg.arg, inspect.Parameter.KEYWORD_ONLY,
            default=inspect.Parameter.empty if default is None else _default(default),
        ))
    if args.kwarg:
        params.append(inspect.Parameter(args.kwarg.arg, inspect.Parameter.VAR_KEYWORD))
    if drop_first:
        params = params[1:]
    return inspect.Signature(params)


def _assert_call_binds(call, signature, label):
    assert not any(isinstance(a, ast.Starred) for a in call.args), f"{label}: *args call not verifiable"
    assert all(k.arg for k in call.keywords), f"{label}: **kwargs call not verifiable"
    try:
        signature.bind(*[object()] * len(call.args), **{k.arg: object() for k in call.keywords})
    except TypeError as error:
        pytest.fail(f"lms.py call {ast.unparse(call)} does not bind to baseline {label}{signature}: {error}")


def _lms_imports():
    imports = set()
    for node in ast.walk(_source_tree(LMS_SOURCE)):
        if isinstance(node, ast.Import):
            pytest.fail(f"lms.py may only use 'from <platform module> import <name>': {ast.unparse(node)}")
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"lms.py must not import relatively: {ast.unparse(node)}"
            imports.update((node.module, alias.name) for alias in node.names)
    return imports


def _module_all(tree):
    return ast.literal_eval(_find(tree, "__all__").value)


# --- lms.py against the baseline ---------------------------------------------

def test_lms_imports_exactly_the_planned_platform_symbols():
    assert _lms_imports() == PLANNED_LMS_IMPORTS


@pytest.mark.parametrize("module, name", sorted(PLANNED_LMS_IMPORTS))
def test_lms_import_resolves_to_a_baseline_definition(module, name):
    assert (module, name) in _lms_imports()
    path = _baseline_module_path(module)

    assert name in _top_level_names(_baseline_tree(path)), f"{name} is not defined in baseline {path}"


def test_lms_modulestore_calls_bind_to_baseline_mixed_modulestore():
    modulestore_signature = _signature(_find(_baseline_tree("xmodule/modulestore/django.py"), "modulestore"))
    mixed = _baseline_tree(MIXED_MODULESTORE)
    checked = set()
    for node in ast.walk(_source_tree(LMS_SOURCE)):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id == "modulestore":
            _assert_call_binds(node, modulestore_signature, "modulestore")
            checked.add("modulestore")
        elif (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Call)
            and isinstance(node.func.value.func, ast.Name)
            and node.func.value.func.id == "modulestore"
        ):
            label = f"MixedModuleStore.{node.func.attr}"
            _assert_call_binds(node, _signature(_find(mixed, label), drop_first=True), label)
            checked.add(label)

    assert checked == {"modulestore", "MixedModuleStore.get_course", "MixedModuleStore.get_item"}


def test_lms_modulestore_is_the_mixed_modulestore():
    modulestore_setting = _find(_baseline_tree("lms/envs/common.py"), "MODULESTORE").value
    engine = _dict_value(_dict_value(modulestore_setting, "default"), "ENGINE")

    assert ast.literal_eval(engine) == "xmodule.modulestore.mixed.MixedModuleStore"


def test_baseline_get_course_returns_none_for_a_missing_course():
    get_course = _find(_baseline_tree(MIXED_MODULESTORE), "MixedModuleStore.get_course")
    handlers = [h for node in ast.walk(get_course) if isinstance(node, ast.Try) for h in node.handlers]

    assert any(
        isinstance(h.type, ast.Name) and h.type.id == "ItemNotFoundError"
        and len(h.body) == 1 and isinstance(h.body[0], ast.Return)
        and isinstance(h.body[0].value, ast.Constant) and h.body[0].value.value is None
        for h in handlers
    )


# --- fake_lms against lms.py and the baseline ---------------------------------

def test_lms_seam_resolves_to_the_fake_in_tests():
    import openedx_ai_assistant
    import openedx_ai_assistant.lms

    assert openedx_ai_assistant.lms is fake_lms
    assert sys.modules["openedx_ai_assistant.lms"] is fake_lms


def test_fake_lms_exports_the_public_names_of_lms():
    lms_all = _module_all(_source_tree(LMS_SOURCE))

    assert sorted(fake_lms.__all__) == sorted(lms_all)
    assert set(lms_all) <= _top_level_names(_source_tree(LMS_SOURCE))
    assert all(hasattr(fake_lms, name) for name in lms_all)


def test_fake_lms_functions_have_the_lms_signatures():
    lms_tree = _source_tree(LMS_SOURCE)
    adapters = [
        node.name for node in lms_tree.body
        if isinstance(node, ast.FunctionDef) and node.name in _module_all(lms_tree)
    ]

    assert sorted(adapters) == ["get_about_html", "get_course"]
    for name in adapters:
        assert inspect.signature(getattr(fake_lms, name)) == _signature(_find(lms_tree, name)), name


@pytest.mark.parametrize("name, baseline_path", [
    ("EnrolledTab", COURSEWARE_TABS),
    ("TabFragmentViewMixin", XMODULE_TABS),
])
def test_fake_platform_class_is_the_baseline_class(name, baseline_path):
    fake_class = _find(_source_tree(FAKE_LMS_SOURCE), name)
    baseline_class = _find(_baseline_tree(baseline_path), name)

    assert [ast.dump(b) for b in fake_class.bases] == [ast.dump(b) for b in baseline_class.bases]
    assert _class_members(fake_class) == _class_members(baseline_class)


def test_fake_course_tab_has_the_baseline_attributes_and_init():
    fake_members = _class_members(_find(_source_tree(FAKE_LMS_SOURCE), "CourseTab"))
    baseline_class = _find(_baseline_tree(XMODULE_TABS), "CourseTab")
    baseline_members = _class_members(baseline_class)
    baseline_attributes = {
        target.id for node in baseline_class.body if isinstance(node, ast.Assign) for target in node.targets
    }

    assert baseline_attributes | {"__init__"} <= set(fake_members)
    for member, dump in fake_members.items():
        assert dump == baseline_members.get(member), f"fake CourseTab.{member} differs from the baseline"


def test_fake_permission_helpers_have_the_baseline_signatures():
    tabs_imports = {
        (node.module, alias.name)
        for node in _baseline_tree(COURSEWARE_TABS).body if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    student_models = _baseline_tree("common/djangoapps/student/models/__init__.py")

    assert ("lms.djangoapps.courseware.access", "has_access") in tabs_imports
    assert ("common.djangoapps.student.models", "CourseEnrollment") in tabs_imports
    assert any(
        isinstance(node, ast.ImportFrom) and node.level == 1 and node.module == "course_enrollment"
        and [a.name for a in node.names] == ["*"]
        for node in student_models.body
    )
    assert inspect.signature(fake_lms.has_access) == _signature(
        _find(_baseline_tree("lms/djangoapps/courseware/access.py"), "has_access"))
    assert inspect.signature(fake_lms.CourseEnrollment.is_enrolled) == _signature(
        _find(_baseline_tree("common/djangoapps/student/models/course_enrollment.py"),
              "CourseEnrollment.is_enrolled"),
        drop_first=True,
    )


# --- platform contracts relied on without a wrapper ------------------------------

def test_dynamic_tabs_are_built_from_an_empty_dict_and_checked_with_the_user():
    dynamic_tabs = _find(_baseline_tree(COURSEWARE_TABS), "_get_dynamic_tabs")
    calls = [ast.unparse(node) for node in ast.walk(dynamic_tabs) if isinstance(node, ast.Call)]

    assert "getattr(tab_type, 'is_dynamic', False)" in calls
    assert "tab_type({})" in calls
    assert "tab.is_enabled(course, user=user)" in calls


def test_course_tab_view_url_routes_tabs_by_type():
    routes = [
        node for node in ast.walk(_baseline_tree("lms/urls.py"))
        if isinstance(node, ast.Call)
        and any(k.arg == "name" and getattr(k.value, "value", None) == "course_tab_view" for k in node.keywords)
    ]

    assert len(routes) == 1
    pattern = routes[0].args[0]
    assert isinstance(pattern, ast.Call) and isinstance(pattern.func.value, ast.Constant)
    assert pattern.func.value.value.endswith("/tab/(?P<tab_type>[^/]+)/$")
    assert ast.unparse(routes[0].args[1]) == "CourseTabView.as_view()"


def test_course_tab_view_renders_the_tab_fragment_and_reraises_http404():
    views = _baseline_tree("lms/djangoapps/courseware/views/views.py")
    render = _find(views, "CourseTabView.render_to_fragment")
    handle_exceptions = _find(views, "CourseTabView.handle_exceptions")

    assert "tab.render_to_fragment(request, course, **kwargs)" in [
        ast.unparse(node) for node in ast.walk(render) if isinstance(node, ast.Call)
    ]
    assert any(
        isinstance(node, ast.If)
        and "Http404" in {n.id for n in ast.walk(node.test) if isinstance(n, ast.Name)}
        and isinstance(node.body[0], ast.Raise) and node.body[0].exc is None
        for node in handle_exceptions.body
    )


def test_other_course_settings_is_a_dict_course_field():
    field = _find(_baseline_tree("xmodule/course_block.py"), "CourseFields.other_course_settings")

    assert isinstance(field.value, ast.Call) and ast.unparse(field.value.func) == "Dict"


def test_mfe_tab_list_is_built_from_a_course_overview_without_other_course_settings():
    """``is_enabled`` may get a ``CourseOverview``: it has ``id`` but no ``other_course_settings``."""
    get = _find(_baseline_tree("lms/djangoapps/course_home_api/course_metadata/views.py"),
                "CourseHomeMetadataView.get")
    statements = [ast.unparse(node) for node in ast.walk(get) if isinstance(node, ast.Assign)]
    calls = [ast.unparse(node) for node in ast.walk(get) if isinstance(node, ast.Call)]
    assert "course = course_detail(request, request.user.username, course_key)" in statements
    assert "get_course_tab_list(request.user, course)" in calls

    course_detail = _find(_baseline_tree("lms/djangoapps/course_api/api.py"), "course_detail")
    assert ast.unparse(course_detail.body[-1]) == "return overview"
    assert "overview = get_course_overview_with_access(user, get_permission_for_course_about(), course_key)" in [
        ast.unparse(node) for node in course_detail.body if isinstance(node, ast.Assign)
    ]

    overview = _find(_baseline_tree("openedx/core/djangoapps/content/course_overviews/models.py"), "CourseOverview")
    for name in fake_lms.FakeCourseOverview.__dataclass_fields__:
        _find(overview, name)
    members = {getattr(node, "name", None) for node in overview.body} | {
        target.id for node in overview.body if isinstance(node, ast.Assign)
        for target in node.targets if isinstance(target, ast.Name)
    }
    assert "other_course_settings" not in members
    assert "__getattr__" not in members
    assert not hasattr(fake_lms.FakeCourseOverview(id=None), "other_course_settings")


def test_default_start_date_sentinel_is_2030_01_01_utc():
    from openedx_ai_assistant import course_overview

    sentinel = _find(_baseline_tree("xmodule/course_metadata_utils.py"), "DEFAULT_START_DATE")
    course_start = _find(_baseline_tree("xmodule/course_block.py"), "CourseFields.start").value

    assert ast.unparse(sentinel.value) == "datetime(2030, 1, 1, tzinfo=utc)"
    baseline_value = eval(ast.unparse(sentinel.value), {"datetime": datetime, "utc": timezone.utc})
    assert course_overview.DEFAULT_START_DATE == baseline_value
    assert ast.unparse(_keyword(course_start, "default")) == "DEFAULT_START_DATE"
    assert fake_lms.DEFAULT_START_DATE == baseline_value
    assert fake_lms.FakeCourse(id=None).start == baseline_value


# The block fields course_overview reads, by the baseline class that defines them.
OVERVIEW_BLOCK_FIELDS = {
    ("xmodule/course_block.py", "CourseFields"): [
        "display_name", "start", "end", "enrollment_start", "enrollment_end", "self_paced",
    ],
    ("xmodule/modulestore/inheritance.py", "InheritanceMixin"): [
        "visible_to_staff_only", "hide_from_toc", "start", "group_access",
    ],
}


@pytest.mark.parametrize("path, class_name", sorted(OVERVIEW_BLOCK_FIELDS))
def test_fake_block_fields_read_by_the_overview_are_baseline_fields(path, class_name):
    baseline_class = _find(_baseline_tree(path), class_name)
    fake_fields = {
        "CourseFields": set(fake_lms.FakeCourse.__dataclass_fields__),
        "InheritanceMixin": set(fake_lms.FakeBlock.__dataclass_fields__),
    }[class_name]

    for name in OVERVIEW_BLOCK_FIELDS[(path, class_name)]:
        _find(baseline_class, name)
        assert name in fake_fields, f"fake lacks baseline field {class_name}.{name}"


def test_plugin_url_config_uses_the_lms_project_type():
    from openedx_ai_assistant.apps import OpenedxAiAssistantConfig

    lms_type = _find(_baseline_tree("openedx/core/djangoapps/plugins/constants.py"), "ProjectType.LMS")

    assert list(OpenedxAiAssistantConfig.plugin_app["url_config"]) == [ast.literal_eval(lms_type.value)]


def test_test_settings_mirror_lms_atomic_requests():
    from django.conf import settings

    databases = _find(_baseline_tree("openedx/envs/common.py"), "DATABASES").value
    atomic = _dict_value(_dict_value(databases, "default"), "ATOMIC_REQUESTS")

    assert ast.literal_eval(atomic) is True
    assert settings.DATABASES["default"]["ATOMIC_REQUESTS"] is True
