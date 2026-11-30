"""Course configuration: ``other_course_settings["ai_assistant"]`` (SPEC section 3).

``openedx_ai_assistant.configuration.parse_assistant_settings`` is pure: it takes
the course block's ``other_course_settings`` value and returns a validated
``AssistantConfig`` or raises ``ConfigurationError`` with ``kind`` "incomplete"
(tab disabled, endpoints "not configured") or "malformed" (tab disabled,
endpoints "misconfigured"). It needs neither Django nor the LMS.
"""

import dataclasses
import subprocess
import sys

import pytest

from openedx_ai_assistant.configuration import (
    AssistantConfig,
    ConfigurationError,
    parse_assistant_settings,
)

DEFAULT_CONTEXT_TEXT = (
    "You are a helpful teaching assistant. Provide concise, factual answers."
)


def settings_with(**section):
    """``other_course_settings`` holding a complete section, updated with ``section``."""
    complete = {
        "base_url": "https://gateway.example.com/v1",
        "model_name": "provider-model-id",
    }
    complete.update(section)
    return {"ai_assistant": complete}


def settings_without(key):
    other_course_settings = settings_with()
    del other_course_settings["ai_assistant"][key]
    return other_course_settings


def assert_rejected(other_course_settings, kind, field):
    with pytest.raises(ConfigurationError) as excinfo:
        parse_assistant_settings(other_course_settings)
    assert excinfo.value.kind == kind
    assert excinfo.value.field == field
    return excinfo.value


def test_full_spec_example_parses():
    other_course_settings = {
        "ai_assistant": {
            "base_url": "https://gateway.example.com/v1",
            "api_key": "sk-course-key",
            "model_name": "provider-model-id",
            "max_tokens": 500,
            "context_text": "You are a helpful teaching assistant. Provide concise, factual answers.",
            "include_course_overview": True,
        }
    }

    assert parse_assistant_settings(other_course_settings) == AssistantConfig(
        base_url="https://gateway.example.com/v1",
        model_name="provider-model-id",
        api_key="sk-course-key",
        max_tokens=500,
        context_text="You are a helpful teaching assistant. Provide concise, factual answers.",
        include_course_overview=True,
    )


def test_only_required_keys_gives_documented_defaults():
    config = parse_assistant_settings(
        {
            "ai_assistant": {
                "base_url": "http://gateway.internal:8000/v1",
                "model_name": "local-model",
            }
        }
    )

    assert config == AssistantConfig(
        base_url="http://gateway.internal:8000/v1",
        model_name="local-model",
        api_key="",
        max_tokens=500,
        context_text=DEFAULT_CONTEXT_TEXT,
        include_course_overview=True,
    )


def test_custom_values_are_used_and_strings_stripped():
    config = parse_assistant_settings(
        {
            "ai_assistant": {
                "base_url": "  https://gateway.example.com/v1 \n",
                "model_name": "\tprovider-model-id ",
                "api_key": " sk-course-key ",
                "max_tokens": 1200,
                "context_text": "  You tutor organic chemistry.  ",
                "include_course_overview": False,
            }
        }
    )

    assert config == AssistantConfig(
        base_url="https://gateway.example.com/v1",
        model_name="provider-model-id",
        api_key="sk-course-key",
        max_tokens=1200,
        context_text="You tutor organic chemistry.",
        include_course_overview=False,
    )


def test_settings_also_present_for_other_features_are_ignored():
    other_course_settings = settings_with(temperature=0.9, unit_api_key="sk-other")
    other_course_settings["another_feature"] = {"base_url": "https://elsewhere.example"}

    config = parse_assistant_settings(other_course_settings)

    assert config.base_url == "https://gateway.example.com/v1"
    assert config.model_name == "provider-model-id"
    assert config.api_key == ""


@pytest.mark.parametrize(
    "api_key",
    ["", "   ", "your-openai-api-key-here", "  your-openai-api-key-here  ", None],
    ids=["empty", "whitespace", "placeholder", "padded-placeholder", "null"],
)
def test_empty_or_placeholder_api_key_means_no_key(api_key):
    assert parse_assistant_settings(settings_with(api_key=api_key)).api_key == ""


@pytest.mark.parametrize("max_tokens", [1, 4000])
def test_max_tokens_range_bounds_are_accepted(max_tokens):
    assert parse_assistant_settings(settings_with(max_tokens=max_tokens)).max_tokens == max_tokens


def test_context_text_of_4000_characters_after_strip_is_accepted():
    context_text = "x" * 4000

    config = parse_assistant_settings(settings_with(context_text=f"  {context_text}\n"))

    assert config.context_text == context_text


@pytest.mark.parametrize("context_text", ["", "   \n\t"], ids=["empty", "whitespace"])
def test_blank_context_text_uses_the_default(context_text):
    config = parse_assistant_settings(settings_with(context_text=context_text))

    assert config.context_text == DEFAULT_CONTEXT_TEXT


