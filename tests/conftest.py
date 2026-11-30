"""Test seams: ``openedx_ai_assistant.lms`` is ``tests/fake_lms.py``; the AI gateway is ``tests/fake_gateway.py``.

Registered at import time, before any package module imports ``lms``, so the
real adapters (which import edx-platform) are never loaded in tests.
"""

import sys

import pytest

import openedx_ai_assistant
from tests import fake_lms
from tests.fake_gateway import FakeGateway

sys.modules["openedx_ai_assistant.lms"] = fake_lms
openedx_ai_assistant.lms = fake_lms


@pytest.fixture(autouse=True)
def _reset_fake_lms():
    fake_lms.reset()
    yield
    fake_lms.reset()


@pytest.fixture(autouse=True)
def _clear_django_cache():
    """Cached course overviews (keyed by course) must not leak between tests."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def gateway(monkeypatch):
    """The AI gateway seen by ``providers``: the real SDK over a recorded mock transport."""
    fake = FakeGateway()
    monkeypatch.setattr("openedx_ai_assistant.providers.OpenAI", fake.client_factory())
    return fake
