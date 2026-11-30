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
    """A gateway with ``/moderations`` and ``/chat/completions``; anything else is a 404.

    Both endpoints answer from their own queue; an empty queue gives a
    successful default (not flagged / a fixed answer text). Queue entries:

    - moderation: ``True``/``False`` (flagged or not), an HTTP error status
      (``int``), a raw ``httpx.Response`` or an ``httpx`` exception to raise;
    - completion: a string (the assistant content), an HTTP error status
      (``int``), a raw ``httpx.Response``, an ``httpx`` exception to raise, or
      a callable run with the ``httpx.Request`` while the call is in flight
      (to interleave other requests) whose return value is one of the above.

    Error bodies echo the request URL and an internal detail, as real gateways
    may, so tests can prove neither reaches learners or logs.
    """

    ERROR_DETAIL = "fake-gateway-internal-detail"

    def __init__(self):
        self.requests = []
        self._moderations = []
        self._completions = []

    def queue_moderation(self, reply):
        self._moderations.append(reply)

    def queue_answer(self, content):
        self._completions.append(content)

    def queue_completion_status(self, status):
        self._completions.append(status)

    def queue_completion_reply(self, reply):
        """A raw ``httpx.Response``, an ``httpx`` exception or an in-flight callable for the next completion."""
        self._completions.append(reply)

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
            reply = self._moderations.pop(0) if self._moderations else False
            if isinstance(reply, bool):
                return httpx.Response(200, json=_moderation(flagged=reply))
            return self._raw_reply(request, reply)
        if request.method == "POST" and request.url.path.endswith("/chat/completions"):
            reply = self._completions.pop(0) if self._completions else "Fake gateway answer."
            if callable(reply):
                reply = reply(request)
            if isinstance(reply, str):
                return httpx.Response(200, json=_chat_completion(body["model"], reply))
            return self._raw_reply(request, reply)
        return self._error(request, 404)

    def _raw_reply(self, request, reply):
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, int):
            return self._error(request, reply)
        return reply

    def _error(self, request, status):
        return httpx.Response(
            status, json={"error": {"message": f"{self.ERROR_DETAIL} at {request.url}"}}
        )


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
