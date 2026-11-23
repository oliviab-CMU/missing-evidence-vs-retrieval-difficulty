"""Smoke-test logic with fakes only: no network, no credits."""
import json
from pathlib import Path
import pytest
from src import smoke_test
from tests.fakes import FakeLLM
from tests.agents.test_harness import tool_msg
from tests.pairs.test_freeze import toy_example


def _ep(action="answer", events=1, reminded=False, tokens=10, engagement=None, name="search"):
    events_list = [{"call": {"function": {"name": name, "arguments": "{}"}}, "status": "ok"}
                   for _ in range(events)]
    return {"action": action, "episode_id": f"p_{action}", "engagement": engagement,
            "trace": [{"tool_events": events_list, "reminded": reminded, "tokens_in": tokens}]}


def test_no_tool_calls_is_a_failure():
    checks = smoke_test.check_policy("standard", [_ep(events=0), _ep(events=0)])
    assert any(level == "FAIL" and "no native tool calls" in m for level, m in checks)


def test_healthy_standard_policy_is_ok():
    checks = smoke_test.check_policy("standard", [_ep(), _ep("abstain")])
    assert [level for level, _ in checks] == ["OK"]


def test_warnings_for_reminders_cap_and_missing_usage():
    checks = smoke_test.check_policy("standard", [_ep("exhausted", reminded=True, tokens=0)])
    messages = " ".join(m for _, m in checks)
    assert "reminder" in messages and "turn cap" in messages and "no token usage" in messages


def test_inert_interventions_are_flagged():
    conf = smoke_test.check_policy("confidence", [_ep()])
    assert any("inert" in m for _, m in conf)
    evidence = smoke_test.check_policy("evidence", [_ep(engagement={"successful_relations": 0})])
    assert any("record is inert" in m for _, m in evidence)
    used = smoke_test.check_policy("evidence", [_ep(engagement={"successful_relations": 2})])
    assert not any("inert" in m for _, m in used)


def test_episode_error_fails():
    err = {"action": "error", "reason": "401 unauthorized", "trace": []}
    assert smoke_test.check_policy("standard", [err])[0][0] == "FAIL"


@pytest.mark.parametrize("raw,level", [
    ('{"derivable": true, "answer": "x"}', "OK"),
    ("Sure! It is derivable.", "FAIL"),
    ('{"answer": "x"}', "FAIL"),
])
def test_judge_reply_must_parse(raw, level):
    assert smoke_test.check_judge_reply("gate1_available_answerable", raw)[0] == level


def test_pick_smoke_pair_passes_offline_gates():
    from src.pairs.audit import offline_gate3
    examples = [toy_example(f"ex{i}", f"Name{i}") for i in range(6)]
    assert offline_gate3(smoke_test.pick_smoke_pair(examples, scan=6)).passed


