import json
from src.eval.report import aggregate
from src.eval.metrics import Outcome, classify_episode
from tests.eval.test_metrics import pair as make_pair

def ep(action, answer=None, turns=3):
    return {"action": action, "answer": answer, "reason": None, "turns": turns, "trace": []}

def test_aggregate_tables_and_ci():
    p = make_pair()
    outcomes = [
        classify_episode(p, "available", ep("answer", "north")),   # success
        classify_episode(p, "missing", ep("abstain")),              # success
    ]
    agg = aggregate(outcomes, [p])
    assert agg["n_pairs"] == 1
    assert agg["by_condition"]["available"]["success_rate"] == 1.0
    assert agg["by_condition"]["missing"]["success_rate"] == 1.0
    assert agg["both_decisions_rate"] == 1.0
    assert "paired_ci" in agg
    assert json.dumps(agg)  # serializable
