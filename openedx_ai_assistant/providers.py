"""The AI gateway adapter: the only module that talks to the ``openai`` SDK.

The gateway URL, model and key come only from the course's validated
``AssistantConfig``; nothing from the request reaches the client.
"""

from openai import OpenAI


def reply(config, messages):
    """The gateway's answer to ``messages`` (role/content dicts), stripped."""
    client = OpenAI(api_key=config.api_key, base_url=config.base_url)
    completion = client.chat.completions.create(model=config.model_name, messages=messages)
    return completion.choices[0].message.content.strip()
