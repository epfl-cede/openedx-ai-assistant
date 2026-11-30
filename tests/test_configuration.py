"""Slice 3: pure course-configuration validator.

The observable behavior under test is IMPLEMENTATION_PLAN.md section 3 /
SPEC section 3, expressed as a table-driven contract:

- ``validate_ai_assistant(raw) -> Configuration`` with no LMS I/O;
- every key's type, rule, and default is enforced exactly;
- missing/blank required keys -> ``IncompleteConfiguration``;
- wrong type / out-of-range / invalid value -> ``MalformedConfiguration``;
- unknown keys are ignored;
- values are never clamped and types are never coerced;
- the placeholder API key counts as empty and is never sent.
"""

from __future__ import annotations

import pytest

from openedx_ai_assistant.configuration import (
    Configuration,
    IncompleteConfiguration,
    MalformedConfiguration,
    validate_ai_assistant,
)

DEFAULT_CONTEXT_TEXT = (
    "You are a helpful teaching assistant. Provide concise, factual answers."
)
PLACEHOLDER_API_KEY = "your-openai-api-key-here"


def _full_section(**overrides) -> dict:
    section = {
        "base_url": "https://gateway.example.com/v1",
        "model_name": "provider-model-id",
        "api_key": "sk-course-key",
        "max_tokens": 500,
        "context_text": DEFAULT_CONTEXT_TEXT,
        "include_course_overview": True,
    }
    section.update(overrides)
    return section


def _without(section: dict, key: str) -> dict:
    section.pop(key, None)
    return section


def test_full_section_returns_value_object():
    config = validate_ai_assistant(_full_section())

    assert isinstance(config, Configuration)
    assert config.base_url == "https://gateway.example.com/v1"
    assert config.model_name == "provider-model-id"
    assert config.api_key == "sk-course-key"
    assert config.max_tokens == 500
    assert config.context_text == DEFAULT_CONTEXT_TEXT
    assert config.include_course_overview is True


def test_optional_keys_default():
    config = validate_ai_assistant(
        {
            "base_url": "https://gateway.example.com/v1",
            "model_name": "provider-model-id",
        }
    )

    assert config.api_key == ""
    assert config.max_tokens == 500
    assert config.context_text == DEFAULT_CONTEXT_TEXT
    assert config.include_course_overview is True


def test_unknown_keys_are_ignored():
    config = validate_ai_assistant(
        _full_section(
            extra_setting="ignored",
            another=123,
            nested={"also": "ignored"},
        )
    )

    assert config.base_url == "https://gateway.example.com/v1"
    assert config.model_name == "provider-model-id"
    assert not hasattr(config, "extra_setting")


def test_required_strings_are_stripped():
    config = validate_ai_assistant(
        _full_section(
            base_url="  https://gateway.example.com/v1  ",
            model_name="  provider-model-id  ",
        )
    )

    assert config.base_url == "https://gateway.example.com/v1"
    assert config.model_name == "provider-model-id"


def test_placeholder_api_key_is_empty():
    config = validate_ai_assistant(_full_section(api_key=PLACEHOLDER_API_KEY))
    assert config.api_key == ""


def test_api_key_is_not_stripped_unless_placeholder():
    config = validate_ai_assistant(_full_section(api_key="  sk-with-space  "))
    assert config.api_key == "  sk-with-space  "


def test_value_object_is_frozen():
    config = validate_ai_assistant(_full_section())
    with pytest.raises(Exception):
        config.max_tokens = 123  # type: ignore[misc]


@pytest.mark.parametrize(
    ("raw", "description"),
    [
        (None, "section missing"),
        ([], "section is a list, not an object"),
        ("not-an-object", "section is a string, not an object"),
        (42, "section is an integer, not an object"),
        (_without(_full_section(), "base_url"), "base_url missing"),
        (_without(_full_section(), "model_name"), "model_name missing"),
        (_full_section(base_url="   "), "base_url blank after strip"),
        (_full_section(base_url=""), "base_url empty"),
        (_full_section(model_name="   "), "model_name blank after strip"),
        (_full_section(model_name=""), "model_name empty"),
    ],
)
def test_incomplete_configuration(raw, description):
    with pytest.raises(IncompleteConfiguration):
        validate_ai_assistant(raw)


@pytest.mark.parametrize(
    ("raw", "description"),
    [
        (_full_section(base_url=123), "base_url wrong type"),
        (_full_section(model_name=123), "model_name wrong type"),
        (_full_section(api_key=123), "api_key wrong type"),
        (_full_section(max_tokens="500"), "max_tokens string not coerced"),
        (_full_section(max_tokens=500.0), "max_tokens float not coerced"),
        (_full_section(max_tokens=True), "max_tokens boolean rejected"),
        (_full_section(max_tokens=False), "max_tokens boolean rejected"),
        (_full_section(max_tokens=0), "max_tokens below range"),
        (_full_section(max_tokens=-1), "max_tokens negative"),
        (_full_section(max_tokens=4001), "max_tokens above range"),
        (_full_section(context_text=123), "context_text wrong type"),
        (_full_section(context_text="x" * 4001), "context_text over 4000"),
        (_full_section(include_course_overview=1), "1 is not true"),
        (_full_section(include_course_overview="true"), "string not boolean"),
        (_full_section(base_url="ftp://gateway.example.com/v1"), "non-http scheme"),
        (_full_section(base_url="https://"), "https with no host"),
        (_full_section(base_url="not a url"), "not a url"),
    ],
)
def test_malformed_configuration(raw, description):
    with pytest.raises(MalformedConfiguration):
        validate_ai_assistant(raw)


def test_out_of_range_is_not_clamped():
    with pytest.raises(MalformedConfiguration):
        validate_ai_assistant(_full_section(max_tokens=4001))
    with pytest.raises(MalformedConfiguration):
        validate_ai_assistant(_full_section(max_tokens=0))


def test_types_are_never_coerced():
    # "500" is not 500, 1 is not true, and booleans are not integers.
    with pytest.raises(MalformedConfiguration):
        validate_ai_assistant(_full_section(max_tokens="500"))
    with pytest.raises(MalformedConfiguration):
        validate_ai_assistant(_full_section(include_course_overview=1))
    with pytest.raises(MalformedConfiguration):
        validate_ai_assistant(_full_section(max_tokens=True))


def test_context_text_measured_after_strip():
    # 4000 characters of padding around one meaningful char is within the
    # limit after stripping; 4001 non-whitespace characters is not.
    assert (
        validate_ai_assistant(_full_section(context_text="x".ljust(4000))).context_text
        == "x"
    )
    with pytest.raises(MalformedConfiguration):
        validate_ai_assistant(_full_section(context_text="x" * 4001))
