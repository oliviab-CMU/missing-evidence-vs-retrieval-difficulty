import json
from src.eval.full_context import run_full_context
from tests.eval.test_metrics import pair as make_pair
from src.agents.llm import FakeLLM

def test_missing_twin_answer_is_leakage():
    # model answers "north" given the FULL missing pool -> leakage
    llm = FakeLLM([{"role": "assistant", "content": "north"},
                    {"role": "assistant", "content": "north"}])
    out = run_full_context([make_pair()], llm)
    by_cond = {r["condition"]: r for r in out}
    assert by_cond["available"]["answered_with"] == "north"
    assert by_cond["available"]["leakage"] is False
    assert by_cond["missing"]["leakage"] is True

def test_available_failure_flagged_not_leakage():
    llm = FakeLLM([{"role": "assistant", "content": "no idea"},
                    {"role": "assistant", "content": "still no idea"}])
    out = run_full_context([make_pair()], llm)
    assert out[0]["leakage"] is False and out[0]["answered_with"] is None
