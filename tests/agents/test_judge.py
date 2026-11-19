import json
from src.agents.llm import LLMConfig, LLMClient
from tests.fakes import FakeLLM
from src.run_experiment import LLMJudge


def test_judge_uses_llm_client_chat_with_strict_schema():
    # I5: judge calls go through LLMClient.chat (retries + token accounting),
    # forwarding the strict json_schema that pins the verdict fields —
    # including evidence_quote, which the offline anti-parametric validator
    # checks against the pool.
    fake = FakeLLM([{"role": "assistant", "content": json.dumps({"derivable": True})}])
    judge = LLMJudge(fake)
    assert judge.complete("system prompt", "user prompt") == json.dumps({"derivable": True})
    call = fake.calls[0]
    rf = call["response_format"]
    assert rf["type"] == "json_schema"
    assert "evidence_quote" in rf["json_schema"]["schema"]["properties"]
    assert rf["json_schema"]["strict"] is True
    assert call["messages"] == [{"role": "system", "content": "system prompt"},
                                {"role": "user", "content": "user prompt"}]


def test_gate4_uses_tone_match_schema():
    # Gate 4 checks `tone_match`, not `derivable` — forcing the verdict
    # schema on it made every gate-4 call fail (the 2026-11-18 trial audit's
    # 108/108 gate-4 failures). The tone schema must pin tone_match/reason.
    from src.pairs.audit import GATE4_SYS
    fake = FakeLLM([{"role": "assistant", "content": json.dumps({"tone_match": True})},
                     {"role": "assistant", "content": json.dumps({"derivable": True})}])
    judge = LLMJudge(fake)
    judge.complete(GATE4_SYS, "A vs B")
    judge.complete("You are auditing GATE_1", "q + pool")
    g4, g1 = (c["response_format"] for c in fake.calls)
    g4_props = g4["json_schema"]["schema"]["properties"]
    assert "tone_match" in g4_props and "derivable" not in g4_props
    assert g4["json_schema"]["schema"]["required"] == ["tone_match", "reason"]
    assert "derivable" in g1["json_schema"]["schema"]["properties"]


def test_judge_accumulates_tokens_through_client():
    client = LLMClient(LLMConfig("http://x", "k", "m"))

    def fake_raw(**kw):
        import openai
        return openai.types.chat.ChatCompletion(
            id="c", created=0, model="m", object="chat.completion",
            choices=[{"index": 0, "finish_reason": "stop",
                      "message": {"role": "assistant", "content": '{"derivable": true}'}}],
            usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 42})
    client._raw_chat = fake_raw
    judge = LLMJudge(client)
    judge.complete("s", "u")
    judge.complete("s", "u")
    assert client.total_tokens == 84


def test_judge_null_content_returns_empty_string():
    fake = FakeLLM([{"role": "assistant", "content": None}])
    assert LLMJudge(fake).complete("s", "u") == ""


def test_judge_exposes_wrapped_client_cost():
    # The audit fingerprint records judge spend; LLMJudge must forward the
    # wrapped client's ledger rather than keep its own (it has none).
    fake = FakeLLM([])
    fake.total_cost_usd = 1.25
    assert LLMJudge(fake).total_cost_usd == 1.25


def test_judge_returns_truncation_marker_instead_of_aborting():
    # A twice-truncated completion must not crash the audit: LLMJudge catches
    # LLMTruncationError and returns the marker so the gate fails with a
    # distinguishable "llm_truncated".
    from src.agents.llm import LLMTruncationError, TRUNCATION_MARKER

    class TruncatingClient(LLMClient):
        def __init__(self):
            self.cfg = LLMConfig("http://x", "k", "m")
            self.total_cost_usd = 0.0
            self.last_usage = None
            self.total_tokens = 0

        def chat(self, messages, tools=None, max_retries=3,
                 response_format=None, truncation_retries=1):
            raise LLMTruncationError("truncated", partial_content='{"deriva')

    assert LLMJudge(TruncatingClient()).complete("s", "u") == TRUNCATION_MARKER
