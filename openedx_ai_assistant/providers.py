"""OpenAI 1.x SDK adapter + moderation and stable error mapping.

``AssistantProvider`` is the only object in the package that talks to the
OpenAI-compatible gateway. It is consumed exclusively by ``conversations``
(SPEC section 6: the provider SDK stays out of views and JavaScript).

Client construction is observable and performs no network I/O:

- ``base_url`` and ``api_key`` come from the validated ``Configuration``;
- ``timeout=30`` and ``max_retries=0`` are fixed (SPEC section 4);
- a missing/placeholder API key is already normalized to ``""`` by
  ``configuration.validate_ai_assistant``; it is passed to the SDK as the
  conventional ``"EMPTY"`` sentinel, matching the behavioral reference's
  ``get_openai_client`` behavior (the OpenAI 1.x/2.x SDK refuses a literal
  empty ``api_key`` — SPEC section 3).

Every provider/SDK failure crosses a single stable boundary:
:class:`ProviderError` with a fixed learner-safe message. Raw exception
classes, messages, response bodies, endpoints, and keys never escape.
"""

from openai import PermissionDeniedError, OpenAI

PROVIDER_TIMEOUT_SECONDS = 30
PROVIDER_MAX_RETRIES = 0
# Conventional sentinel for network-authenticated gateways (behavioral
# reference: ``api_key or "EMPTY"``).
EMPTY_API_KEY = "EMPTY"
# Fixed learner-safe error text: intentionally free of exception classes,
# provider bodies, endpoints, keys, and stack traces (SPEC section 10).
PROVIDER_ERROR_MESSAGE = (
    "The AI assistant is temporarily unavailable. Please try again later."
)
# Fixed learner-safe blocked-input message for moderation-flagged input
# (matching the behavioral reference moderation guardrail).
FLAGGED_INPUT_MESSAGE = (
    "Your question may contain disallowed content. Please revise your question."
)


class ProviderError(Exception):
    """Stable learner-safe error for every provider/SDK failure.

    The message is fixed so callers and views can surface it verbatim without
    leaking provider internals.
    """

    def __init__(self, message=PROVIDER_ERROR_MESSAGE):
        super().__init__(message)
        self.message = message


class FlaggedInputError(Exception):
    """Blocked-input error raised when moderation flags the question.

    This is a specific learner-safe outcome, distinct from
    :class:`ProviderError`: completion is blocked and nothing persists, but
    the learner is told their question was disallowed rather than that the
    service is down.
    """

    def __init__(self, message=FLAGGED_INPUT_MESSAGE):
        super().__init__(message)
        self.message = message


def to_provider_error(exc):
    """Collapse any provider/SDK failure into a package-owned safe error.

    Moderation's blocked-input outcome (:class:`FlaggedInputError`) is a
    specific learner-safe result rather than a provider failure, so it is
    preserved verbatim. Everything else maps to the fixed
    :class:`ProviderError` message so raw exception classes, messages,
    bodies, endpoints, and keys never escape the provider boundary.
    """
    if isinstance(exc, (ProviderError, FlaggedInputError)):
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

    def moderate(self, text):
        """Moderate ``text`` before completion.

        Calls ``client.moderations.create(input=text)`` (OpenAI 1.x/2.x API).
        A flagged result raises :class:`FlaggedInputError`. A gateway with its
        ``/moderations`` endpoint disabled fails open exactly as the reference
        does: the reference gateway rejects the request with HTTP 403
        ("passthrough disabled"), which the SDK raises as
        ``PermissionDeniedError``. Every other moderation failure
        (authentication, timeout, connection, rate-limit, malformed response)
        is collapsed to the stable :class:`ProviderError` (SPEC section 9).
        """
        try:
            response = self._client.moderations.create(input=text)
        except PermissionDeniedError:
            # Moderation is unavailable, not an error: fail open and let
            # completion run.
            return None
        except Exception as exc:  # noqa: BLE001 - stable moderation boundary
            raise to_provider_error(exc) from None

        results = getattr(response, "results", None)
        if not isinstance(results, (list, tuple)) or not results:
            raise ProviderError()
        flagged = getattr(results[0], "flagged", None)
        if not isinstance(flagged, bool):
            raise ProviderError()
        if flagged:
            raise FlaggedInputError()
        return None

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
            content = response.choices[0].message.content
        except Exception as exc:  # noqa: BLE001 - stable boundary
            raise to_provider_error(exc) from None

        # Empty or unknown provider responses must fail as a stable safe error
        # (SPEC section 10): ``conversations.chat`` truncates the result as
        # text, so only a non-empty string may cross this boundary.
        if not isinstance(content, str) or not content.strip():
            raise ProviderError()
        return content
