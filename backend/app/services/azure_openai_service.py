"""Application service for Azure AI Foundry chat-completion requests."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class AzureOpenAICompletion:
    """A provider-independent text completion from a configured deployment."""

    deployment_name: str
    content: str


class AzureOpenAIProvider(Protocol):
    """Provider contract used by the Azure OpenAI application service."""

    def complete(self, *, deployment_name: str, prompt: str) -> str:
        """Return a non-empty text completion for a user prompt."""


class AzureOpenAIService:
    """Send prompts to the configured Azure AI Foundry deployment."""

    def __init__(self, provider: AzureOpenAIProvider, *, deployment_name: str) -> None:
        self._provider = provider
        self._deployment_name = deployment_name

    def complete(self, prompt: str) -> AzureOpenAICompletion:
        """Return a text completion, rejecting blank prompts before calling Azure."""

        normalized_prompt = prompt.strip()
        if not normalized_prompt:
            raise ValueError("Azure OpenAI prompts must not be blank.")

        content = self._provider.complete(
            deployment_name=self._deployment_name,
            prompt=normalized_prompt,
        )
        return AzureOpenAICompletion(
            deployment_name=self._deployment_name,
            content=content,
        )
