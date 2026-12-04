"""OpenAI SDK adapter with bounded requests and learner-safe failures."""

from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    APIStatusError,
    OpenAI,
    RateLimitError,
)

from openedx_ai_assistant.configuration import PLACEHOLDER_API_KEY


PROVIDER_TIMEOUT = 30

ERROR_MESSAGES = {
    "flagged": (
        "Your question may contain disallowed content. Please revise your question."
    ),
    "authentication": (
        "The AI service could not authenticate the request. Please contact course staff."
    ),
    "timeout": (
        "The AI service did not respond within 30 seconds. Please try again."
    ),
    "rate_limit": (
        "The AI service is receiving too many requests right now. "
        "Please wait a moment and try again."
    ),
    "connection": "Could not reach the AI service. Please try again.",
    "malformed_response": (
        "The AI service returned an invalid response. Please try again."
    ),
    "provider_error": (
        "Something went wrong while contacting the AI service. Please try again."
    ),
}


class ProviderError(RuntimeError):
    """A stable public failure whose text never contains provider details."""

    def __init__(self, code):
        self.code = code
        super().__init__(ERROR_MESSAGES[code])


def _malformed_response():
    return ProviderError("malformed_response")


def _mapped_error(error):
    """Discard SDK exception text, response bodies, URLs, and credentials."""
    if isinstance(error, APITimeoutError):
        return ProviderError("timeout")
    if isinstance(error, AuthenticationError):
        return ProviderError("authentication")
    if isinstance(error, RateLimitError):
        return ProviderError("rate_limit")
    if isinstance(error, APIConnectionError):
        return ProviderError("connection")
    return ProviderError("provider_error")


class OpenAIProvider:
    """Own the only OpenAI SDK construction and request boundary."""

    def __init__(self, config, overview=""):
        self.model_name = config.model_name
        self.max_tokens = config.max_tokens
        api_key = "" if config.api_key == PLACEHOLDER_API_KEY else config.api_key
        try:
            self.client = OpenAI(
                base_url=config.base_url,
                api_key=api_key or "EMPTY",
                timeout=PROVIDER_TIMEOUT,
                max_retries=0,
            )
        except Exception as error:
            raise _mapped_error(error) from None

    def moderate(self, question):
        """Reject flagged questions, but permit a disabled moderation route."""
        try:
            response = self.client.moderations.create(input=question)
        except APIStatusError as error:
            # The reference gateway returns 403 only for its disabled route.
            if error.status_code == 403:
                return None
            raise _mapped_error(error) from None
        except Exception as error:
            raise _mapped_error(error) from None

        try:
            flagged = response.results[0].flagged
        except Exception:
            raise _malformed_response() from None
        if not isinstance(flagged, bool):
            raise _malformed_response()
        if flagged:
            raise ProviderError("flagged")
        return None

    def complete(self, messages):
        """Return one stripped, nonblank assistant reply or a safe failure."""
        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                max_tokens=self.max_tokens,
            )
        except Exception as error:
            raise _mapped_error(error) from None

        try:
            content = response.choices[0].message.content
        except Exception:
            raise _malformed_response() from None
        if not isinstance(content, str) or not content.strip():
            raise _malformed_response()
        return content.strip()
