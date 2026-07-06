from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")

    gcp_project_id: str = "ulintelligence"
    gcp_region: str = "asia-south1"

    # gemini-2.5-flash-lite is not published as a regional model in asia-south1
    # (confirmed 404 against the asia-south1 publisher-model API; it only
    # resolves in regions like us-central1). Vertex AI's "global" endpoint
    # dynamically routes to wherever the model has capacity, so generation
    # alone uses it — embeddings, Vector Search and Firestore stay pinned to
    # gcp_region (asia-south1) per the data-residency requirement.
    generation_location: str = "global"

    generation_model_id: str = "gemini-2.5-flash-lite"
    embedding_model_id: str = "text-embedding-005"

    vector_search_index_id: str | None = None
    vector_search_endpoint_id: str | None = None
    deployed_index_id: str | None = None

    retrieval_top_k: int = 15

    openai_api_key: str | None = None
    openai_model_id: str = "gpt-4o-mini"

    vllm_base_url: str = "http://0.0.0.0:8000/v1"
    vllm_model_id: str = "Qwen/Qwen3-8B-AWQ"
    vllm_enabled: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
