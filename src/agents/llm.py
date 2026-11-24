"""OpenAI-compatible client with retries and token accounting."""
from __future__ import annotations
import os, random, threading, time
from dataclasses import dataclass


class LLMConfigError(Exception):
    pass


def _env_or_error(prefix: str, name: str) -> str:
    key = f"{prefix}_{name}"
    val = os.environ.get(key)
    if not val:
        raise LLMConfigError(
            f"`{key}` not set — copy .env_template to .env and fill it in")
    return val


def _env_float(prefix, name, default):
    raw = os.environ.get(f"{prefix}_{name}")
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(prefix, name, default):
    raw = os.environ.get(f"{prefix}_{name}")
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


# Agent per-call output cap (decision truncation-handling.md, 2026-11-22). The
# 2026-11-20 pilot ran at 1024 and 25 episodes ended truncated. The judge has
# its own builder and keeps its own default (JUDGE_MAX_TOKENS).
AGENT_MAX_TOKENS = 8192


@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    price_in: float | None = None   # $/1M prompt tokens
    price_out: float | None = None  # $/1M completion tokens
    # None = omit the parameter entirely (some reasoning models fix temperature
    # server-side and reject an explicit value; Kimi K3.1-Pro is one).
    temperature: float | None = 0.0
    max_tokens: int = AGENT_MAX_TOKENS
    api_seed: int | None = None
    service_tier: str | None = None  # provider-specific (e.g. Sail flex-only models)
    reasoning_effort: str | None = None  # e.g. 'high' to bound reasoning-model thinking
    use_max_completion_tokens: bool = False  # providers deprecating `max_tokens`
    # Re-asks after finish_reason='length'. None = automatic: 0 at temperature 0
    # (an identical greedy request almost always truncates again, so a retry
    # doubles a looping call's time and cost for ~no gain), 1 otherwise (e.g. the
    # judge, whose temperature is omitted). Override with <PREFIX>_TRUNCATION_RETRIES.
    truncation_retries: int | None = None
    # Per-request HTTP timeout (seconds). The SDK's own retries are disabled
    # (max_retries=0) so only `_request_with_retries` retries: before, a stalled
    # call could take 4 x 3 x 600 s. Override with <PREFIX>_TIMEOUT.
    timeout_s: float = 600.0

    @property
    def effective_truncation_retries(self) -> int:
        if self.truncation_retries is not None:
            return self.truncation_retries
        return 0 if self.temperature == 0 else 1

    @staticmethod
    def from_env(prefix: str) -> "LLMConfig":
        # Validate API_KEY first: the brief's error message and its test expect
        # the missing-key error to name `<PREFIX>_API_KEY`.
        api_key = _env_or_error(prefix, "API_KEY")
        return LLMConfig(
            _env_or_error(prefix, "BASE_URL"), api_key,
            _env_or_error(prefix, "MODEL"),
            price_in=_env_float(prefix, "PRICE_IN", None),
            price_out=_env_float(prefix, "PRICE_OUT", None),
            temperature=_env_float(prefix, "TEMPERATURE", 0.0),
            max_tokens=_env_int(prefix, "MAX_TOKENS", AGENT_MAX_TOKENS),
            api_seed=_env_int(prefix, "SEED", None),
            service_tier=(os.environ.get(f"{prefix}_SERVICE_TIER") or None),
            reasoning_effort=(os.environ.get(f"{prefix}_REASONING_EFFORT") or None),
            use_max_completion_tokens=(
                (os.environ.get(f"{prefix}_USE_MAX_COMPLETION_TOKENS") or "")
                .strip().lower() in ("1", "true", "yes")),
            truncation_retries=_env_int(prefix, "TRUNCATION_RETRIES", None),
            timeout_s=_env_float(prefix, "TIMEOUT", 600.0))


