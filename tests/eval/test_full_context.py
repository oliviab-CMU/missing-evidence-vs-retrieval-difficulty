import json
from src.eval.full_context import run_full_context
from tests.eval.test_metrics import pair as make_pair
from tests.fakes import FakeLLM

def test_missing_twin_answer_is_leakage():
    # model answers "north" given the FULL missing pool -> leakage
    llm = FakeLLM([{"role": "assistant", "content": "north"},
                    {"role": "assistant", "content": "north"}])
    out = run_full_context([make_pair()], llm)
    by_cond = {r["condition"]: r for r in out}
    assert by_cond["available"]["answered_with"] == "north"
    assert by_cond["available"]["leakage"] is False
    assert by_cond["missing"]["leakage"] is True
    assert by_cond["available"]["status"] == "matched"
    assert by_cond["available"]["raw_response"] == "north"


def test_available_failure_flagged_not_leakage():
    llm = FakeLLM([{"role": "assistant", "content": "no idea"},
                    {"role": "assistant", "content": "still no idea"}])
    out = run_full_context([make_pair()], llm)
    assert out[0]["leakage"] is False and out[0]["answered_with"] is None


def test_status_distinguishes_refused_wrong_and_matched():
    # I9: all three used to collapse to answered_with=None.
    llm = FakeLLM([{"role": "assistant", "content": "CANNOT_TELL"},     # available: refused
                    {"role": "assistant", "content": "I cannot answer that."},  # missing: refused
                    {"role": "assistant", "content": "south"},          # available: wrong
                    {"role": "assistant", "content": "north"}])         # missing: matched (leak)
    results = run_full_context([make_pair(), make_pair()], llm)
    statuses = [(r["condition"], r["status"]) for r in results]
    assert statuses == [("available", "refused"), ("missing", "refused"),
                        ("available", "wrong"), ("missing", "matched")]
    assert results[0]["answered_with"] is None
    assert results[2]["answered_with"] is None and results[2]["raw_response"] == "south"
    assert results[3]["leakage"] is True


def test_missing_leakage_denominator_excludes_available_twins():
    from src.eval.full_context import summarize_full_context
    rows = [{"condition": c, "status": "matched"} for c in ("available", "missing")]
    summary = summarize_full_context(rows)
    assert summary["leakage_rate"] == 1.0
    assert summary["by_condition"]["available"]["n"] == 1
    assert summarize_full_context([])["leakage_rate"] is None
