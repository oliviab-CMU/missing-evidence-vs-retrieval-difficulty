import json
import pytest
from src.agents.llm import LLMConfig, LLMClient, LLMError
from tests.fakes import FakeLLM


@pytest.fixture
def sleeps(monkeypatch):
    """Record backoff durations instead of actually sleeping."""
    recorded = []
    monkeypatch.setattr("src.agents.llm.time.sleep", recorded.append)
    return recorded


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


def test_service_tier_from_env(monkeypatch):
    """Flex-only hosted models (e.g. Sail Qwen3.6-35B-A3B) reject requests
    without service_tier; unset means the key is omitted entirely."""
    import os
    monkeypatch.setenv("SAIL_BASE_URL", "https://x/v1")
    monkeypatch.setenv("SAIL_API_KEY", "k")
    monkeypatch.setenv("SAIL_MODEL", "m")
    for raw, expected in (("flex", "flex"), ("", None), (None, None)):
        if raw is None:
            monkeypatch.delenv("SAIL_SERVICE_TIER", raising=False)
        else:
            monkeypatch.setenv("SAIL_SERVICE_TIER", raw)
        assert LLMConfig.from_env("SAIL").service_tier == expected
    assert LLMConfig("http://x", "k", "m").service_tier is None


def test_reasoning_effort_from_env(monkeypatch):
    """Reasoning models (audit judge Kimi) can exhaust max_tokens on thinking
    and return empty content; REASONING_EFFORT bounds that. Unset -> omitted."""
    monkeypatch.setenv("JUDGE_BASE_URL", "https://x/v1")
    monkeypatch.setenv("JUDGE_API_KEY", "k")
    monkeypatch.setenv("JUDGE_MODEL", "m")
    for raw, expected in (("low", "low"), ("", None), (None, None)):
        if raw is None:
            monkeypatch.delenv("JUDGE_REASONING_EFFORT", raising=False)
        else:
            monkeypatch.setenv("JUDGE_REASONING_EFFORT", raw)
        assert LLMConfig.from_env("JUDGE").reasoning_effort == expected
    assert LLMConfig("http://x", "k", "m").reasoning_effort is None


def test_reasoning_effort_sent_only_when_set():
    """reasoning_effort is a request kwarg only when configured."""
    import types
    seen = {}
    def fake_create(**kw):
        seen.update(kw)
        return _chat_completion()
    fake_openai = types.SimpleNamespace(
        chat=types.SimpleNamespace(
            completions=types.SimpleNamespace(create=fake_create)))
    for effort, expected in (("low", "low"), (None, None)):
        seen.clear()
        client = LLMClient(LLMConfig("http://x", "k", "m", reasoning_effort=effort))
        client.client = fake_openai
        client.chat([{"role": "user", "content": "q"}])
        assert seen.get("reasoning_effort") is expected
        assert ("reasoning_effort" in seen) is (effort is not None)


def test_service_tier_sent_only_when_set():
    """service_tier is a request kwarg only when configured (unset providers
    would reject an unknown field). Stub the OpenAI client — _raw_chat builds
    the kwarg dict, so stubbing _raw_chat itself would bypass the injection."""
    import types
    seen = {}
    def fake_create(**kw):
        seen.update(kw)
        return _chat_completion()
    fake_openai = types.SimpleNamespace(
        chat=types.SimpleNamespace(
            completions=types.SimpleNamespace(create=fake_create)))
    for tier, expected in (("flex", "flex"), (None, None)):
        seen.clear()
        client = LLMClient(LLMConfig("http://x", "k", "m", service_tier=tier))
        client.client = fake_openai
        client.chat([{"role": "user", "content": "q"}])
        assert seen.get("service_tier") is expected
        assert ("service_tier" in seen) is (tier is not None)


def test_fake_llm_scripts_and_records():
    fake = FakeLLM([{"role": "assistant", "content": "hi"},
                    {"role": "assistant", "content": "there"}])
    assert fake.chat([{"role": "user", "content": "a"}])["content"] == "hi"
    assert fake.chat([{"role": "user", "content": "b"}])["content"] == "there"
    assert len(fake.calls) == 2


