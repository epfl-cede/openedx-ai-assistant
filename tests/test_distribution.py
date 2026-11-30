"""Built-distribution independence and baseline dependency-resolution tests."""

import ast
from email.parser import Parser
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import venv
import zipfile


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = {
    "openedx_ai_assistant/migrations/0001_initial.py",
    "openedx_ai_assistant/templates/openedx_ai_assistant/assistant.html",
    "openedx_ai_assistant/static/openedx_ai_assistant/assistant.css",
    "openedx_ai_assistant/static/openedx_ai_assistant/assistant.js",
    "openedx_ai_assistant/static/openedx_ai_assistant/vendor/markdown.js",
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
            metadata_name = next(
                name for name in names if name.endswith("PKG-INFO")
            )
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


def _baseline_requirements(tmp_path):
    edx_root = Path(os.environ.get("EDX_PLATFORM_TEST_ROOT", "/edx-platform"))
    edx_sha = os.environ["EDX_PLATFORM_SHA"]
    pins = _run(
        ["git", "-C", str(edx_root), "show", f"{edx_sha}:requirements/edx/base.txt"],
        capture_output=True,
    ).stdout
    assert "django==5.2.11\n" in pins
    assert "openai==0.28.1\n" in pins
    assert pins.count("openai==0.28.1\n") == 1
    original = tmp_path / "baseline.txt"
    original.write_text(pins)
    upgraded = tmp_path / "baseline-openai-upgraded.txt"
    upgraded.write_text(pins.replace("openai==0.28.1\n", "openai>=1,<3\n"))
    return original, upgraded


def _verify_only_openai_conflicts(wheel, tmp_path):
    original, upgraded = _baseline_requirements(tmp_path)

    conflict = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--dry-run",
            "--ignore-installed",
            "--requirement",
            str(original),
            str(wheel),
        ],
        text=True,
        capture_output=True,
    )
    assert conflict.returncode != 0
    conflict_report = conflict.stdout + conflict.stderr
    assert "openai==0.28.1" in conflict_report, conflict_report
    assert "openai<3 and >=1" in conflict_report, conflict_report
    assert "Cannot install" in conflict_report, conflict_report

    report_path = tmp_path / "resolver-report.json"
    _run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--dry-run",
            "--ignore-installed",
            "--report",
            str(report_path),
            "--requirement",
            str(upgraded),
            str(wheel),
        ],
        stdout=subprocess.DEVNULL,
    )
    report = json.loads(report_path.read_text())
    versions = {
        item["metadata"]["name"].lower(): item["metadata"]["version"]
        for item in report["install"]
    }
    assert versions["django"] == "5.2.11"
    assert versions["openai"].split(".", 1)[0] in {"1", "2"}
    assert len(versions) > 100, "The complete LMS baseline must be resolved"


def test_baseline_requirements_come_from_the_fixed_revision(tmp_path):
    original, upgraded = _baseline_requirements(tmp_path)

    original_requirements = original.read_text().splitlines()
    upgraded_requirements = upgraded.read_text().splitlines()
    assert len(original_requirements) > 500
    assert len(original_requirements) == len(upgraded_requirements)
    assert [
        index for index, (before, after) in enumerate(
            zip(original_requirements, upgraded_requirements, strict=True)
        ) if before != after
    ] == [
        index for index, line in enumerate(original_requirements)
        if line == "openai==0.28.1"
    ]


def test_wheel_and_sdist_install_independently_and_resolve_only_openai_conflict(
    tmp_path,
):
    artifacts = tmp_path / "dist"
    _run(
        [sys.executable, "-m", "build", "--outdir", str(artifacts), str(ROOT)],
        stdout=subprocess.DEVNULL,
    )
    wheel = next(artifacts.glob("*.whl"))
    sdist = next(artifacts.glob("*.tar.gz"))

    for artifact in (wheel, sdist):
        _artifact_metadata(artifact)
        target = tmp_path / f"install-{artifact.suffix.removeprefix('.')}"
        venv.EnvBuilder(with_pip=True).create(target)
        python = target / "bin" / "python"
        _run([str(python), "-m", "pip", "install", str(artifact)])
        _run(
            [str(python), str(ROOT / "scripts" / "verify_installed.py")],
            cwd=tmp_path,
        )

    _verify_only_openai_conflicts(wheel, tmp_path)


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
