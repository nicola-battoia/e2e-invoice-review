"""Dependency composition for the correction-email drafting service."""

from app.config import Settings, get_settings
from app.correction_email.service import CorrectionEmailService
from app.providers.azure_openai_responses import AzureOpenAIResponsesProvider


def build_correction_email_service(
    settings: Settings | None = None,
) -> CorrectionEmailService:
    """Build the draft service lazily from the shared Azure Responses adapter."""

    resolved_settings = settings or get_settings()
    provider = AzureOpenAIResponsesProvider(
        endpoint=resolved_settings.azure_openai_endpoint,
        deployment_name=resolved_settings.azure_openai_deployment,
        api_key=resolved_settings.azure_openai_api_key,
    )
    return CorrectionEmailService(provider)
