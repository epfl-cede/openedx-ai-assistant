"""The AI gateway adapter: the only module that talks to the ``openai`` SDK.

The gateway URL, model and key come only from the course's validated
``AssistantConfig``; nothing from the request reaches the client.
"""

from openai import OpenAI

# Key sent when the course sets none: gateways that authenticate by network
# route accept the conventional sentinel (reference XBlock behaviour); the SDK
# refuses an empty key.
EMPTY_API_KEY = "EMPTY"
REQUEST_TIMEOUT_SECONDS = 30.0
TEMPERATURE = 0.5


def reply(config, messages):
    """The gateway's answer to ``messages`` (role/content dicts), stripped.

    The last message (the learner's new question) is moderated first, then
    the whole conversation is completed. One attempt per request, 30 s each.
    """
    client = OpenAI(
        api_key=config.api_key or EMPTY_API_KEY,
        base_url=config.base_url,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=0,
    )
    client.moderations.create(input=messages[-1]["content"])
    completion = client.chat.completions.create(
        model=config.model_name,
        messages=messages,
        max_tokens=config.max_tokens,
        temperature=TEMPERATURE,
    )
    return completion.choices[0].message.content.strip()
