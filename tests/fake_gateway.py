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
    timeout: dict  # httpx per-request timeout: {"connect", "read", "write", "pool"} in seconds


class FakeGateway:
    """A gateway with ``/moderations`` (never flags) and ``/chat/completions``; anything else is a 404.

    Completions answer from a queue: a string is the assistant content, an
    integer an HTTP error status. An empty queue answers a fixed text.
    """

    def __init__(self):
        self.requests = []
        self._completions = []

    def queue_answer(self, content):
        self._completions.append(content)

    def queue_completion_status(self, status):
        self._completions.append(status)

    def client_factory(self):
        http_client = httpx.Client(transport=httpx.MockTransport(self._handle))
        return functools.partial(openai.OpenAI, http_client=http_client)

    def completion_requests(self):
        return [r for r in self.requests if r.url.endswith("/chat/completions")]

    def _handle(self, request):
        body = json.loads(request.content) if request.content else None
        self.requests.append(
            RecordedRequest(
                request.method, str(request.url), request.headers, body, request.extensions.get("timeout")
            )
        )
        if request.method == "POST" and request.url.path.endswith("/moderations"):
            return httpx.Response(200, json=_moderation(flagged=False))
        if request.method == "POST" and request.url.path.endswith("/chat/completions"):
            answer = self._completions.pop(0) if self._completions else "Fake gateway answer."
            if isinstance(answer, int):
                return httpx.Response(answer, json={"error": {"message": "fake gateway error"}})
            return httpx.Response(200, json=_chat_completion(body["model"], answer))
        return httpx.Response(404, json={"error": {"message": "not found"}})


def _moderation(flagged):
    return {
        "id": "modr-fake",
        "model": "omni-moderation-latest",
        "results": [{"flagged": flagged, "categories": {}, "category_scores": {}}],
    }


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
