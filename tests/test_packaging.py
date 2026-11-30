"""Packaging and Open edX plugin-discovery tests."""

from importlib import metadata as importlib_metadata
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_plugin_entry_points_and_independent_metadata():
    with (ROOT / "pyproject.toml").open("rb") as metadata_file:
        metadata = tomllib.load(metadata_file)

    project = metadata["project"]
    assert project["name"] == "openedx-ai-assistant"
    assert project["requires-python"] == ">=3.11,<3.12"
    assert project["license"] == "MIT"
    assert project["license-files"] == ["LICENSE"]
    assert (ROOT / "LICENSE").is_file()
    assert (ROOT / ".gitignore").is_file()
    assert project["dependencies"] == [
        "Django==5.2.11",
        "openai>=1,<3",
    ]
    assert project["entry-points"]["openedx.course_tab"] == {
        "ai_assistant": "openedx_ai_assistant.tabs:AIAssistantTab"
    }
    assert project["entry-points"]["lms.djangoapp"] == {
        "openedx_ai_assistant": "openedx_ai_assistant.apps:AIAssistantConfig"
    }

    forbidden = ("chatgpt-xblock", "chatgptxblock")
    assert all(
        forbidden_name not in dependency.lower()
        for dependency in project["dependencies"]
        for forbidden_name in forbidden
    )

    setuptools = metadata["tool"]["setuptools"]
    assert setuptools["packages"]["find"]["include"] == ["openedx_ai_assistant*"]
    package_data = setuptools["package-data"]["openedx_ai_assistant"]
    assert "migrations/*.py" in package_data
    assert "templates/**/*" in package_data
    assert "static/**/*" in package_data
    assert (ROOT / "openedx_ai_assistant" / "migrations" / "__init__.py").is_file()

    tab_entry = importlib_metadata.entry_points(
        group="openedx.course_tab", name="ai_assistant"
    )
    (tab_entry,) = tuple(tab_entry)
    tab_class = tab_entry.load()
    assert (tab_class.title, tab_class.type, tab_class.priority) == (
        "AI Assistant",
        "ai_assistant",
        45,
    )

    app_entry = importlib_metadata.entry_points(
        group="lms.djangoapp", name="openedx_ai_assistant"
    )
    (app_entry,) = tuple(app_entry)
    app_class = app_entry.load()
    assert app_class.name == "openedx_ai_assistant"
    route = app_class.plugin_app["url_config"]["lms.djangoapp"]
    assert route["namespace"] == "ai_assistant"
    assert route["relative_path"] == "urls"
    assert "{COURSE_ID_PATTERN}" not in route["regex"]
    history_url = "courses/course-v1:Example+One+2026/ai-assistant/history/"
    match = __import__("re").compile(route["regex"]).match(history_url)
    assert match is not None
    assert match.group("course_id") == "course-v1:Example+One+2026"
