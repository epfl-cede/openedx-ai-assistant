"""Smoke-check an installed artifact without importing the source checkout."""

from importlib import import_module, metadata, resources
from types import SimpleNamespace


def main():
    for module_name in (
        "openedx_ai_assistant.apps",
        "openedx_ai_assistant.configuration",
        "openedx_ai_assistant.providers",
        "openedx_ai_assistant.tabs",
    ):
        import_module(module_name)

    distribution = metadata.distribution("openedx-ai-assistant")
    requirements = [
        requirement.split(";", 1)[0]
        for requirement in distribution.requires or []
        if ";" not in requirement
    ]
    assert sorted(requirements) == ["Django==5.2.11", "openai<3,>=1"], requirements
    forbidden_name = "chatgpt" + "xblock"
    try:
        import_module(forbidden_name)
    except ModuleNotFoundError as error:
        assert error.name == forbidden_name
    else:
        raise AssertionError("independent installation unexpectedly contains XBlock")

    tab_entries = tuple(
        metadata.entry_points(group="openedx.course_tab", name="ai_assistant")
    )
    (tab_entry,) = tab_entries
    tab = tab_entry.load()
    assert (tab.title, tab.type, tab.priority) == ("AI Assistant", "ai_assistant", 45)
    app_entries = tuple(
        metadata.entry_points(group="lms.djangoapp", name="openedx_ai_assistant")
    )
    (app_entry,) = app_entries
    app = app_entry.load()
    assert app.name == "openedx_ai_assistant"

    package_root = resources.files("openedx_ai_assistant")
    for relative_path in (
        "migrations/0001_initial.py",
        "templates/openedx_ai_assistant/assistant.html",
        "static/openedx_ai_assistant/assistant.css",
        "static/openedx_ai_assistant/assistant.js",
        "static/openedx_ai_assistant/vendor/markdown.js",
        "static/openedx_ai_assistant/vendor/katex/katex.min.js",
        "static/openedx_ai_assistant/vendor/katex/katex.min.css",
        "static/openedx_ai_assistant/vendor/katex/fonts/KaTeX_Main-Regular.woff2",
        "static/openedx_ai_assistant/vendor/katex/LICENSE",
    ):
        assert package_root.joinpath(relative_path).is_file(), relative_path

    configuration = import_module("openedx_ai_assistant.configuration")
    course = SimpleNamespace(
        other_course_settings={
            "ai_assistant": {
                "base_url": "https://gateway.example.com/v1",
                "model_name": "provider-model-id",
                "api_key": configuration.PLACEHOLDER_API_KEY,
            }
        }
    )
    original_get_course_block = configuration.lms.get_course_block
    configuration.lms.get_course_block = lambda course_key: course
    try:
        result = configuration.resolve_course_config("course-v1:Example+Course+Run")
    finally:
        configuration.lms.get_course_block = original_get_course_block
    assert result.status is configuration.ConfigStatus.CONFIGURED
    assert result.config.api_key == ""
    assert result.config.max_tokens == 500

    print(
        "Independent installed distribution verified: "
        f"Django {metadata.version('Django')}, openai {metadata.version('openai')}; "
        "XBlock absent; entry points, configuration, migrations, and assets present."
    )


if __name__ == "__main__":
    main()
