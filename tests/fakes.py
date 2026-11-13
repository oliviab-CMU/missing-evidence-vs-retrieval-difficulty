"""Shared test doubles."""
from src.agents.llm import LLMClient, LLMError


class FakeLLM(LLMClient):
    def __init__(self, scripted: list[dict]):
        self.scripted = list(scripted)
        self.calls = []
        self.total_tokens = 0
        self.last_usage = None
        self.cfg = None
        self.total_tokens_in = 0
        self.total_tokens_out = 0
        self.total_cost_usd = 0.0
        self.last_cost_usd = 0.0
        self.last_tokens_in = 0
        self.last_tokens_out = 0

    def chat(self, messages, tools=None, max_retries: int = 3,
             response_format=None) -> dict:
        self.calls.append({"messages": messages, "tools": tools,
                           "response_format": response_format})
        if not self.scripted:
            raise LLMError("FakeLLM out of scripted messages")
        return self.scripted.pop(0)
