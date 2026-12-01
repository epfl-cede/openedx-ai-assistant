"""OEP-30 PII annotations on the plugin's Django models.

edx-platform's ``make pii_check`` (``.pii_annotations.yml``) requires every
model docstring to carry either ``.. no_pii:`` or the ``.. pii:`` /
``.. pii_types:`` / ``.. pii_retirement:`` group with the choices below.
"""

import re

import pytest

from openedx_ai_assistant.models import Conversation, Message

# edx-platform .pii_annotations.yml choices at the baseline.
PII_TYPES = {
    "id", "name", "username", "password", "location", "phone_number", "email_address",
    "birth_date", "ip", "external_service", "biography", "gender", "sex", "image", "video", "other",
}
PII_RETIREMENT = {"retained", "local_api", "consumer_api", "third_party"}


def annotations(model):
    """``{annotation: value}`` for each ``.. name: value`` line of the model's own docstring."""
    doc = model.__dict__.get("__doc__") or ""
    return dict(re.findall(r"^\s*\.\. (\w+):[ \t]*(.*)$", doc, re.MULTILINE))


def test_conversation_is_annotated_as_holding_no_pii():
    assert annotations(Conversation) == {"no_pii": ""}


def test_message_text_is_annotated_as_retained_free_text_pii():
    found = annotations(Message)

    assert set(found) == {"pii", "pii_types", "pii_retirement"}
    assert found["pii"]
    assert found["pii_types"] == "other"
    # Account retirement does not delete messages (README "Known limitations").
    assert found["pii_retirement"] == "retained"


@pytest.mark.parametrize("model", [Conversation, Message])
def test_pii_annotation_values_are_oep30_choices(model):
    found = annotations(model)

    for pii_type in filter(None, re.split(r"[,\s]+", found.get("pii_types", ""))):
        assert pii_type in PII_TYPES
    if "pii_retirement" in found:
        assert found["pii_retirement"] in PII_RETIREMENT
