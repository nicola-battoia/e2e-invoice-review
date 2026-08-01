"""Azure OpenAI adapter for strict general-ledger categorization."""

from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.providers.azure import AzureProvider

from app.accounting.catalog import format_catalog_for_prompt
from app.accounting.schemas import GlCategorizationInput, GlModelOutput

GL_CATEGORIZATION_PROMPT = "Suggest the best GL account for these normalized fields."

GL_CATEGORIZATION_INSTRUCTIONS = f"""\
Categorize an extracted invoice or receipt into exactly one account from the fixed catalog below.

Use only the normalized vendor or merchant name, document type, line-item descriptions and values,
receipt details, and totals supplied by the application. Invoices commonly represent supplier
services or purchases; receipts commonly represent expenses that have already been paid. Choose
the miscellaneous account only when no more specific account is reasonably supported.

{format_catalog_for_prompt()}

Return exactly one catalog code, a confidence from 0 to 1, and a brief evidence-based reason. Never
invent another account or infer that the suggestion has been approved.
"""


class AzureOpenAIGlCategorizationProvider:
    """Suggest a catalog code through Azure OpenAI Responses structured output."""

    def __init__(self, *, endpoint: str, deployment_name: str, api_key: str) -> None:
        provider = AzureProvider(
            azure_endpoint=_azure_openai_base_url(endpoint),
            api_key=api_key,
        )
        model = OpenAIResponsesModel(model_name=deployment_name, provider=provider)
        self._agent = Agent(
            model=model,
            output_type=GlModelOutput,
            instructions=GL_CATEGORIZATION_INSTRUCTIONS,
        )

    def suggest(self, categorization_input: GlCategorizationInput) -> GlModelOutput:
        """Return one strict catalog choice for normalized financial fields."""

        result = self._agent.run_sync(
            user_prompt=[
                GL_CATEGORIZATION_PROMPT,
                categorization_input.model_dump_json(indent=2),
            ]
        )
        return result.output


def _azure_openai_base_url(endpoint: str) -> str:
    """Accept either Azure's v1 base URL or its displayed Responses URL."""

    normalized_endpoint = endpoint.rstrip("/")
    if normalized_endpoint.endswith("/openai/v1/responses"):
        return normalized_endpoint.removesuffix("/responses")
    return normalized_endpoint