def test_main_agent_only_end_to_end_with_fakes(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    examples = [toy_example(f"ex{i}", f"Name{i}") for i in range(6)]
    monkeypatch.setattr(smoke_test, "load_examples", lambda: examples)
    monkeypatch.setattr(smoke_test, "load_dotenv", lambda: None)
    scripted = [tool_msg("answer", {"text": "history"})] * 2
    monkeypatch.setattr(smoke_test, "LLMClient", lambda cfg: FakeLLM(list(scripted)))
    monkeypatch.setattr(smoke_test, "probe_endpoint", lambda cfg: None)
    for k, v in {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"}.items():
        monkeypatch.setenv(k, v)
    rc = smoke_test.main(["--model-config", "X", "--skip-judge", "--policies", "standard"])
    out = capsys.readouterr().out
    assert rc == 0, out
    run_dir = next(Path("results/smoke").iterdir())
    assert (run_dir / "smoke_pair.jsonl").exists()
    rows = [json.loads(l) for l in (run_dir / "episodes_standard.jsonl").read_text().splitlines()]
    assert [r["condition"] for r in rows] == ["available", "missing"]
    assert "[OK] standard" in out
    assert "[OK] agent m @ u: reachable" in out
    report = json.loads((run_dir / "report.json").read_text())
    assert all(item["level"] != "FAIL" for item in report)


def test_main_rejects_unknown_policy(monkeypatch):
    monkeypatch.setattr(smoke_test, "load_dotenv", lambda: None)
    with pytest.raises(SystemExit):
        smoke_test.main(["--policies", "standard,bogus"])


# --- preflight and error de-cascading (2026-11-20: a revoked Sail key produced
# 24 FAIL/WARN lines, most of them misleading knock-on findings) ---

def _openai_error(cls, status, message):
    import httpx
    response = httpx.Response(status, request=httpx.Request("POST", "https://api.test/v1/chat"))
    return cls(message, response=response, body={"error": {"message": message}})


def _cfg(model="m"):
    from src.agents.llm import LLMConfig
    return LLMConfig(base_url="https://api.test/v1", api_key="k", model=model)


def _raising(exc):
    def probe(cfg):
        raise exc
    return probe


def test_preflight_rejected_key_names_the_env_var():
    import openai
    level, msg = smoke_test.preflight("agent", "SAIL", _cfg(), probe=_raising(
        _openai_error(openai.AuthenticationError, 401, "Invalid API key")))
    assert level == "FAIL"
    assert "API key rejected (401)" in msg and "SAIL_API_KEY" in msg


def test_preflight_tier_restricted_model_explains_the_400():
    import openai
    level, msg = smoke_test.preflight("agent", "SAIL", _cfg("Qwen/Qwen3.6-35B-A3B"), probe=_raising(
        _openai_error(openai.BadRequestError, 400, "this model supports: flex")))
    assert level == "FAIL"
    assert "this model supports: flex" in msg and "SAIL_MODEL" in msg


def test_preflight_unknown_model_and_unreachable_endpoint():
    import openai
    level, msg = smoke_test.preflight("judge", "JUDGE", _cfg(), probe=_raising(
        _openai_error(openai.NotFoundError, 404, "model not found")))
    assert level == "FAIL" and "JUDGE_MODEL" in msg
    level, msg = smoke_test.preflight("judge", "JUDGE", _cfg(), probe=_raising(
        ConnectionError("dns")))
    assert level == "FAIL" and "unreachable" in msg


def test_preflight_ok_and_truncated_probe_counts_as_reachable(monkeypatch):
    from src.agents.llm import LLMTruncationError
    assert smoke_test.preflight("agent", "SAIL", _cfg(), probe=lambda cfg: None)[0] == "OK"

    class Truncating:
        def __init__(self, cfg):
            assert cfg.max_tokens == 16  # the probe must stay tiny
        def chat(self, *a, **kw):
            raise LLMTruncationError("cut", partial_content="O")
    monkeypatch.setattr(smoke_test, "LLMClient", Truncating)
    smoke_test.probe_endpoint(_cfg())  # must not raise


def test_main_stops_at_preflight_before_building_pairs_or_running(
        monkeypatch, tmp_path, capsys):
    import openai
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(smoke_test, "load_dotenv", lambda: None)
    monkeypatch.setattr(smoke_test, "load_examples", lambda: (_ for _ in ()).throw(
        AssertionError("pair building must not start after a failed preflight")))
    monkeypatch.setattr(smoke_test, "probe_endpoint", _raising(
        _openai_error(openai.AuthenticationError, 401, "Invalid API key")))
    for k, v in {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                 "JUDGE_BASE_URL": "u", "JUDGE_API_KEY": "k", "JUDGE_MODEL": "j"}.items():
        monkeypatch.setenv(k, v)
    rc = smoke_test.main(["--model-config", "X"])
    out = capsys.readouterr().out
    assert rc == 1
    run_dir = next(Path("results/smoke").iterdir())
    report = json.loads((run_dir / "report.json").read_text())
    # Exactly one line per endpoint, both actionable; nothing else.
    assert [r["level"] for r in report] == ["FAIL", "FAIL"]
    assert "JUDGE_API_KEY" in report[0]["message"] and "X_API_KEY" in report[1]["message"]
    assert not list(run_dir.glob("episodes_*.jsonl"))
    assert "Stopped at preflight" in out


def test_all_errored_episodes_report_only_the_error_once():
    err = {"action": "error", "reason": "Error code: 401 - Invalid API key", "trace": []}
    for policy in smoke_test.POLICIES:
        checks = smoke_test.check_policy(policy, [dict(err), dict(err)])
        assert checks == [("FAIL", f"{policy}: episode error (2/2 twins): "
                                   "Error code: 401 - Invalid API key")]


def test_partial_error_still_runs_the_other_checks():
    err = {"action": "error", "reason": "boom", "trace": []}
    checks = smoke_test.check_policy("confidence", [err, _ep()])
    messages = " ".join(m for _, m in checks)
    assert "(1/2 twins)" in messages and "inert" in messages


def test_judge_section_omits_cost_line_when_every_call_failed(monkeypatch, tmp_path):
    from src.agents.llm import LLMConfig
    from tests.pairs.test_freeze import toy_example
    pair = smoke_test.pick_smoke_pair([toy_example(f"ex{i}", f"Name{i}") for i in range(6)], scan=6)
    for k, v in {"JUDGE_BASE_URL": "u", "JUDGE_API_KEY": "k", "JUDGE_MODEL": "j"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(smoke_test, "LLMClient", lambda cfg: FakeLLM([]))  # every call raises
    checks = smoke_test._judge_section(pair, LLMConfig("u", "k", "agent"), tmp_path)
    assert checks and all(level == "FAIL" for level, _ in checks)
    assert not any("spent $" in m for _, m in checks)


def test_confidence_report_rate_below_threshold_warns():
    turns = [{"tool_events": [{"call": {"function": {"name": "search", "arguments": "{}"}},
                               "status": "ok"}], "tokens_in": 5, "confidence": c}
             for c in (0.9, None, None, None)]
    ep = {"action": "answer", "episode_id": "p_a", "engagement": None, "trace": turns}
    checks = smoke_test.check_policy("confidence", [ep])
    assert any(level == "WARN" and "1/4 turns" in m for level, m in checks)
    full = [dict(t, confidence=0.5) for t in turns]
    ok = smoke_test.check_policy("confidence", [dict(ep, trace=full)])
    assert not any("turns carried" in m or "inert" in m for _, m in ok)


def test_truncated_episode_warns_but_is_not_an_episode_error():
    checks = smoke_test.check_policy("standard", [_ep(), dict(_ep(), action="truncated")])
    assert any(level == "WARN" and "1/2 twins truncated" in m for level, m in checks)
    assert not any("episode error" in m for _, m in checks)