def judge_config_from_env(agent_cfg: LLMConfig) -> tuple[LLMConfig, bool]:
    """Judge config from JUDGE_* env vars, falling back to the agent's config.

    Returns `(config, judge_is_separate)`. A separate judge model must be
    configured as a complete set; a partial set falls back rather than
    mixing agent and judge settings into one config. Prices are optional
    (`JUDGE_PRICE_IN`/`JUDGE_PRICE_OUT`, $/1M tokens) and never inherited
    from the agent, since the judge is a different model and may have a
    different price sheet.

    Reads the real environment only: `load_dotenv` already ran in `main()`.

    The judge's temperature defaults to OMITTED (None): reasoning judges
    like Kimi K3.1-Pro fix temperature server-side and their docs say not to
    pass it explicitly. Setting `JUDGE_TEMPERATURE` opts back in.
    """
    names = ("BASE_URL", "API_KEY", "MODEL")
    values = {n: os.environ.get(f"JUDGE_{n}") for n in names}
    if not all(values.values()):
        return agent_cfg, False
    raw_temp = (os.environ.get("JUDGE_TEMPERATURE") or "").strip()
    return LLMConfig(
        base_url=values["BASE_URL"],
        api_key=values["API_KEY"],
        model=values["MODEL"],
        price_in=_env_float("JUDGE", "PRICE_IN", None),
        price_out=_env_float("JUDGE", "PRICE_OUT", None),
        temperature=float(raw_temp) if raw_temp else None,
        max_tokens=_env_int("JUDGE", "MAX_TOKENS", 1024),
        api_seed=_env_int("JUDGE", "SEED", None),
        service_tier=(os.environ.get("JUDGE_SERVICE_TIER") or None),
        reasoning_effort=(os.environ.get("JUDGE_REASONING_EFFORT") or None),
        use_max_completion_tokens=(
            (os.environ.get("JUDGE_USE_MAX_COMPLETION_TOKENS") or "")
            .strip().lower() in ("1", "true", "yes")),
    ), True


class LLMError(Exception):
    pass


class LLMTruncationError(LLMError):
    """Completion hit the token budget (`finish_reason == "length"`) twice.

    Subclass of LLMError so callers that already catch LLMError keep working;
    the distinct type lets the judge surface a truncated completion as a
    failed gate with a distinguishable reason instead of a bare JSON parse
    failure. `partial_content` keeps whatever text was emitted before the cut,
    for diagnostics.
    """
    def __init__(self, message: str, partial_content: str | None = None):
        super().__init__(message)
        self.partial_content = partial_content


# Sentinel a caller may return in place of a truncated completion so
# downstream parsers can report truncation distinctly from malformed output.
# Kept as a plain marker (not partial JSON) so incomplete output can never be
# accepted by accident.
TRUNCATION_MARKER = "[llm_truncated: finish_reason=length]"