def test_null_optional_values_use_the_defaults():
    config = parse_assistant_settings(
        settings_with(
            api_key=None, max_tokens=None, context_text=None, include_course_overview=None
        )
    )

    assert (config.api_key, config.max_tokens, config.context_text, config.include_course_overview) == (
        "",
        500,
        DEFAULT_CONTEXT_TEXT,
        True,
    )


@pytest.mark.parametrize(
    "other_course_settings",
    [None, {}, [], "ai_assistant", {"other_feature": {"base_url": "https://x.example"}}],
    ids=["null", "empty", "list", "string", "section-missing"],
)
def test_missing_section_is_incomplete(other_course_settings):
    assert_rejected(other_course_settings, "incomplete", "ai_assistant")


@pytest.mark.parametrize(
    "section",
    [None, "https://gateway.example.com/v1", ["base_url"], 1],
    ids=["null", "string", "list", "number"],
)
def test_section_that_is_not_an_object_is_incomplete(section):
    assert_rejected({"ai_assistant": section}, "incomplete", "ai_assistant")


def test_empty_section_is_incomplete():
    assert_rejected({"ai_assistant": {}}, "incomplete", "base_url")


@pytest.mark.parametrize("field", ["base_url", "model_name"])
def test_missing_required_key_is_incomplete(field):
    assert_rejected(settings_without(field), "incomplete", field)


@pytest.mark.parametrize("field", ["base_url", "model_name"])
@pytest.mark.parametrize("value", [None, "", "   \t\n"], ids=["null", "empty", "whitespace"])
def test_blank_required_key_is_incomplete(field, value):
    assert_rejected(settings_with(**{field: value}), "incomplete", field)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("base_url", 42),
        ("base_url", ["https://gateway.example.com/v1"]),
        ("base_url", True),
        ("model_name", 7),
        ("model_name", {"name": "provider-model-id"}),
        ("api_key", 12345),
        ("api_key", False),
        ("max_tokens", "500"),
        ("max_tokens", 500.0),
        ("max_tokens", True),
        ("max_tokens", False),
        ("context_text", 3),
        ("context_text", ["You are a tutor."]),
        ("include_course_overview", "true"),
        ("include_course_overview", 1),
        ("include_course_overview", 0),
    ],
)
def test_wrong_type_is_malformed(field, value):
    assert_rejected(settings_with(**{field: value}), "malformed", field)


@pytest.mark.parametrize("max_tokens", [0, -1, 4001, 100000])
def test_out_of_range_max_tokens_is_malformed_not_clamped(max_tokens):
    assert_rejected(settings_with(max_tokens=max_tokens), "malformed", "max_tokens")


def test_context_text_over_4000_characters_after_strip_is_malformed_not_truncated():
    assert_rejected(settings_with(context_text=" " + "x" * 4001 + " "), "malformed", "context_text")


@pytest.mark.parametrize(
    "base_url",
    [
        "ftp://gateway.example.com/v1",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "gateway.example.com/v1",
        "https://",
        "https:///v1",
        "http://[::1",
    ],
    ids=["ftp", "file", "javascript", "no-scheme", "no-host", "empty-host", "invalid-ipv6"],
)
def test_base_url_without_http_scheme_and_host_is_malformed(base_url):
    assert_rejected(settings_with(base_url=base_url), "malformed", "base_url")


@pytest.mark.parametrize(
    "base_url",
    ["HTTPS://Gateway.Example.com/v1", "http://10.0.0.5:8080", "https://[2001:db8::1]/v1"],
)
def test_http_and_https_urls_with_a_host_are_accepted(base_url):
    assert parse_assistant_settings(settings_with(base_url=base_url)).base_url == base_url


def test_configuration_error_never_carries_the_offending_value():
    error = assert_rejected(
        settings_with(base_url="ftp://secret-gateway.example.com", api_key="sk-secret-key"),
        "malformed",
        "base_url",
    )

    assert "secret" not in str(error)
    assert "secret" not in repr(error)


def test_config_repr_hides_the_api_key():
    config = parse_assistant_settings(settings_with(api_key="sk-secret-key"))

    assert config.api_key == "sk-secret-key"
    assert "sk-secret-key" not in repr(config)
    assert "sk-secret-key" not in str(config)


def test_config_is_immutable():
    config = parse_assistant_settings(settings_with())

    with pytest.raises(dataclasses.FrozenInstanceError):
        config.base_url = "https://attacker.example"


def test_configuration_module_imports_without_django_or_the_lms():
    probe = (
        "import sys\n"
        "import openedx_ai_assistant.configuration\n"
        "loaded = sorted(name for name in sys.modules\n"
        "    if name.split('.')[0] in {'django', 'lms', 'xmodule', 'openedx', 'chatgptxblock'}\n"
        "    or name == 'openedx_ai_assistant.lms')\n"
        "print(loaded)\n"
    )

    result = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True
    )

    assert result.stdout.strip() == "[]"
