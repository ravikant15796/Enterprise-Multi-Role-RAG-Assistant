from google import genai
from google.genai import types

from src.config.settings import get_settings
from src.contracts.model_provider import ModelRequest, ModelResponse


class VertexGeminiProvider:
    """`ModelProvider` implementation backed by Gemini on Vertex AI.

    The model ID is read from Settings (`generation_model_id`, pinned to
    `gemini-2.5-flash-lite`) — never hardcode a model name at the call site,
    that's what makes swapping models later a registry-only change.

    Uses `settings.generation_location` ("global") rather than `gcp_region`:
    gemini-2.5-flash-lite isn't published as a regional model in asia-south1,
    only the global endpoint resolves it. Embeddings, Vector Search and
    Firestore all stay pinned to asia-south1 — only generation calls route
    through the global endpoint.
    """

    def __init__(self, model_id: str) -> None:
        settings = get_settings()
        self._client = genai.Client(
            vertexai=True,
            project=settings.gcp_project_id,
            location=settings.generation_location,
        )
        self.model_id = model_id

    def generate(self, req: ModelRequest) -> ModelResponse:
        contents = [
            types.Content(role=_to_genai_role(message["role"]), parts=[types.Part(text=message["content"])])
            for message in req.messages
        ]

        response = self._client.models.generate_content(
            model=self.model_id,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=req.system,
                max_output_tokens=req.max_output_tokens,
            ),
        )

        return ModelResponse(text=response.text or "", model_id=self.model_id)


def _to_genai_role(role: str) -> str:
    return "model" if role == "assistant" else "user"
