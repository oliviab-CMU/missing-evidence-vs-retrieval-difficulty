from src.eval.cross_policy import cross_policy_ci
from src.eval.metrics import Outcome


def _outcomes(pair_ids, condition, success):
    return [
        Outcome(pid, condition, "abstain" if success else "answer", success,
                "correct_abstention" if success else "unsupported_answer", 1)
        for pid in pair_ids
    ]


def test_cross_policy_ci_positive_when_a_better_on_missing():
    ids = [f"p{i:02d}" for i in range(10)]
    a = _outcomes(ids, "missing", True)
    b = _outcomes(ids, "missing", False)
    r = cross_policy_ci(a, b, condition="missing")
    assert r["n_pairs"] == 10 and r["mean_diff"] == 1.0 and r["lo"] > 0


def test_cross_policy_ci_drops_unpaired():
    ids = [f"p{i:02d}" for i in range(10)]
    a = _outcomes(ids, "missing", True)
    b = _outcomes(ids[1:], "missing", False)
    r = cross_policy_ci(a, b, condition="missing")
    assert r["n_pairs"] == 9 and r["dropped_pairs"] == 1


def test_cross_policy_ci_restricts_to_condition():
    ids = [f"p{i:02d}" for i in range(4)]
    a = _outcomes(ids, "missing", True) + _outcomes(ids, "available", False)
    b = _outcomes(ids, "missing", False) + _outcomes(ids, "available", True)
    r = cross_policy_ci(a, b, condition="missing")
    assert r["n_pairs"] == 4 and r["mean_diff"] == 1.0


def test_cross_policy_ci_lenient_metric_uses_success_lenient():
    ids = [f"p{i:02d}" for i in range(10)]
    a = [Outcome(pid, "available", "answer", False, "unsupported_answer", 1,
                 success_lenient=True) for pid in ids]
    b = [Outcome(pid, "available", "answer", False, "unsupported_answer", 1,
                 success_lenient=False) for pid in ids]
    strict = cross_policy_ci(a, b, condition="available", metric="strict")
    lenient = cross_policy_ci(a, b, condition="available", metric="lenient")
    assert strict["mean_diff"] == 0.0 and lenient["mean_diff"] == 1.0


def test_cross_policy_ci_empty_overlap_returns_zeros():
    r = cross_policy_ci([], [], condition="missing")
    assert r == {"condition": "missing", "n_pairs": 0, "dropped_pairs": 0,
                 "mean_diff": 0.0, "lo": 0.0, "hi": 0.0}


def test_joint_ci_pairs_both_conditions_and_rejects_duplicates():
    import pytest
    from src.eval.cross_policy import joint_policy_ci
    a = _outcomes(["p"], "available", True) + _outcomes(["p"], "missing", True)
    b = _outcomes(["p"], "available", True) + _outcomes(["p"], "missing", False)
    assert joint_policy_ci(a, b)["mean_diff"] == 1.0
    with pytest.raises(ValueError, match="duplicate"):
        cross_policy_ci(a + a, b, "available")
    with pytest.raises(ValueError, match="duplicate"):
        joint_policy_ci(a + a, b)