def test_retry_then_success(sleeps):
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
    assert len(sleeps) == 2  # one backoff per retry, none for the success


def test_exhausted_retries_raises(sleeps):
    def always_fail(**kw):
        raise _rate_limit_error("no")
    client = LLMClient(LLMConfig("http://x", "k", "m"))
    client._raw_chat = always_fail
    with pytest.raises(LLMError):
        client.chat([{"role": "user", "content": "q"}])
    assert len(sleeps) == 3  # max_retries=3 → one sleep between each attempt
    assert sleeps[0] < sleeps[1] < sleeps[2]  # exponential backoff


def _status_error(status):
    import httpx
    import openai
    request = httpx.Request("POST", "http://x/v1/chat/completions")
    response = httpx.Response(status, request=request)
    cls = openai.InternalServerError if status >= 500 else openai.APIStatusError
    return cls(f"status {status}", response=response, body=None)


def test_connection_error_is_retried(sleeps):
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
    assert len(sleeps) == 1


def test_internal_server_error_is_retried(sleeps):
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
    assert len(sleeps) == 1


@pytest.mark.parametrize("status", [400, 401, 404])
def test_permanent_4xx_raises_immediately(status, sleeps):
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
    assert sleeps == []  # permanent errors must not back off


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


def test_config_error_names_missing_var(monkeypatch):
    import pytest
    from src.agents.llm import LLMConfig, LLMConfigError
    for k in ("FIREWORKS_BASE_URL", "FIREWORKS_API_KEY", "FIREWORKS_MODEL"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(LLMConfigError, match="FIREWORKS_API_KEY"):
        LLMConfig.from_env("FIREWORKS")

def test_judge_config_from_env_separate(monkeypatch):
    from src.agents.llm import LLMConfig, judge_config_from_env
    monkeypatch.setenv("JUDGE_BASE_URL", "https://j.example/v1")
    monkeypatch.setenv("JUDGE_API_KEY", "k")
    monkeypatch.setenv("JUDGE_MODEL", "judge-m")
    monkeypatch.setenv("JUDGE_PRICE_IN", "0.5")
    monkeypatch.setenv("JUDGE_PRICE_OUT", "2.0")
    agent = LLMConfig("https://a.example/v1", "a", "agent-m")
    cfg, separate = judge_config_from_env(agent)
    assert separate is True
    # Judge temperature defaults to OMITTED (None): Kimi K3.1-Pro fixes
    # temperature at 1.0 and its docs say not to pass it explicitly.
    # The judge keeps its own 1024 default (JUDGE_MAX_TOKENS); the agent's
    # 8192 default (decision truncation-handling.md) must not leak into it.
    assert cfg == LLMConfig("https://j.example/v1", "k", "judge-m", 0.5, 2.0,
                            temperature=None, max_tokens=1024)


def test_judge_temperature_unset_omits_explicit_none_keeps_value(monkeypatch):
    """Kimi K3.1-Pro fixes temperature at 1.0 and rejects an explicit value;
    JUDGE_TEMPERATURE unset/empty must omit the parameter, a set value wins."""
    from src.agents.llm import LLMConfig, judge_config_from_env
    for k in ("JUDGE_BASE_URL", "JUDGE_API_KEY", "JUDGE_MODEL"):
        monkeypatch.setenv(k, {"JUDGE_BASE_URL": "https://j.example/v1",
                               "JUDGE_API_KEY": "k", "JUDGE_MODEL": "m"}[k])
    agent = LLMConfig("https://a.example/v1", "a", "agent-m")
    monkeypatch.delenv("JUDGE_TEMPERATURE", raising=False)
    cfg, _ = judge_config_from_env(agent)
    assert cfg.temperature is None
    monkeypatch.setenv("JUDGE_TEMPERATURE", "")
    cfg, _ = judge_config_from_env(agent)
    assert cfg.temperature is None
    monkeypatch.setenv("JUDGE_TEMPERATURE", "0.3")
    cfg, _ = judge_config_from_env(agent)
    assert cfg.temperature == 0.3


def test_temperature_omitted_when_none():
    """temperature=None sends no temperature key; a float sends it."""
    import types
    def make_client(temp):
        seen = {}
        def fake_create(**kw):
            seen.update(kw)
            return _chat_completion()
        client = LLMClient(LLMConfig("http://x", "k", "m", temperature=temp))
        client.client = types.SimpleNamespace(
            chat=types.SimpleNamespace(
                completions=types.SimpleNamespace(create=fake_create)))
        client.chat([{"role": "user", "content": "q"}])
        return seen
    assert "temperature" not in make_client(None)
    assert make_client(0.5)["temperature"] == 0.5


def test_use_max_completion_tokens_from_env(monkeypatch):
    """Sail's reference deprecates `max_tokens`; USE_MAX_COMPLETION_TOKENS=1
    sends `max_completion_tokens` instead (opt-in, off for other providers)."""
    monkeypatch.setenv("X_BASE_URL", "u")
    monkeypatch.setenv("X_API_KEY", "k")
    monkeypatch.setenv("X_MODEL", "m")
    for raw, expected in (("1", True), ("true", True), ("0", False),
                         ("", False), (None, False)):
        if raw is None:
            monkeypatch.delenv("X_USE_MAX_COMPLETION_TOKENS", raising=False)
        else:
            monkeypatch.setenv("X_USE_MAX_COMPLETION_TOKENS", raw)
        assert LLMConfig.from_env("X").use_max_completion_tokens is expected


def test_max_completion_tokens_swaps_request_param():
    """The completion budget rides `max_completion_tokens` when opted in,
    `max_tokens` otherwise — never both."""
    import types

    def make_client(flag):
        seen = {}

        def fake_create(**kw):
            seen.update(kw)
            return _chat_completion()
        client = LLMClient(LLMConfig("http://x", "k", "m", max_tokens=64,
                                      use_max_completion_tokens=flag))
        client.client = types.SimpleNamespace(
            chat=types.SimpleNamespace(
                completions=types.SimpleNamespace(create=fake_create)))
        client.chat([{"role": "user", "content": "q"}])
        return seen
    modern = make_client(True)
    assert modern["max_completion_tokens"] == 64 and "max_tokens" not in modern
    legacy = make_client(False)
    assert legacy["max_tokens"] == 64 and "max_completion_tokens" not in legacy


def test_judge_config_from_env_fallback(monkeypatch):
    from src.agents.llm import LLMConfig, judge_config_from_env
    for k in ("JUDGE_BASE_URL", "JUDGE_API_KEY", "JUDGE_MODEL"):
        monkeypatch.delenv(k, raising=False)
    agent = LLMConfig("https://a.example/v1", "a", "agent-m")
    cfg, separate = judge_config_from_env(agent)
    assert separate is False and cfg is agent


@pytest.mark.parametrize("missing", ["JUDGE_BASE_URL", "JUDGE_API_KEY",
                                     "JUDGE_MODEL"])
def test_judge_config_partial_set_falls_back(monkeypatch, missing):
    # Partial JUDGE_* sets are a misconfiguration: never mix agent and judge
    # settings into one config. Fall back wholesale to the agent config.
    from src.agents.llm import LLMConfig, judge_config_from_env
    monkeypatch.setenv("JUDGE_BASE_URL", "https://j.example/v1")
    monkeypatch.setenv("JUDGE_API_KEY", "k")
    monkeypatch.setenv("JUDGE_MODEL", "judge-m")
    monkeypatch.delenv(missing)
    agent = LLMConfig("https://a.example/v1", "a", "agent-m")
    cfg, separate = judge_config_from_env(agent)
    assert separate is False and cfg is agent


def test_judge_config_prices_optional(monkeypatch):
    from src.agents.llm import LLMConfig, judge_config_from_env
    monkeypatch.setenv("JUDGE_BASE_URL", "https://j.example/v1")
    monkeypatch.setenv("JUDGE_API_KEY", "k")
    monkeypatch.setenv("JUDGE_MODEL", "judge-m")
    for k in ("JUDGE_PRICE_IN", "JUDGE_PRICE_OUT"):
        monkeypatch.delenv(k, raising=False)
    agent = LLMConfig("https://a.example/v1", "a", "agent-m", 1.0, 2.0)
    cfg, separate = judge_config_from_env(agent)
    assert separate is True
    assert cfg.price_in is None and cfg.price_out is None


def test_config_prices_default_none(monkeypatch):
    from src.agents.llm import LLMConfig
    monkeypatch.setenv("X_BASE_URL", "u"); monkeypatch.setenv("X_API_KEY", "k")
    monkeypatch.setenv("X_MODEL", "m")
    monkeypatch.delenv("X_PRICE_IN", raising=False)
    cfg = LLMConfig.from_env("X")
    assert cfg.price_in is None and cfg.price_out is None

def test_config_prices_parsed(monkeypatch):
    from src.agents.llm import LLMConfig
    monkeypatch.setenv("X_BASE_URL", "u"); monkeypatch.setenv("X_API_KEY", "k")
    monkeypatch.setenv("X_MODEL", "m")
    monkeypatch.setenv("X_PRICE_IN", "0.5"); monkeypatch.setenv("X_PRICE_OUT", "2.0")
    cfg = LLMConfig.from_env("X")
    assert cfg.price_in == 0.5 and cfg.price_out == 2.0


class _StubResp:
    def __init__(self, content):
        import types
        msg = types.SimpleNamespace(
            content=content,
            model_dump=lambda exclude_none=True: {"role": "assistant",
                                                   "content": content})
        self.choices = [types.SimpleNamespace(message=msg)]
        self.usage = types.SimpleNamespace(total_tokens=300, prompt_tokens=200,
                                           completion_tokens=100)

def test_client_ledger():
    from src.agents import llm as m
    cfg = m.LLMConfig("u", "k", "m", 0.5, 2.0)  # $/1M: in 0.5, out 2.0
    client = m.LLMClient.__new__(m.LLMClient)
    client.cfg = cfg
    client.client = None
    client.total_tokens = 0; client.total_tokens_in = 0; client.total_tokens_out = 0
    client.total_cost_usd = 0.0; client.last_usage = None; client.last_cost_usd = 0.0
    client.last_tokens_in = 0; client.last_tokens_out = 0
    client._raw_chat = lambda **kw: _StubResp("hi")
    out = client.chat([{"role": "user", "content": "x"}])
    assert out["content"] == "hi"
    assert client.last_tokens_in == 200 and client.last_tokens_out == 100
    # 200/1M * 0.5 + 100/1M * 2.0 = 0.0001 + 0.0002
    assert abs(client.last_cost_usd - 0.0003) < 1e-12
    assert client.total_tokens == 300
    assert abs(client.total_cost_usd - 0.0003) < 1e-12
    # Second call accumulates cumulatively; per-call stats stay per-call.
    client.chat([{"role": "user", "content": "y"}])
    assert client.last_tokens_in == 200 and client.last_tokens_out == 100
    assert abs(client.last_cost_usd - 0.0003) < 1e-12
    assert client.total_tokens == 600
    assert client.total_tokens_in == 400 and client.total_tokens_out == 200
    assert abs(client.total_cost_usd - 0.0006) < 1e-12

def test_client_no_usage_resets_per_call_stats():
    from src.agents import llm as m
    cfg = m.LLMConfig("u", "k", "m", 0.5, 2.0)
    client = m.LLMClient.__new__(m.LLMClient)
    client.cfg = cfg; client.client = None
    client.total_tokens = 0; client.total_tokens_in = 0; client.total_tokens_out = 0
    client.total_cost_usd = 0.0; client.last_usage = None; client.last_cost_usd = 0.0
    client.last_tokens_in = 0; client.last_tokens_out = 0
    responses = [_StubResp("hi"), _StubResp("hi")]
    responses[1].usage = None
    client._raw_chat = lambda **kw: responses.pop(0)
    client.chat([{"role": "user", "content": "x"}])
    assert client.last_tokens_in == 200 and client.last_tokens_out == 100
    client.chat([{"role": "user", "content": "x"}])
    assert client.last_tokens_in == 0 and client.last_tokens_out == 0
    assert client.last_cost_usd == 0.0
    assert client.last_usage is None
    # Cumulative totals are untouched by the usage-less response.
    assert client.total_tokens_in == 200 and client.total_tokens_out == 100
    assert abs(client.total_cost_usd - 0.0003) < 1e-12

def test_fake_llm_zero_initialized():
    fake = FakeLLM([])
    assert fake.total_tokens_in == 0
    assert fake.total_tokens_out == 0
    assert fake.total_cost_usd == 0.0
    assert fake.last_cost_usd == 0.0
    assert fake.last_tokens_in == 0
    assert fake.last_tokens_out == 0

def test_client_no_usage_no_crash():
    from src.agents import llm as m
    import types
    cfg = m.LLMConfig("u", "k", "m")
    client = m.LLMClient.__new__(m.LLMClient)
    client.cfg = cfg; client.client = None
    client.total_tokens = 0; client.total_tokens_in = 0; client.total_tokens_out = 0
    client.total_cost_usd = 0.0; client.last_usage = None; client.last_cost_usd = 0.0
    client.last_tokens_in = 0; client.last_tokens_out = 0
    resp = _StubResp("hi")
    resp.usage = None
    client._raw_chat = lambda **kw: resp
    client.chat([{"role": "user", "content": "x"}])
    assert client.last_cost_usd == 0.0


def test_from_env_sampling_defaults(monkeypatch):
    monkeypatch.setenv("SAIL_BASE_URL", "https://x/v1")
    monkeypatch.setenv("SAIL_API_KEY", "k")
    monkeypatch.setenv("SAIL_MODEL", "m")
    monkeypatch.delenv("SAIL_MAX_TOKENS", raising=False)
    cfg = LLMConfig.from_env("SAIL")
    assert cfg.temperature == 0.0
    # Agent output cap raised 1024 -> 8192 (decision truncation-handling.md).
    assert cfg.max_tokens == 8192
    assert cfg.api_seed is None


def test_agent_max_tokens_default_does_not_change_judge_default(monkeypatch):
    from src.agents.llm import judge_config_from_env
    for key in ("SAIL_MAX_TOKENS", "JUDGE_MAX_TOKENS"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("SAIL_BASE_URL", "https://x/v1")
    monkeypatch.setenv("SAIL_API_KEY", "k")
    monkeypatch.setenv("SAIL_MODEL", "m")
    monkeypatch.setenv("JUDGE_BASE_URL", "https://j/v1")
    monkeypatch.setenv("JUDGE_API_KEY", "jk")
    monkeypatch.setenv("JUDGE_MODEL", "judge-m")
    agent = LLMConfig.from_env("SAIL")
    judge, separate = judge_config_from_env(agent)
    assert separate is True
    assert agent.max_tokens == 8192 and judge.max_tokens == 1024


def test_agent_max_tokens_is_sent_to_the_provider(monkeypatch):
    captured = {}

    class _Completions:
        def create(self, **kw):
            captured.update(kw)
            raise RuntimeError("stop")  # capture only; never a network call

    client = LLMClient.__new__(LLMClient)
    client.cfg = LLMConfig("http://x", "k", "m")
    client.client = type("C", (), {"chat": type("Ch", (), {"completions": _Completions()})()})()
    with pytest.raises(RuntimeError):
        client._raw_chat([{"role": "user", "content": "hi"}])
    assert captured["max_tokens"] == 8192


def test_from_env_sampling_overrides(monkeypatch):
    monkeypatch.setenv("SAIL_BASE_URL", "https://x/v1")
    monkeypatch.setenv("SAIL_API_KEY", "k")
    monkeypatch.setenv("SAIL_MODEL", "m")
    monkeypatch.setenv("SAIL_TEMPERATURE", "0.7")
    monkeypatch.setenv("SAIL_MAX_TOKENS", "2048")
    monkeypatch.setenv("SAIL_SEED", "42")
    cfg = LLMConfig.from_env("SAIL")
    assert (cfg.temperature, cfg.max_tokens, cfg.api_seed) == (0.7, 2048, 42)


def test_raw_chat_sends_sampling_params(monkeypatch):
    captured = {}

    class Cap:
        def create(self, **kw):
            captured.update(kw)
            return _chat_completion("ok")

    client = LLMClient(LLMConfig("http://x", "k", "m", temperature=0.3,
                                 max_tokens=64, api_seed=7))
    client.client = type("P", (), {
        "chat": type("C", (), {"completions": Cap()})})()
    client.chat([{"role": "user", "content": "q"}])
    assert captured["temperature"] == 0.3
    assert captured["max_tokens"] == 64
    assert captured["seed"] == 7


def test_raw_chat_omits_none_seed(monkeypatch):
    captured = {}

    class Cap:
        def create(self, **kw):
            captured.update(kw)
            return _chat_completion("ok")

    client = LLMClient(LLMConfig("http://x", "k", "m"))
    client.client = type("P", (), {
        "chat": type("C", (), {"completions": Cap()})})()
    client.chat([{"role": "user", "content": "q"}])
    assert "seed" not in captured



def _chat_completion_with_reason(content="ok", finish_reason="stop",
                                 total_tokens=10):
    completion = _chat_completion(content, total_tokens=total_tokens)
    completion.choices[0].finish_reason = finish_reason
    return completion


def test_truncation_retries_once_then_succeeds():
    """finish_reason='length' means the model ran out of budget mid-output
    (p0023's judge JSON was cut at 2048 tokens). One retry, then a normal stop.
    Applies to non-greedy calls (the judge omits temperature); see the
    temperature-0 test below."""
    calls = []

    def fake_raw(**kw):
        calls.append(kw)
        if len(calls) == 1:
            return _chat_completion_with_reason('{"derivable": tr', "length")
        return _chat_completion_with_reason('{"derivable": true}', "stop")

    client = LLMClient(LLMConfig("http://x", "k", "m", temperature=None))
    client._raw_chat = fake_raw
    msg = client.chat([{"role": "user", "content": "q"}])
    assert msg["content"] == '{"derivable": true}'
    assert len(calls) == 2  # exactly one retry


def test_truncation_twice_raises_distinguishable_error(sleeps):
    from src.agents.llm import LLMTruncationError

    calls = []

    def fake_raw(**kw):
        calls.append(kw)
        return _chat_completion_with_reason('{"derivable": tr', "length")

    client = LLMClient(LLMConfig("http://x", "k", "m", temperature=None))
    client._raw_chat = fake_raw
    with pytest.raises(LLMTruncationError) as e:
        client.chat([{"role": "user", "content": "q"}])
    assert len(calls) == 2  # one attempt + one retry, no more
    assert "length" in str(e.value)
    assert e.value.partial_content == '{"derivable": tr'
    # Truncation retries must not sleep like transient backoff.
    assert sleeps == []


def test_truncation_error_is_an_llm_error():
    from src.agents.llm import LLMError, LLMTruncationError
    assert issubclass(LLMTruncationError, LLMError)


def test_last_call_stats_are_per_thread_and_totals_are_exact(monkeypatch):
    # Concurrent episodes share one client; each harness must read ITS call's
    # usage, and the totals must not lose updates.
    import threading
    import openai
    cfg = LLMConfig("https://x/v1", "k", "m", price_in=1.0, price_out=0.0)
    client = LLMClient(cfg)
    barrier = threading.Barrier(8)

    def fake_raw(messages, tools=None, response_format=None):
        n = messages[0]["n"]
        return openai.types.chat.ChatCompletion(
            id="c", created=0, model="m", object="chat.completion",
            choices=[{"index": 0, "finish_reason": "stop",
                      "message": {"role": "assistant", "content": "ok"}}],
            usage={"prompt_tokens": n, "completion_tokens": 0, "total_tokens": n})
    monkeypatch.setattr(client, "_raw_chat", fake_raw)
    seen = {}

    def worker(n):
        barrier.wait()
        client.chat([{"role": "user", "content": "x", "n": n}])
        barrier.wait()  # every thread has called before anyone reads
        seen[n] = client.last_tokens_in

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(1, 9)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert seen == {n: n for n in range(1, 9)}
    assert client.total_tokens_in == sum(range(1, 9))
    assert client.total_cost_usd == pytest.approx(sum(range(1, 9)) / 1e6)


def test_greedy_call_is_not_reasked_after_truncation(sleeps):
    # 2026-11-24: at temperature 0 an identical re-ask almost always truncates
    # again; the retry doubled a looping call's wall time and cost (GLM
    # closed-book: 22/350 calls, an estimated 40-60% of the run's tokens).
    from src.agents.llm import LLMTruncationError
    calls = []

    def fake_raw(**kw):
        calls.append(kw)
        return _chat_completion_with_reason("thinking...", "length")

    client = LLMClient(LLMConfig("http://x", "k", "m", temperature=0.0))
    client._raw_chat = fake_raw
    with pytest.raises(LLMTruncationError):
        client.chat([{"role": "user", "content": "q"}])
    assert len(calls) == 1


def test_truncation_retries_env_override_and_explicit_argument(monkeypatch):
    from src.agents.llm import LLMTruncationError
    monkeypatch.setenv("T_BASE_URL", "http://x")
    monkeypatch.setenv("T_API_KEY", "k")
    monkeypatch.setenv("T_MODEL", "m")
    assert LLMConfig.from_env("T").effective_truncation_retries == 0  # default temp 0
    monkeypatch.setenv("T_TRUNCATION_RETRIES", "2")
    cfg = LLMConfig.from_env("T")
    assert cfg.effective_truncation_retries == 2
    calls = []

    def fake_raw(**kw):
        calls.append(kw)
        return _chat_completion_with_reason("x", "length")
    client = LLMClient(cfg)
    client._raw_chat = fake_raw
    with pytest.raises(LLMTruncationError):
        client.chat([{"role": "user", "content": "q"}])
    assert len(calls) == 3
    calls.clear()
    with pytest.raises(LLMTruncationError):
        client.chat([{"role": "user", "content": "q"}], truncation_retries=0)
    assert len(calls) == 1  # explicit argument (smoke test) still wins


def test_http_timeout_configured_and_sdk_retries_disabled(monkeypatch):
    # Our retry loop is the only one: SDK retries nested inside it made one
    # stalled call cost up to 4 x 3 x 600 s.
    monkeypatch.setenv("T_BASE_URL", "http://x")
    monkeypatch.setenv("T_API_KEY", "k")
    monkeypatch.setenv("T_MODEL", "m")
    assert LLMConfig.from_env("T").timeout_s == 600.0
    monkeypatch.setenv("T_TIMEOUT", "120")
    client = LLMClient(LLMConfig.from_env("T"))
    assert client.client.max_retries == 0
    assert client.client.timeout == 120.0


def test_timeout_is_retried_by_our_loop_only(sleeps):
    import httpx
    import openai
    n = []

    def times_out(**kw):
        n.append(1)
        raise openai.APITimeoutError(request=httpx.Request("POST", "http://x"))
    client = LLMClient(LLMConfig("http://x", "k", "m"))
    client._raw_chat = times_out
    with pytest.raises(LLMError):
        client.chat([{"role": "user", "content": "q"}])
    assert len(n) == 4  # 1 + max_retries=3, bounded
