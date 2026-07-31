"""Azure OpenAI chat-completions adapter.

OpenAI SDK objects stay in this module. Callers receive only plain strings
through the provider-independent service contract.
"""

from openai import OpenAI


class AzureOpenAIChatProvider:
    """Send chat-completion requests to an Azure AI Foundry deployment."""

    def __init__(self, *, endpoint: str, api_key: str) -> None:
        self._client = OpenAI(base_url=endpoint, api_key=api_key)

    def complete(self, *, deployment_name: str, prompt: str) -> str:
        """Return the first non-empty text completion from ``deployment_name``."""

        completion = self._client.chat.completions.create(
            model=deployment_name,
            messages=[{"role": "user", "content": prompt}],
        )
        if not completion.choices:
            raise ValueError("Azure OpenAI returned no completion choices.")

        content = completion.choices[0].message.content
        if not content or not content.strip():
            raise ValueError("Azure OpenAI returned an empty completion.")
        return content
