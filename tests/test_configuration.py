"""Course Advanced Settings resolution tests."""

import logging
from types import SimpleNamespace

import pytest

from openedx_ai_assistant import configuration

COURSE_KEY = "course-v1:Example+Course+2026"
VALID_SECTION = {
    "base_url": "https://gateway.example.com/v1",
    "model_name": "provider-model-id",
}


def resolve(monkeypatch, section, root_settings=None):
    if root_settings is None:
        root_settings = {"ai_assistant": section}
    block = SimpleNamespace(other_course_settings=root_settings)
    monkeypatch.setattr(configuration.lms, "get_course_block", lambda key: block)
    return configuration.resolve_course_config(COURSE_KEY)


def test_course_section_is_validated_without_unit_settings(monkeypatch):
    section = {
        "base_url": "  https://gateway.example.com/v1  ",
        "api_key": "  sk-course-secret  ",
        "model_name": "  provider-model-id  ",
        "max_tokens": 750,
        "context_text": "  Answer course questions.  ",
        "include_course_overview": False,
        "staff_only": False,
    }
    monkeypatch.setattr(
        configuration.lms,
        "get_course_block",
        lambda course_key: SimpleNamespace(
            other_course_settings={"ai_assistant": section}
        ),
    )

    result = configuration.resolve_course_config(COURSE_KEY)

    assert result.status is configuration.ConfigStatus.CONFIGURED
    assert result.config.base_url == "https://gateway.example.com/v1"
    assert result.config.api_key == "sk-course-secret"
    assert result.config.model_name == "provider-model-id"
    assert result.config.max_tokens == 750
    assert result.config.context_text == "Answer course questions."
    assert result.config.include_course_overview is False
    assert result.config.staff_only is False


def test_defaults_and_unknown_keys(monkeypatch):
    result = resolve(
        monkeypatch,
        VALID_SECTION
        | {
            "unknown_key": "ignored",
            "context_text": "   ",
        },
    )

    assert result == configuration.ConfigResult(
        status=configuration.ConfigStatus.CONFIGURED,
        config=configuration.CourseConfig(
            base_url="https://gateway.example.com/v1",
            model_name="provider-model-id",
            api_key="",
            max_tokens=500,
            context_text="",
            include_course_overview=True,
            staff_only=True,
        ),
    )


@pytest.mark.parametrize("api_key", ["", "your-openai-api-key-here"])
def test_empty_and_placeholder_api_keys_are_normalized(monkeypatch, api_key):
    result = resolve(monkeypatch, VALID_SECTION | {"api_key": api_key})

    assert result.status is configuration.ConfigStatus.CONFIGURED
    assert result.config.api_key == ""


@pytest.mark.parametrize(
    "root_settings",
    [{}, {"ai_assistant": None}, {"ai_assistant": []}, {"ai_assistant": "settings"}],
)
def test_missing_or_non_object_section_is_incomplete(monkeypatch, root_settings):
    result = resolve(monkeypatch, None, root_settings=root_settings)

    assert result == configuration.ConfigResult(
        status=configuration.ConfigStatus.INCOMPLETE
    )


@pytest.mark.parametrize("required_field", ["base_url", "model_name"])
def test_missing_required_values_are_incomplete(monkeypatch, required_field):
    section = dict(VALID_SECTION)
    del section[required_field]

    result = resolve(monkeypatch, section)

    assert result.status is configuration.ConfigStatus.INCOMPLETE
    assert result.field == required_field
    assert result.config is None


@pytest.mark.parametrize("required_field", ["base_url", "model_name"])
@pytest.mark.parametrize("blank_value", ["", "   "])
def test_blank_required_values_are_incomplete(monkeypatch, required_field, blank_value):
    result = resolve(monkeypatch, VALID_SECTION | {required_field: blank_value})

    assert result.status is configuration.ConfigStatus.INCOMPLETE
    assert result.field == required_field
    assert result.config is None


@pytest.mark.parametrize(
    "base_url",
    [
        "gateway.example.com/v1",
        "ftp://gateway.example.com/v1",
        "https:///no-host",
        "http://",
        "not a URL",
    ],
)
def test_invalid_provider_urls_are_malformed(monkeypatch, base_url):
    result = resolve(monkeypatch, VALID_SECTION | {"base_url": base_url})

    assert result.status is configuration.ConfigStatus.MALFORMED
    assert result.field == "base_url"
    assert result.config is None


@pytest.mark.parametrize("required_field", ["base_url", "model_name"])
@pytest.mark.parametrize("bad_value", [None, 42, []])
def test_non_string_required_values_are_malformed(
    monkeypatch, required_field, bad_value
):
    result = resolve(monkeypatch, VALID_SECTION | {required_field: bad_value})

    assert result.status is configuration.ConfigStatus.MALFORMED
    assert result.field == required_field
    assert result.config is None


@pytest.mark.parametrize(
    "optional_field,bad_value",
    [
        ("api_key", None),
        ("api_key", 123),
        ("max_tokens", True),
        ("max_tokens", False),
        ("max_tokens", 0),
        ("max_tokens", -1),
        ("max_tokens", 4001),
        ("max_tokens", 1.5),
        ("max_tokens", "500"),
        ("context_text", None),
        ("context_text", 100),
        ("context_text", "x" * 4001),
        ("include_course_overview", 1),
        ("include_course_overview", 0),
        ("include_course_overview", "true"),
        ("include_course_overview", None),
        ("staff_only", 1),
        ("staff_only", 0),
        ("staff_only", "true"),
        ("staff_only", None),
    ],
)
def test_wrong_type_or_out_of_range_optional_values_are_malformed(
    monkeypatch, optional_field, bad_value
):
    result = resolve(monkeypatch, VALID_SECTION | {optional_field: bad_value})

    assert result.status is configuration.ConfigStatus.MALFORMED
    assert result.field == optional_field
    assert result.config is None


@pytest.mark.parametrize("max_tokens", [1, 4000])
def test_token_boundaries_are_accepted(monkeypatch, max_tokens):
    result = resolve(monkeypatch, VALID_SECTION | {"max_tokens": max_tokens})

    assert result.status is configuration.ConfigStatus.CONFIGURED
    assert result.config.max_tokens == max_tokens


def test_context_limit_is_measured_after_strip(monkeypatch):
    result = resolve(
        monkeypatch,
        VALID_SECTION | {"context_text": "  " + "x" * 4000 + "  "},
    )

    assert result.status is configuration.ConfigStatus.CONFIGURED
    assert len(result.config.context_text) == 4000


def test_malformed_log_contains_only_course_key_and_field(monkeypatch, caplog):
    secret_values = [
        "sk-do-not-log",
        "private-model-name",
        "https://secret-gateway.example/v1",
        "private context",
    ]
    section = {
        "base_url": secret_values[2],
        "model_name": secret_values[1],
        "api_key": secret_values[0],
        "context_text": secret_values[3],
        "max_tokens": 4001,
        "unknown_secret": "also-do-not-log",
    }

    with caplog.at_level(logging.WARNING, logger=configuration.__name__):
        result = resolve(monkeypatch, section)

    assert result.status is configuration.ConfigStatus.MALFORMED
    assert result.field == "max_tokens"
    assert COURSE_KEY in caplog.text
    assert "max_tokens" in caplog.text
    for secret in secret_values + ["4001", "also-do-not-log"]:
        assert secret not in caplog.text
