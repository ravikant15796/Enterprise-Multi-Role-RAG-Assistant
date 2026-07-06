import re

import httpx
from openai import OpenAI

from src.contracts.model_provider import ModelRequest, ModelResponse

# Fraction of the context window reserved for output tokens.
_OUTPUT_FRACTION = 0.20
# Extra token buffer for chat-template overhead. The /tokenize endpoint returns the
# prompt token count but does NOT include the assistant-turn prefix tokens that vLLM
# injects at generation time (<|im_start|>assistant\n, BOS, think markers, etc.).
# Empirically this gap is ~200 tokens; using 500 for a safe margin.
_TEMPLATE_OVERHEAD = 500
# Minimum chars always kept in the last user message regardless of budget.
_MIN_CONTENT_CHARS = 300


class VLLMProvider:
    """Local vLLM server via its OpenAI-compatible chat completions API."""

    def __init__(self, base_url: str, model_id: str) -> None:
        # OpenAI client uses the /v1 base; root URL is used for vLLM-native endpoints.
        self._v1_url = base_url.rstrip("/")
        self._root_url = self._v1_url.removesuffix("/v1")
        self._client = OpenAI(base_url=base_url, api_key="none")
        self._model_id = model_id
        self._max_context_tokens = self._fetch_max_context()

    def _fetch_max_context(self) -> int:
        """Query /v1/models to read max_model_len for this model."""
        try:
            resp = httpx.get(f"{self._v1_url}/models", timeout=5)
            for m in resp.json().get("data", []):
                if m.get("id") == self._model_id:
                    val = m.get("max_model_len")
                    if isinstance(val, int) and val > 0:
                        return val
        except Exception:
            pass
        return 4096  # safe fallback

    def _count_tokens(self, messages: list[dict]) -> int:
        """Get the exact token count via vLLM's /tokenize endpoint (root path)."""
        try:
            resp = httpx.post(
                f"{self._root_url}/tokenize",
                json={"model": self._model_id, "messages": messages},
                timeout=10,
            )
            if resp.status_code == 200:
                return resp.json().get("count", 0)
        except Exception:
            pass
        # Fallback: rough character estimate
        total = sum(len(str(m.get("content", ""))) for m in messages)
        return total // 3

    def generate(self, req: ModelRequest) -> ModelResponse:
        reserved_output = max(256, int(self._max_context_tokens * _OUTPUT_FRACTION))
        input_token_limit = self._max_context_tokens - reserved_output - _TEMPLATE_OVERHEAD

        # Build full message list
        messages: list[dict] = []
        if req.system:
            messages.append({"role": "system", "content": req.system})
        messages.extend(req.messages)

        # Count exact tokens; if over budget, truncate the last user message.
        token_count = self._count_tokens(messages)
        if token_count > input_token_limit and messages:
            overage = token_count - input_token_limit
            # Chars to remove: overage tokens × 3 chars/token with a small buffer
            trim_chars = int(overage * 3 * 1.1) + 50
            last = messages[-1]
            content = str(last.get("content", ""))
            new_len = max(len(content) - trim_chars, _MIN_CONTENT_CHARS)
            messages[-1] = {**last, "content": content[:new_len]}

        max_tokens = req.max_output_tokens or reserved_output
        response = self._client.chat.completions.create(
            model=self._model_id,
            messages=messages,
            max_tokens=max_tokens,
            # Qwen3 thinking mode outputs chain-of-thought by default; disable it.
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        text = response.choices[0].message.content or ""
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
        return ModelResponse(text=text, model_id=self._model_id)
