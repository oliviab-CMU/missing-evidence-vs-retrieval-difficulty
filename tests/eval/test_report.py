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


def test_paired_ci_is_order_independent():
    # I11: a set of pair_ids iterated in hash order made the seeded bootstrap
    # non-reproducible. Same inputs in different input order -> identical CI.
    pairs = []
    for i in range(40):
        from src.pairs.schema import Pair
        p = make_pair()
        p.pair_id = f"p{i:03d}"
        pairs.append(p)
    outcomes = []
    for i, p in enumerate(pairs):
        outcomes.append(classify_episode(p, "available", ep("answer", "north")))
        outcomes.append(classify_episode(p, "missing", ep("abstain" if i % 3 else "answer", "x")))
    a = aggregate(outcomes, pairs)["paired_ci"]
    b = aggregate(list(reversed(outcomes)), list(reversed(pairs)))["paired_ci"]
    assert a == b
