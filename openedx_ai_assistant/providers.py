"""OpenAI 1.x SDK adapter + moderation and stable error mapping.

``AssistantProvider`` is the only object in the package that talks to the
OpenAI-compatible gateway. It is consumed exclusively by ``conversations``
(SPEC section 6: the provider SDK stays out of views and JavaScript).

Client construction is observable and performs no network I/O:

- ``base_url`` and ``api_key`` come from the validated ``Configuration``;
- ``timeout=30`` and ``max_retries=0`` are fixed (SPEC section 4);
- a missing/placeholder API key is already normalized to ``""`` by
  ``configuration.validate_ai_assistant``; it is passed to the SDK as the
  conventional ``"EMPTY"`` sentinel, matching the reference XBlock's
  ``get_openai_client`` behavior (the OpenAI 1.x/2.x SDK refuses a literal
  empty ``api_key`` — SPEC section 3).

Every provider/SDK failure crosses a single stable boundary:
:class:`ProviderError` with a fixed learner-safe message. Raw exception
classes, messages, response bodies, endpoints, and keys never escape.
"""

from openai import OpenAI

PROVIDER_TIMEOUT_SECONDS = 30
PROVIDER_MAX_RETRIES = 0
# Conventional sentinel for network-authenticated gateways (reference XBlock:
# ``api_key or "EMPTY"``).
EMPTY_API_KEY = "EMPTY"
# Fixed learner-safe error text: intentionally free of exception classes,
# provider bodies, endpoints, keys, and stack traces (SPEC section 10).
PROVIDER_ERROR_MESSAGE = (
    "The AI assistant is temporarily unavailable. Please try again later."
)


class ProviderError(Exception):
    """Stable learner-safe error for every provider/SDK failure.

    The message is fixed so callers and views can surface it verbatim without
    leaking provider internals.
    """

    def __init__(self, message=PROVIDER_ERROR_MESSAGE):
        super().__init__(message)
        self.message = message


def to_provider_error(exc):
    """Collapse any provider/SDK failure into :class:`ProviderError`.

    The full auth/timeout/connection/rate-limit/malformed-response
    classification arrives in slice 11; until then every failure maps to the
    same safe, fixed message so raw exceptions never escape the provider
    boundary.
    """
    if isinstance(exc, ProviderError):
        return exc
    return ProviderError()



class AssistantProvider:
    """Real OpenAI gateway adapter owned by ``conversations`` only."""

    def __init__(self, configuration):
        self._configuration = configuration
        self._client = OpenAI(
            base_url=configuration.base_url,
            api_key=configuration.api_key or EMPTY_API_KEY,
            timeout=PROVIDER_TIMEOUT_SECONDS,
            max_retries=PROVIDER_MAX_RETRIES,
        )

    @property
    def client(self):
        """The constructed SDK client (observable configuration, no network)."""
        return self._client

    @property
    def model_name(self):
        """The configured provider model id."""
        return self._configuration.model_name

    @property
    def max_tokens(self):
        """The configured bounded ``max_tokens`` for completion requests."""
        return self._configuration.max_tokens

    def moderate(self, text):
        """Moderate ``text`` before completion (later slice)."""
        raise NotImplementedError

    def complete(self, messages):
        """Run a chat completion for ``messages`` and return the reply text.

        Forwards the configured model and ``max_tokens``. The SDK response is
        mapped to the assistant content here so ``conversations`` never sees
        the provider response shape. Any provider/SDK failure is collapsed to
        the stable :class:`ProviderError` boundary.
        """
        try:
            response = self._client.chat.completions.create(
                model=self._configuration.model_name,
                messages=messages,
                max_tokens=self._configuration.max_tokens,
            )
        except Exception as exc:  # noqa: BLE001 - stable boundary; classify in slice 11
            raise to_provider_error(exc) from None
        return response.choices[0].message.content
