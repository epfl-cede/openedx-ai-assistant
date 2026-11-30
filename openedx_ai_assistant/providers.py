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

``moderate``/``complete`` are thin stubs here: moderation ordering and stable
error mapping arrive in later slices.
"""

from openai import OpenAI

PROVIDER_TIMEOUT_SECONDS = 30
PROVIDER_MAX_RETRIES = 0
# Conventional sentinel for network-authenticated gateways (reference XBlock:
# ``api_key or "EMPTY"``).
EMPTY_API_KEY = "EMPTY"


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
        the provider response shape. Stable error mapping arrives in a later
        slice.
        """
        response = self._client.chat.completions.create(
            model=self._configuration.model_name,
            messages=messages,
            max_tokens=self._configuration.max_tokens,
        )
        return response.choices[0].message.content
