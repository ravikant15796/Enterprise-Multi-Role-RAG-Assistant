from functools import lru_cache

from src.config.settings import get_settings
from src.contracts.model_provider import ModelProvider
from src.generation.openai_provider import OpenAIProvider
from src.generation.vertex_gemini import VertexGeminiProvider
from src.generation.vllm_provider import VLLMProvider


def list_available_providers() -> list[str]:
    settings = get_settings()
    providers = ["gemini", "openai"]
    if settings.vllm_enabled:
        providers.append("vllm")
    return providers


@lru_cache
def get_model_provider(provider: str) -> ModelProvider:
    """Return a cached provider instance for the given provider name.

    The specific model used by each provider is set in Settings, not chosen
    by the caller — adding a new model means updating the settings, not this
    function. Adding a new provider = a new ModelProvider class + a branch here.
    """
    settings = get_settings()
    if provider == "gemini":
        return VertexGeminiProvider(settings.generation_model_id)
    if provider == "openai":
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is not configured")
        return OpenAIProvider(settings.openai_model_id)
    if provider == "vllm":
        if not settings.vllm_enabled:
            raise ValueError("vLLM provider is not enabled")
        return VLLMProvider(settings.vllm_base_url, settings.vllm_model_id)
    raise ValueError(f"Unknown provider '{provider}'")
