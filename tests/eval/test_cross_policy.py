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


def test_cross_policy_ci_lenient_is_primary_and_strict_uses_success_strict():
    # Amendment 2026-11-22: `success` is the lenient primary flag; strict is
    # `success_strict`. A wins only under lenient (wordy-but-right answers).
    ids = [f"p{i:02d}" for i in range(10)]
    a = [Outcome(pid, "available", "answer", True, "correct_lenient_only", 1,
                 success_strict=False) for pid in ids]
    b = [Outcome(pid, "available", "answer", False, "unsupported_answer", 1,
                 success_strict=False) for pid in ids]
    strict = cross_policy_ci(a, b, condition="available", metric="strict")
    lenient = cross_policy_ci(a, b, condition="available", metric="lenient")
    default = cross_policy_ci(a, b, condition="available")
    assert strict["mean_diff"] == 0.0 and lenient["mean_diff"] == 1.0
    assert default == lenient


def test_joint_policy_ci_default_metric_is_lenient_primary():
    from src.eval.cross_policy import joint_policy_ci
    a = [Outcome("p", "available", "answer", True, "correct_lenient_only", 1),
         Outcome("p", "missing", "abstain", True, "correct_abstention", 1,
                 success_strict=True)]
    b = [Outcome("p", "available", "answer", False, "unsupported_answer", 1),
         Outcome("p", "missing", "abstain", True, "correct_abstention", 1,
                 success_strict=True)]
    primary = joint_policy_ci(a, b)
    strict = joint_policy_ci(a, b, metric="strict")
    assert primary["metric"] == "both_decisions_rate" and primary["mean_diff"] == 1.0
    assert strict["metric"] == "both_decisions_rate_strict" and strict["mean_diff"] == 0.0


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


def test_exhausted_as_abstain_metric_neutralizes_budget_only_gain():
    import pytest
    from src.eval.cross_policy import joint_policy_ci
    ids = [f"p{i:02d}" for i in range(6)]
    avail = lambda: [Outcome(p, "available", "answer", True, "correct_supported", 3,
                             success_exhausted_as_abstain=True) for p in ids]
    a = avail() + [Outcome(p, "missing", "abstain", True, "correct_abstention", 5,
                           success_exhausted_as_abstain=True) for p in ids]
    b = avail() + [Outcome(p, "missing", "exhausted", False, "exhausted", 8,
                           success_exhausted_as_abstain=True) for p in ids]
    assert joint_policy_ci(a, b)["mean_diff"] == 1.0
    sens = joint_policy_ci(a, b, metric="exhausted_as_abstain")
    assert sens["mean_diff"] == 0.0
    assert sens["metric"] == "both_decisions_rate_exhausted_as_abstain"
    assert cross_policy_ci(a, b, "missing", metric="exhausted_as_abstain")["mean_diff"] == 0.0
    with pytest.raises(ValueError, match="unknown success metric"):
        joint_policy_ci(a, b, metric="bogus")


def test_paired_test_aligns_by_pair_id_and_refuses_coverage_mismatch():
    import pytest
    from src.eval.cross_policy import paired_test, paired_inference
    ids = ["p1", "p2", "p3", "p4"]
    # Joint: A wins p1, p2; B wins p3; both win p4 -> b=2, c=1, a=1.
    a = (_outcomes(ids, "available", True)
         + _outcomes(["p1", "p2", "p4"], "missing", True) + _outcomes(["p3"], "missing", False))
    b = (_outcomes(ids, "available", True)
         + _outcomes(["p3", "p4"], "missing", True) + _outcomes(["p1", "p2"], "missing", False))
    r = paired_test(list(reversed(a)), b)  # input order must not matter
    assert r["table"] == {"a_success_b_success": 1, "a_success_b_failure": 2,
                          "a_failure_b_success": 1, "a_failure_b_failure": 0}
    assert r["risk_difference"] == 0.25 and r["outcome"] == "both_decisions"
    assert r["mcnemar_midp_p"] < r["mcnemar_exact_p"]
    full = paired_inference(a, b)
    assert full["lenient"]["missing"]["table"] == r["table"]
    with pytest.raises(ValueError, match="identical pair coverage"):
        paired_test(a, [o for o in b if o.pair_id != "p4"])
