"""Shared Azure OpenAI Responses adapter for strict structured output."""

from collections.abc import Sequence

from pydantic_ai import Agent, BinaryContent
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.providers.azure import AzureProvider

from app.providers.structured_output import BinaryAttachment, OutputT, PromptPart


class AzureOpenAIResponsesProvider:
    """Send provider-independent prompt parts through Azure OpenAI Responses."""

    def __init__(self, *, endpoint: str, deployment_name: str, api_key: str) -> None:
        provider = AzureProvider(
            azure_endpoint=_azure_openai_base_url(endpoint),
            api_key=api_key,
        )
        self._model = OpenAIResponsesModel(
            model_name=deployment_name,
            provider=provider,
        )

    def generate(
        self,
        *,
        instructions: str,
        user_parts: Sequence[PromptPart],
        output_type: type[OutputT],
    ) -> OutputT:
        """Map prompt content to PydanticAI and return its validated output."""

        agent: Agent[None, OutputT] = Agent(
            model=self._model,
            output_type=output_type,
            instructions=instructions,
        )
        result = agent.run_sync(
            user_prompt=[_to_pydantic_ai_part(part) for part in user_parts]
        )
        return result.output


def _to_pydantic_ai_part(part: PromptPart) -> str | BinaryContent:
    if isinstance(part, BinaryAttachment):
        return BinaryContent(data=part.data, media_type=part.media_type)
    return part


def _azure_openai_base_url(endpoint: str) -> str:
    """Accept either Azure's v1 base URL or its displayed Responses URL."""

    normalized_endpoint = endpoint.rstrip("/")
    if normalized_endpoint.endswith("/openai/v1/responses"):
        return normalized_endpoint.removesuffix("/responses")
    return normalized_endpoint
