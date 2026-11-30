"""Fake AI gateway at the HTTP boundary: the real ``openai`` SDK over ``httpx.MockTransport``.

``FakeGateway.client_factory()`` is a drop-in for ``openai.OpenAI`` with a
mock ``http_client`` bound, so the plugin's own client construction, request
building and response parsing run unchanged. Every request is recorded.
"""

import functools
import json
from dataclasses import dataclass

import httpx
import openai


@dataclass(frozen=True)
class RecordedRequest:
    method: str
    url: str
    headers: httpx.Headers
    json: object


class FakeGateway:
    """Answers ``POST .../chat/completions`` with queued replies; anything else is a 404."""

    def __init__(self):
        self.requests = []
        self._answers = []

    def queue_answer(self, content):
        self._answers.append(content)

    def client_factory(self):
        http_client = httpx.Client(transport=httpx.MockTransport(self._handle))
        return functools.partial(openai.OpenAI, http_client=http_client)

    def completion_requests(self):
        return [r for r in self.requests if r.url.endswith("/chat/completions")]

    def _handle(self, request):
        body = json.loads(request.content) if request.content else None
        self.requests.append(RecordedRequest(request.method, str(request.url), request.headers, body))
        if request.method == "POST" and request.url.path.endswith("/chat/completions"):
            content = self._answers.pop(0) if self._answers else "Fake gateway answer."
            return httpx.Response(200, json=_chat_completion(body["model"], content))
        return httpx.Response(404, json={"error": {"message": "not found"}})


def _chat_completion(model, content):
    return {
        "id": "chatcmpl-fake",
        "object": "chat.completion",
        "created": 0,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
    }
