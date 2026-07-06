from vertexai.language_models import TextEmbeddingInput, TextEmbeddingModel

from src.config.settings import get_settings

_EMBEDDING_TASK_TYPE = "RETRIEVAL_DOCUMENT"


class VertexEmbedder:
    """Embeds chunk text with the project-pinned Vertex embedding model.

    The model ID is pinned in Settings (`embedding_model_id`) — changing it
    means re-embedding and re-indexing the whole corpus, so it must never be
    picked ad hoc at call sites.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._model = TextEmbeddingModel.from_pretrained(settings.embedding_model_id)
        self.model_id = settings.embedding_model_id

    def embed(self, texts: list[str]) -> list[list[float]]:
        inputs = [TextEmbeddingInput(text=text, task_type=_EMBEDDING_TASK_TYPE) for text in texts]
        embeddings = self._model.get_embeddings(inputs)
        return [embedding.values for embedding in embeddings]