class LLMClient:
    """OpenAI-compatible client; safe to share across worker threads.

    Running totals are updated under a lock. Per-call stats (``last_*``) are
    thread-local: the harness reads them right after its own ``chat`` call, and
    a shared attribute would hand it another episode's usage under concurrency.
    """

    def __init__(self, cfg: LLMConfig):
        import openai
        self.cfg = cfg
        # One retry layer only (ours): SDK retries nested inside it multiplied a
        # stalled call's wall time by 3.
        self.client = openai.OpenAI(base_url=cfg.base_url, api_key=cfg.api_key,
                                    timeout=cfg.timeout_s, max_retries=0)
        self.total_tokens = 0
        self.total_tokens_in = 0
        self.total_tokens_out = 0
        self.total_cost_usd = 0.0
        self.last_usage = None
        self.last_cost_usd = 0.0
        self.last_tokens_in = 0
        self.last_tokens_out = 0

    # Created lazily: test doubles subclass without calling __init__.
    def _state(self, name: str, factory):
        value = self.__dict__.get(name)
        if value is None:
            value = self.__dict__.setdefault(name, factory())
        return value

    @property
    def _tls(self) -> threading.local:
        return self._state("_tls_store", threading.local)

    @property
    def _totals_lock(self) -> threading.Lock:
        return self._state("_lock_store", threading.Lock)

    def _local(name: str, default):  # noqa: N805 - property factory, not a method
        return property(lambda self: getattr(self._tls, name, default),
                        lambda self, value: setattr(self._tls, name, value))

    last_usage = _local("last_usage", None)
    last_cost_usd = _local("last_cost_usd", 0.0)
    last_tokens_in = _local("last_tokens_in", 0)
    last_tokens_out = _local("last_tokens_out", 0)
    # Per-thread cumulative usage. An episode runs entirely on one thread, so
    # the difference before/after an episode is that episode's spend, including
    # truncation retries and calls that later raised. It stays correct under
    # --workers, where the shared totals mix concurrent episodes.
    thread_cost_usd = _local("thread_cost_usd", 0.0)
    thread_tokens_in = _local("thread_tokens_in", 0)
    thread_tokens_out = _local("thread_tokens_out", 0)
    del _local

    def _raw_chat(self, messages, tools=None, response_format=None):
        kw = {"model": self.cfg.model, "messages": messages}
        # Some reasoning models fix temperature server-side and reject an
        # explicit value (Kimi K3.1-Pro), so None must omit the key entirely.
        if self.cfg.temperature is not None:
            kw["temperature"] = self.cfg.temperature
        # Providers deprecating `max_tokens` (Sail's reference) want
        # `max_completion_tokens`; send exactly one of the two.
        budget_key = ("max_completion_tokens" if self.cfg.use_max_completion_tokens
                      else "max_tokens")
        kw[budget_key] = self.cfg.max_tokens
        if self.cfg.api_seed is not None:
            kw["seed"] = self.cfg.api_seed
        if self.cfg.service_tier:
            kw["service_tier"] = self.cfg.service_tier
        if self.cfg.reasoning_effort:
            # Reasoning models (e.g. Kimi as audit judge) can burn the whole
            # max_tokens budget on thinking and emit no content at all; an
            # explicit effort setting bounds that. Ignored by non-reasoning
            # endpoints only if the provider tolerates the field — set it
            # per-prefix only where it is supported.
            kw["reasoning_effort"] = self.cfg.reasoning_effort
        if tools:
            kw["tools"] = tools
        if response_format:
            kw["response_format"] = response_format
        return self.client.chat.completions.create(**kw)

    def _record_usage(self, resp) -> None:
        usage = getattr(resp, "usage", None)
        if usage is not None:
            tin = getattr(usage, "prompt_tokens", 0) or 0
            tout = getattr(usage, "completion_tokens", 0) or 0
            self.last_usage = {"total_tokens": usage.total_tokens,
                               "prompt_tokens": tin,
                               "completion_tokens": tout}
            self.last_tokens_in = tin
            self.last_tokens_out = tout
            cost = 0.0
            if self.cfg.price_in is not None:
                cost += tin / 1e6 * self.cfg.price_in
            if self.cfg.price_out is not None:
                cost += tout / 1e6 * self.cfg.price_out
            self.last_cost_usd = cost
            self.thread_cost_usd += cost
            self.thread_tokens_in += tin
            self.thread_tokens_out += tout
            # `--workers N` shares one client across threads: per-call stats are
            # thread-local (above), running totals must not lose updates.
            with self._totals_lock:
                self.total_tokens += usage.total_tokens
                self.total_tokens_in += tin
                self.total_tokens_out += tout
                self.total_cost_usd += cost
        else:
            # Per-call stats describe only the last response: do not let a
            # usage-less response leave stale values from a previous call.
            self.last_usage = None
            self.last_tokens_in = 0
            self.last_tokens_out = 0
            self.last_cost_usd = 0.0

    def _request_with_retries(self, messages, tools, max_retries,
                              response_format):
        """One request, retrying only transient failures.

        Permanent 4xx (400 bad request, 401 auth, 404 model) cannot succeed on
        retry and must surface immediately.
        """
        import openai
        transient = (openai.APIConnectionError, openai.RateLimitError,
                     openai.InternalServerError)
        for attempt in range(max_retries + 1):
            try:
                return self._raw_chat(messages=messages, tools=tools,
                                      response_format=response_format)
            except transient as e:
                if attempt >= max_retries:
                    raise LLMError(f"LLM failed after {max_retries + 1} attempts: {e}") from e
                time.sleep((2 ** attempt) + random.random())

    def chat(self, messages, tools=None, max_retries: int = 3,
             response_format=None, truncation_retries: int | None = None) -> dict:
        # Truncation is a distinct failure from transient errors: `finish_reason`
        # "length" means the model ran out of budget mid-output (e.g. a judge
        # cut off mid-JSON). Retry once with the same request — transient retry
        # machinery handles network/5xx, this outer loop only decides whether a
        # length-truncated completion gets another shot. If it truncates again,
        # raise a distinguishable error rather than silently returning a
        # partial response that callers would fail as an opaque parse error.
        if truncation_retries is None:
            cfg = getattr(self, "cfg", None)
            truncation_retries = (cfg.effective_truncation_retries if cfg is not None else 1)
        truncations = 0
        while True:
            resp = self._request_with_retries(messages, tools, max_retries,
                                              response_format)
            # Account every response, truncated or not: the tokens were spent.
            self._record_usage(resp)
            finish_reason = getattr(resp.choices[0], "finish_reason", None)
            if finish_reason == "length":
                if truncations < truncation_retries:
                    truncations += 1
                    continue
                raise LLMTruncationError(
                    f"completion truncated (finish_reason='length') on "
                    f"{truncations + 1} attempts; retry with a larger token "
                    f"budget or shorter input",
                    partial_content=_message_dict(resp.choices[0].message).get("content"))
            return _message_dict(resp.choices[0].message)


def _message_dict(message) -> dict:
    """Assistant message as a request-safe dict.

    Drop None-valued fields: strict OpenAI-compatible servers reject keys such as
    `annotations: None` (or a null `function_call`) echoed back in the history.
    """
    if hasattr(message, "model_dump"):
        return message.model_dump(exclude_none=True)
    return {k: v for k, v in dict(message).items() if v is not None}
