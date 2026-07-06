"""Describes images embedded in source documents as text so they can be
chunked, embedded, and retrieved like any other content — without this,
diagrams/charts/screenshots inside slides are invisible to the RAG pipeline.
"""

from google import genai
from google.genai import types

from src.config.settings import get_settings

_CAPTION_PROMPT = (
    "Describe this image in full detail so someone who cannot see it can "
    "understand every piece of information it contains. "
    "If it is a chart or graph: name the chart type, describe the axes, "
    "transcribe all labels and legend entries, and summarise the key trends "
    "and data points with their exact values. "
    "If it is a table: reproduce all cell content row by row. "
    "If it is a diagram or screenshot: describe the layout and transcribe all "
    "visible text verbatim. "
    "Be factual, complete, and do not omit numbers."
)


class VertexImageCaptioner:
    """Captions images via Gemini's multimodal input on Vertex AI.

    Uses the same model and location as `VertexGeminiProvider` (the `global`
    endpoint — see `settings.generation_location`), so captioning images
    requires no model access beyond what generation already needs.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._client = genai.Client(
            vertexai=True,
            project=settings.gcp_project_id,
            location=settings.generation_location,
        )
        self.model_id = settings.generation_model_id

    def caption(self, image_bytes: bytes, mime_type: str) -> str:
        response = self._client.models.generate_content(
            model=self.model_id,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                _CAPTION_PROMPT,
            ],
        )
        return (response.text or "").strip()
