"""Distribution and independence checks, run against an installed wheel or sdist.

``scripts/test.sh`` stage 3 builds the wheel and sdist from a clean export of the
checkout, then installs each artifact into a fresh ``python:3.11-slim`` container
that has never seen chatgpt-xblock. That container mounts only ``dist/``, this
directory and ``tests/test_configuration.py`` (run next to this file); the source
package is never on ``sys.path``. ``ASSISTANT_DIST_ARTIFACT`` names the artifact
installed in the container.

These tests need only ``pytest`` and the distribution's own dependencies.
"""

import ast
import importlib
import os
import pkgutil
import re
import sysconfig
import tarfile
import zipfile
from importlib import metadata
from pathlib import Path, PurePosixPath

import pytest
from django.apps import AppConfig

DISTRIBUTION = "openedx-ai-assistant"
PACKAGE = "openedx_ai_assistant"
FORBIDDEN_MODULE = "chatgptxblock"
FORBIDDEN_DISTRIBUTION = re.compile(r"chatgpt[-_.]?xblock", re.IGNORECASE)
# Public functions of chatgpt-xblock's chatgptxblock/ai_endpoint.py; a copy of that
# module (under any file name) would define them.
REFERENCE_AI_ENDPOINT_FUNCTIONS = {
    "get_course_ai_settings",
    "get_course_block",
    "resolve_endpoint",
}
# Modules the LMS imports at runtime; absent here, as in any non-LMS environment.
EDX_PLATFORM_ROOTS = {"lms", "xmodule", "common", "openedx", "cms"}

# Non-Python files and migrations the LMS needs from the installed package.
PACKAGE_ASSETS = [
    "openedx_ai_assistant/templates/openedx_ai_assistant/assistant.html",
    "openedx_ai_assistant/static/openedx_ai_assistant/assistant.js",
    "openedx_ai_assistant/static/openedx_ai_assistant/assistant.css",
    "openedx_ai_assistant/migrations/__init__.py",
    "openedx_ai_assistant/migrations/0001_initial.py",
]
# Additionally shipped in the sdist so the suite can be reproduced from it.
SDIST_ONLY_FILES = [
    "PKG-INFO",
    "pyproject.toml",
    "MANIFEST.in",
    "README.md",
    "LICENSE",
    "scripts/test.sh",
    "tests/settings.py",
    "tests/fake_lms.py",
    "tests/test_configuration.py",
    "tests/install/test_installed_distribution.py",
    "tests/dom/conftest.py",
]
# Modules that need only Django and the declared dependencies (no edx-platform).
LMS_FREE_MODULES = [
    "openedx_ai_assistant",
    "openedx_ai_assistant.apps",
    "openedx_ai_assistant.configuration",
    "openedx_ai_assistant.errors",
    "openedx_ai_assistant.models",
    "openedx_ai_assistant.migrations",
    "openedx_ai_assistant.migrations.0001_initial",
    "openedx_ai_assistant.providers",
    "openedx_ai_assistant.rendering",
]


@pytest.fixture(scope="module")
def django_ready():
    """Minimal Django settings so models and migrations can be imported."""
    import django
    from django.conf import settings

    if not settings.configured:
        settings.configure(
            INSTALLED_APPS=[
                "django.contrib.auth",
                "django.contrib.contenttypes",
                PACKAGE,
            ],
            DATABASES={
                "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
            },
            USE_TZ=True,
        )
        django.setup()


