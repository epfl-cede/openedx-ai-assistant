"""Test seam for edx-platform: ``openedx_ai_assistant.lms`` is ``tests/fake_lms.py``.

Registered at import time, before any package module imports ``lms``, so the
real adapters (which import edx-platform) are never loaded in tests.
"""

import sys

import pytest

import openedx_ai_assistant
from tests import fake_lms

sys.modules["openedx_ai_assistant.lms"] = fake_lms
openedx_ai_assistant.lms = fake_lms


@pytest.fixture(autouse=True)
def _reset_fake_lms():
    fake_lms.reset()
    yield
    fake_lms.reset()
