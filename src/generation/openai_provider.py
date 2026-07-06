from openai import OpenAI

from src.config.settings import get_settings
from src.contracts.model_provider import ModelRequest, ModelResponse


class OpenAIProvider:
    def __init__(self, model_id: str) -> None:
        settings = get_settings()
        self._client = OpenAI(api_key=settings.openai_api_key)
        self._model_id = model_id

    def generate(self, req: ModelRequest) -> ModelResponse:
        messages = []
        if req.system:
            messages.append({"role": "system", "content": req.system})
        messages.extend(req.messages)

        response = self._client.chat.completions.create(
            model=self._model_id,
            messages=messages,
            max_tokens=req.max_output_tokens,
        )
        return ModelResponse(text=response.choices[0].message.content or "", model_id=self._model_id)
