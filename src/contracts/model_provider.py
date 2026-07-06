from typing import Protocol

from pydantic import BaseModel


class ModelRequest(BaseModel):
    system: str
    messages: list[dict]
    max_output_tokens: int | None = None


class ModelResponse(BaseModel):
    text: str
    model_id: str


class ModelProvider(Protocol):
    def generate(self, req: ModelRequest) -> ModelResponse: ...
