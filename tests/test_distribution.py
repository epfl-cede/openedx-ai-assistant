"""Built-distribution independence tests."""

import ast
import subprocess
import tarfile
import venv
import zipfile
from email.parser import Parser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = {
    "openedx_ai_assistant/migrations/0001_initial.py",
    "openedx_ai_assistant/templates/openedx_ai_assistant/assistant.html",
    "openedx_ai_assistant/static/openedx_ai_assistant/assistant.css",
    "openedx_ai_assistant/static/openedx_ai_assistant/assistant.js",
    "openedx_ai_assistant/static/openedx_ai_assistant/vendor/markdown.js",
    "openedx_ai_assistant/static/openedx_ai_assistant/vendor/katex/katex.min.js",
    "openedx_ai_assistant/static/openedx_ai_assistant/vendor/katex/katex.min.css",
    "openedx_ai_assistant/static/openedx_ai_assistant/vendor/katex/fonts/KaTeX_Main-Regular.woff2",
    "openedx_ai_assistant/static/openedx_ai_assistant/vendor/katex/LICENSE",
}
FORBIDDEN_MODULES = {"chatgptxblock", "chatgpt-xblock"}


def _run(command, **kwargs):
    return subprocess.run(command, check=True, text=True, **kwargs)


def _artifact_metadata(artifact):
    if artifact.suffix == ".whl":
        with zipfile.ZipFile(artifact) as archive:
            names = set(archive.namelist())
            metadata_name = next(
                name for name in names if name.endswith(".dist-info/METADATA")
            )
            raw_metadata = archive.read(metadata_name).decode()
    else:
        with tarfile.open(artifact) as archive:
            names = {
                "/".join(Path(name).parts[1:])
                for name in archive.getnames()
                if name != "."
            }
            metadata_name = next(name for name in names if name.endswith("PKG-INFO"))
            archive_metadata_name = next(
                member.name
                for member in archive.getmembers()
                if "/".join(Path(member.name).parts[1:]) == metadata_name
            )
            raw_metadata = archive.extractfile(archive_metadata_name).read().decode()
    assert REQUIRED_FILES <= names, REQUIRED_FILES - names
    assert not any(name.endswith("/ai_endpoint.py") for name in names)
    requirements = Parser().parsestr(raw_metadata).get_all("Requires-Dist", [])
    assert not any(
        forbidden in requirement.lower()
        for requirement in requirements
        for forbidden in FORBIDDEN_MODULES
    )
    normalized_requirements = {
        requirement.replace(" ", "") for requirement in requirements
    }
    assert "Django==5.2.11" in normalized_requirements
    assert normalized_requirements & {"openai>=1,<3", "openai<3,>=1"}


def test_wheel_and_sdist_install_independently(tmp_path):
    artifacts = tmp_path / "dist"
    _run(
        ["uv", "build", "--quiet", "--out-dir", str(artifacts), str(ROOT)],
        stdout=subprocess.DEVNULL,
    )
    wheel = next(artifacts.glob("*.whl"))
    sdist = next(artifacts.glob("*.tar.gz"))

    for artifact in (wheel, sdist):
        _artifact_metadata(artifact)
        target = tmp_path / f"install-{artifact.suffix.removeprefix('.')}"
        venv.EnvBuilder(with_pip=False).create(target)
        python = target / "bin" / "python"
        _run(
            ["uv", "pip", "install", "--quiet", "--python", str(python), str(artifact)]
        )
        _run(
            [str(python), str(ROOT / "scripts" / "verify_installed.py")],
            cwd=tmp_path,
        )
        installed_package = subprocess.run(
            [
                str(python),
                "-c",
                "import openedx_ai_assistant as package; print(package.__file__)",
            ],
            check=True,
            text=True,
            capture_output=True,
            cwd=tmp_path,
        ).stdout.strip()
        assert Path(installed_package).is_relative_to(target.resolve())


def test_shipped_and_test_python_sources_have_no_forbidden_imports():
    checked = 0
    for source_root in (ROOT / "openedx_ai_assistant", ROOT / "tests"):
        for source in source_root.rglob("*.py"):
            tree = ast.parse(source.read_text(), filename=str(source))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported = {alias.name.split(".", 1)[0] for alias in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported = {node.module.split(".", 1)[0]}
                else:
                    continue
                assert imported.isdisjoint(FORBIDDEN_MODULES), source
            checked += 1
    assert checked > 0


def test_operations_documentation_covers_install_settings_security_and_testing():
    readme = (ROOT / "README.md").read_text()
    for required in (
        "make test",
        "openai==0.28.1",
        "openai>=1,<3",
        "Django 5.2.11",
        "chatgpt-xblock",
        "No MFE rebuild",
        "python manage.py lms migrate openedx_ai_assistant",
        "python manage.py lms collectstatic",
        '"ai_assistant"',
        '"max_tokens": 500',
        '"include_course_overview": true',
        "your-openai-api-key-here",
        "Rollback",
        "Security",
        "Manual real-LMS verification",
        "not run",
        "30 seconds",
        "50 messages",
        "20 messages",
        "16000",
        "4000",
    ):
        assert required in readme
