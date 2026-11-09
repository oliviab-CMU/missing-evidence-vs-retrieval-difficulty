"""OpenAI-compatible client with retries and token accounting; FakeLLM test double."""
from __future__ import annotations
import os, random, time
from dataclasses import dataclass


@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    model: str

    @staticmethod
    def from_env(prefix: str) -> "LLMConfig":
        return LLMConfig(os.environ[f"{prefix}_BASE_URL"],
                         os.environ[f"{prefix}_API_KEY"],
                         os.environ[f"{prefix}_MODEL"])


class LLMError(Exception):
    pass


class LLMClient:
    def __init__(self, cfg: LLMConfig):
        import openai
        self.cfg = cfg
        self.client = openai.OpenAI(base_url=cfg.base_url, api_key=cfg.api_key)
        self.total_tokens = 0
        self.last_usage = None

    def _raw_chat(self, messages, tools=None, response_format=None):
        kw = {"model": self.cfg.model, "messages": messages}
        if tools:
            kw["tools"] = tools
        if response_format:
            kw["response_format"] = response_format
        return self.client.chat.completions.create(**kw)

    def chat(self, messages, tools=None, max_retries: int = 3, response_format=None) -> dict:
        import openai
        # Retry only transient failures. Permanent 4xx (400 bad request, 401 auth,
        # 404 model) cannot succeed on retry and must surface immediately.
        transient = (openai.APIConnectionError, openai.RateLimitError,
                     openai.InternalServerError)
        for attempt in range(max_retries + 1):
            try:
                resp = self._raw_chat(messages=messages, tools=tools,
                                      response_format=response_format)
                usage = getattr(resp, "usage", None)
                if usage is not None:
                    self.last_usage = {"total_tokens": usage.total_tokens}
                    self.total_tokens += usage.total_tokens
                return _message_dict(resp.choices[0].message)
            except transient as e:
                if attempt >= max_retries:
                    raise LLMError(f"LLM failed after {max_retries + 1} attempts: {e}") from e
                time.sleep((2 ** attempt) + random.random())


def _message_dict(message) -> dict:
    """Assistant message as a request-safe dict.

    Drop None-valued fields: strict OpenAI-compatible servers reject keys such as
    `annotations: None` (or a null `function_call`) echoed back in the history.
    """
    if hasattr(message, "model_dump"):
        return message.model_dump(exclude_none=True)
    return {k: v for k, v in dict(message).items() if v is not None}


class FakeLLM(LLMClient):
    def __init__(self, scripted: list[dict]):
        self.scripted = list(scripted)
        self.calls = []
        self.total_tokens = 0
        self.last_usage = None
        self.cfg = None

    def chat(self, messages, tools=None, max_retries: int = 3,
             response_format=None) -> dict:
        self.calls.append({"messages": messages, "tools": tools,
                           "response_format": response_format})
        if not self.scripted:
            raise LLMError("FakeLLM out of scripted messages")
        return self.scripted.pop(0)
