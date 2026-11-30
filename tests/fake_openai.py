"""Endpoint-observable fake for the external OpenAI SDK boundary.

The HTTP isolation tests (slice 18) replace ``providers.OpenAI`` with this
fake so they can observe, through later HTTP requests only, which course's
``base_url`` and ``model`` were actually used for each ``ask``. The real
``AssistantProvider`` stays in the call path; only the external AI/HTTP
boundary is faked (SPEC section 8 / plan section 7.2).

The returned ``calls`` dict records:

- ``constructors``: the ``kwargs`` each ``OpenAI(...)`` construction received
  (including the per-request ``base_url``);
- ``moderate``: each moderation input text;
- ``complete``: each completion ``kwargs`` (including the configured ``model``
  and ``max_tokens``).
"""

from __future__ import annotations

from types import SimpleNamespace

import openedx_ai_assistant.providers as providers


def install_fake_openai(monkeypatch, *, reply="assistant reply", error=None):
    """Install a fake ``OpenAI`` and return the per-call observation records."""
    calls = {
        "constructors": [],
        "moderate": [],
        "complete": [],
    }

    class FakeCompletions:
        def create(self, **kwargs):
            calls["complete"].append(kwargs)
            if error is not None:
                raise error
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(message=SimpleNamespace(content=reply))
                ]
            )

    class FakeModerations:
        def create(self, input=None):
            calls["moderate"].append(input)
            return SimpleNamespace(
                results=[SimpleNamespace(flagged=False)]
            )

    class FakeChat:
        def __init__(self):
            self.completions = FakeCompletions()

    class FakeOpenAI:
        def __init__(self, **kwargs):
            calls["constructors"].append(kwargs)
            self.moderations = FakeModerations()
            self.chat = FakeChat()

    monkeypatch.setattr(providers, "OpenAI", FakeOpenAI)
    return calls
