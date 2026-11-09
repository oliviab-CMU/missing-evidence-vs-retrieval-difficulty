import json
import pytest
from src.agents.llm import LLMConfig, LLMClient, FakeLLM, LLMError


def _rate_limit_error(message="slow down"):
    """Build an openai.RateLimitError compatible with openai>=2.x.

    The brief's `openai.RateLimitError(msg, response=None, body=None)` does not
    work on openai 2.24.0 (the constructor dereferences `response.request`), so
    we supply a real httpx.Response with a 429 status instead.
    """
    import httpx
    import openai
    request = httpx.Request("POST", "http://x/v1/chat/completions")
    return openai.RateLimitError(
        message, response=httpx.Response(429, request=request), body=None
    )


def _chat_completion(content="ok", total_tokens=10):
    """Build a real openai ChatCompletion, as returned by the SDK."""
    import openai
    return openai.types.chat.ChatCompletion(
        id="chatcmpl-test",
        created=0,
        model="m",
        object="chat.completion",
        choices=[
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
        usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": total_tokens},
    )


def test_from_env(monkeypatch):
    monkeypatch.setenv("SAIL_BASE_URL", "https://x/v1")
    monkeypatch.setenv("SAIL_API_KEY", "k")
    monkeypatch.setenv("SAIL_MODEL", "qwen3.5-9b")
    cfg = LLMConfig.from_env("SAIL")
    assert cfg == LLMConfig("https://x/v1", "k", "qwen3.5-9b")


def test_fake_llm_scripts_and_records():
    fake = FakeLLM([{"role": "assistant", "content": "hi"},
                    {"role": "assistant", "content": "there"}])
    assert fake.chat([{"role": "user", "content": "a"}])["content"] == "hi"
    assert fake.chat([{"role": "user", "content": "b"}])["content"] == "there"
    assert len(fake.calls) == 2


def test_retry_then_success():
    class Flaky:
        def __init__(self): self.n = 0
        def __call__(self, **kw):
            self.n += 1
            if self.n < 3:
                raise _rate_limit_error()
            return _chat_completion("ok", total_tokens=10)
    client = LLMClient(LLMConfig("http://x", "k", "m"))
    client._raw_chat = Flaky()
    msg = client.chat([{"role": "user", "content": "q"}])
    assert msg["content"] == "ok"
    assert client.total_tokens == 10


def test_exhausted_retries_raises():
    def always_fail(**kw):
        raise _rate_limit_error("no")
    client = LLMClient(LLMConfig("http://x", "k", "m"))
    client._raw_chat = always_fail
    with pytest.raises(LLMError):
        client.chat([{"role": "user", "content": "q"}])


def _status_error(status):
    import httpx
    import openai
    request = httpx.Request("POST", "http://x/v1/chat/completions")
    response = httpx.Response(status, request=request)
    cls = openai.InternalServerError if status >= 500 else openai.APIStatusError
    return cls(f"status {status}", response=response, body=None)


def test_connection_error_is_retried():
    import httpx
    import openai
    request = httpx.Request("POST", "http://x/v1/chat/completions")
    errors = [openai.APIConnectionError(request=request)]

    class Flaky:
        def __init__(self): self.n = 0
        def __call__(self, **kw):
            self.n += 1
            if self.n == 1:
                raise errors[0]
            return _chat_completion("ok")
    client = LLMClient(LLMConfig("http://x", "k", "m"))
    fake = Flaky()
    client._raw_chat = fake
    assert client.chat([{"role": "user", "content": "q"}])["content"] == "ok"
    assert fake.n == 2


def test_internal_server_error_is_retried():
    class Flaky:
        def __init__(self): self.n = 0
        def __call__(self, **kw):
            self.n += 1
            if self.n == 1:
                raise _status_error(500)
            return _chat_completion("ok")
    client = LLMClient(LLMConfig("http://x", "k", "m"))
    fake = Flaky()
    client._raw_chat = fake
    assert client.chat([{"role": "user", "content": "q"}])["content"] == "ok"
    assert fake.n == 2


@pytest.mark.parametrize("status", [400, 401, 404])
def test_permanent_4xx_raises_immediately(status):
    # I6: permanent client errors must not be retried (no wasted attempts/sleep).
    class Failing:
        def __init__(self): self.n = 0
        def __call__(self, **kw):
            self.n += 1
            raise _status_error(status)
    client = LLMClient(LLMConfig("http://x", "k", "m"))
    fake = Failing()
    client._raw_chat = fake
    with pytest.raises(Exception) as e:
        client.chat([{"role": "user", "content": "q"}])
    assert not isinstance(e.value, LLMError)
    assert fake.n == 1


def test_response_format_forwarded_and_none_fields_dropped(monkeypatch):
    # I5: judge route forwards response_format; I7: `annotations: None` is not echoed.
    seen = {}

    def fake_raw(**kw):
        seen.update(kw)
        return _chat_completion("{}")
    client = LLMClient(LLMConfig("http://x", "k", "m"))
    client._raw_chat = fake_raw
    msg = client.chat([{"role": "user", "content": "q"}],
                      response_format={"type": "json_object"})
    assert seen["response_format"] == {"type": "json_object"}
    assert "annotations" not in msg and msg["content"] == "{}"
    assert msg["role"] == "assistant"


def test_fake_llm_accepts_response_format():
    fake = FakeLLM([{"role": "assistant", "content": "hi"}])
    out = fake.chat([{"role": "user", "content": "a"}],
                    response_format={"type": "json_object"})
    assert out["content"] == "hi"
    assert fake.calls[0]["response_format"] == {"type": "json_object"}