class Artifact:
    """The installed wheel or sdist: member paths and file contents."""

    def __init__(self, path):
        self.path = Path(path)
        self.is_wheel = self.path.suffix == ".whl"
        self.files = self._read()

    def _read(self):
        if self.is_wheel:
            with zipfile.ZipFile(self.path) as archive:
                return {
                    name: archive.read(name)
                    for name in archive.namelist()
                    if not name.endswith("/")
                }
        files = {}
        with tarfile.open(self.path) as archive:
            for member in archive.getmembers():
                if not member.isfile():
                    continue
                # Strip the "openedx_ai_assistant-<version>/" top directory.
                relative = PurePosixPath(*PurePosixPath(member.name).parts[1:])
                files[str(relative)] = archive.extractfile(member).read()
        return files

    def metadata_text(self):
        if self.is_wheel:
            (name,) = [n for n in self.files if n.endswith(".dist-info/METADATA")]
            return self.files[name].decode()
        return self.files["PKG-INFO"].decode()

    def python_sources(self):
        return {
            name: content.decode()
            for name, content in self.files.items()
            if name.endswith(".py")
        }


@pytest.fixture(scope="module")
def artifact():
    path = os.environ.get("ASSISTANT_DIST_ARTIFACT")
    assert path, "ASSISTANT_DIST_ARTIFACT must name the installed wheel or sdist"
    return Artifact(path)


# --- Independence from chatgpt-xblock -------------------------------------------


def test_chatgptxblock_is_not_importable():
    with pytest.raises(ModuleNotFoundError) as excinfo:
        importlib.import_module(FORBIDDEN_MODULE)

    assert excinfo.value.name == FORBIDDEN_MODULE


def test_no_chatgpt_xblock_distribution_is_installed():
    installed = sorted(dist.metadata["Name"] for dist in metadata.distributions())

    assert DISTRIBUTION in installed
    assert [name for name in installed if FORBIDDEN_DISTRIBUTION.search(name)] == []


def test_package_is_imported_from_the_installed_distribution():
    import openedx_ai_assistant

    installed_init = Path(
        metadata.distribution(DISTRIBUTION).locate_file(f"{PACKAGE}/__init__.py")
    ).resolve()
    site_packages = Path(sysconfig.get_paths()["purelib"]).resolve()

    assert Path(openedx_ai_assistant.__file__).resolve() == installed_init
    assert installed_init.is_relative_to(site_packages)


@pytest.mark.parametrize("module", LMS_FREE_MODULES)
def test_module_imports_without_the_lms(django_ready, module):
    importlib.import_module(module)


def test_every_other_module_needs_only_edx_platform(django_ready):
    import openedx_ai_assistant

    failures = {}
    for module_info in pkgutil.walk_packages(
        openedx_ai_assistant.__path__, f"{PACKAGE}."
    ):
        try:
            importlib.import_module(module_info.name)
        except ModuleNotFoundError as exc:
            failures[module_info.name] = exc.name

    assert failures, "openedx_ai_assistant.lms should need edx-platform"
    assert "openedx_ai_assistant.lms" in failures
    assert {
        name: missing
        for name, missing in failures.items()
        if missing.split(".")[0] not in EDX_PLATFORM_ROOTS
    } == {}


# --- Entry points ---------------------------------------------------------------


def _entry_point(group, name):
    matches = [ep for ep in metadata.entry_points(group=group) if ep.name == name]
    assert len(matches) == 1, f"expected one {group}:{name} entry point, got {matches}"
    return matches[0]


def test_course_tab_entry_point_targets_the_shipped_tab_class():
    entry_point = _entry_point("openedx.course_tab", "ai_assistant")

    assert entry_point.value == "openedx_ai_assistant.tabs:AiAssistantTab"
    assert entry_point.dist.metadata["Name"] == DISTRIBUTION
    # Loading the tab needs the LMS; check the installed module defines the class.
    tabs_source = Path(
        metadata.distribution(DISTRIBUTION).locate_file(f"{PACKAGE}/tabs.py")
    ).read_text()
    classes = {
        node.name
        for node in ast.parse(tabs_source).body
        if isinstance(node, ast.ClassDef)
    }
    assert "AiAssistantTab" in classes


