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
    report = json.loads((run_dir / "report.json").read_text())
    assert all(item["level"] != "FAIL" for item in report)


def test_main_rejects_unknown_policy(monkeypatch):
    monkeypatch.setattr(smoke_test, "load_dotenv", lambda: None)
    with pytest.raises(SystemExit):
        smoke_test.main(["--policies", "standard,bogus"])