def test_lms_djangoapp_entry_point_loads_the_app_config():
    entry_point = _entry_point("lms.djangoapp", PACKAGE)
    app_config_class = entry_point.load()

    assert entry_point.dist.metadata["Name"] == DISTRIBUTION
    assert issubclass(app_config_class, AppConfig)
    assert app_config_class.name == PACKAGE
    url_config = app_config_class.plugin_app["url_config"]["lms.djangoapp"]
    assert url_config["namespace"] == PACKAGE
    assert url_config["relative_path"] == "urls"


# --- Distribution contents ------------------------------------------------------


@pytest.mark.parametrize("asset", PACKAGE_ASSETS)
def test_installed_distribution_includes_asset(asset):
    recorded = {str(path) for path in metadata.files(DISTRIBUTION)}

    assert asset in recorded
    assert Path(metadata.distribution(DISTRIBUTION).locate_file(asset)).is_file()


def test_installed_template_is_the_assistant_page():
    template = Path(
        metadata.distribution(DISTRIBUTION).locate_file(PACKAGE_ASSETS[0])
    ).read_text()

    assert 'class="openedx-ai-assistant"' in template
    assert "data-history-url" in template


@pytest.mark.parametrize("asset", PACKAGE_ASSETS)
def test_artifact_contains_asset(artifact, asset):
    assert asset in artifact.files
    if not asset.endswith("__init__.py"):
        assert artifact.files[asset].strip(), f"{asset} is empty"


def test_sdist_contains_the_reproducible_suite(artifact):
    if artifact.is_wheel:
        # Wheels carry only the importable package and its metadata.
        assert [name for name in artifact.files if name.startswith("tests/")] == []
        return
    missing = [name for name in SDIST_ONLY_FILES if name not in artifact.files]
    assert missing == []


def test_artifact_contains_no_caches_or_local_state(artifact):
    unwanted = [
        name
        for name in artifact.files
        if "__pycache__" in name
        or name.endswith((".pyc", ".pyo"))
        or name.split("/")[0]
        in {".baseline", ".cache", ".git", "artifacts", "build", "dist", ".venv"}
    ]
    assert unwanted == []


# --- Forbidden-dependency scan --------------------------------------------------


def test_installed_metadata_declares_no_chatgpt_xblock_requirement():
    requirements = metadata.requires(DISTRIBUTION) or []

    assert requirements, "distribution metadata should declare its dependencies"
    assert [r for r in requirements if FORBIDDEN_DISTRIBUTION.search(r)] == []


def test_artifact_metadata_declares_no_chatgpt_xblock_requirement(artifact):
    requires = [
        line
        for line in artifact.metadata_text().splitlines()
        if line.startswith("Requires-Dist:")
    ]

    assert requires
    assert [line for line in requires if FORBIDDEN_DISTRIBUTION.search(line)] == []


def _imported_modules(tree):
    """Module names imported by ``import``/``from`` and literal dynamic imports."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            yield node.module
        elif (
            isinstance(node, ast.Call)
            and getattr(node.func, "attr", getattr(node.func, "id", None))
            in {"import_module", "__import__"}
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            yield node.args[0].value


def test_artifact_python_sources_never_import_chatgptxblock(artifact):
    sources = artifact.python_sources()
    offenders = sorted(
        f"{name}: {module}"
        for name, source in sources.items()
        for module in _imported_modules(ast.parse(source, filename=name))
        if module.split(".")[0] == FORBIDDEN_MODULE
    )

    assert any(name.startswith(f"{PACKAGE}/") for name in sources)
    assert offenders == []


def test_artifact_ships_no_copy_of_the_reference_ai_endpoint(artifact):
    sources = artifact.python_sources()
    copied_files = [name for name in sources if PurePosixPath(name).name == "ai_endpoint.py"]
    copied_functions = sorted(
        f"{name}: {node.name}"
        for name, source in sources.items()
        for node in ast.walk(ast.parse(source, filename=name))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in REFERENCE_AI_ENDPOINT_FUNCTIONS
    )

    assert copied_files == []
    assert copied_functions == []
