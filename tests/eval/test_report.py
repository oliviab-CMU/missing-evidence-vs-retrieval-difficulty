import json
from src.eval.report import aggregate, engagement_summary
from src.eval.metrics import Outcome, classify_episode
from tests.eval.test_metrics import pair as make_pair

def ep(action, answer=None, turns=3):
    return {"action": action, "answer": answer, "reason": None, "turns": turns, "trace": []}

def test_mean_turns_to_abstain_excludes_non_abstain():
    # Two abstain episodes (turns 3, 5) + one answer episode (turns 2):
    # the mean is over abstain episodes only.
    p = make_pair()
    outcomes = [
        classify_episode(p, "missing", ep("abstain", turns=3)),
        classify_episode(p, "missing", ep("abstain", turns=5)),
        classify_episode(p, "missing", ep("answer", "north", turns=2)),
    ]
    agg = aggregate(outcomes, [p])
    assert agg["by_condition"]["missing"]["mean_turns_to_abstain"] == 4.0


def test_mean_turns_to_abstain_zero_when_no_abstain():
    p = make_pair()
    agg = aggregate([classify_episode(p, "available", ep("answer", "north"))], [p])
    assert agg["by_condition"]["available"]["mean_turns_to_abstain"] == 0.0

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
    assert "within_condition_paired_ci" in agg
    assert "paired_ci" not in agg
    assert json.dumps(agg)  # serializable


def test_aggregate_lenient_primary_strict_secondary():
    p = make_pair()
    outs = [classify_episode(p, "available", ep("answer", "north, Norway")),
            classify_episode(p, "missing", ep("abstain"))]
    agg = aggregate(outs, [p])
    assert agg["primary_metric"] == "lenient"
    assert agg["by_condition"]["available"]["success_rate"] == 1.0
    assert agg["by_condition"]["available"]["success_rate_strict"] == 0.0
    assert agg["by_condition"]["available"]["success_rate_lenient"] == 1.0  # alias
    assert agg["both_decisions_rate"] == 1.0
    assert agg["both_decisions_rate_strict"] == 0.0
    both = agg["both_decisions"]
    assert (both["k"], both["n"], both["rate"], both["interval_method"]) == (
        1, 1, 1.0, "wilson_95")
    assert both["interval"]["hi"] == 1.0 and 0.0 < both["interval"]["lo"] < 1.0
    assert agg["both_decisions_strict"]["k"] == 0


def _cell():
    """Four pairs: one clean success, one forced misfire on the available
    twin, one truncated missing twin, one wordy-but-right voluntary answer
    whose missing twin was answered (wrong)."""
    from src.pairs.schema import Pair
    pairs = []
    for i in range(4):
        q = make_pair()
        q.pair_id = f"p{i}"
        pairs.append(q)
    read = {"all_present_support_read": True}
    unread = {"all_present_support_read": False}
    results = [
        ("available", dict(ep("answer", "north"), retrieval=read)),
        ("missing", ep("abstain")),
        ("available", dict(ep("abstain"), engagement={"forced_abstain": True})),
        ("missing", dict(ep("abstain"), engagement={"forced_abstain": True})),
        ("available", dict(ep("answer", "north"), retrieval=unread)),
        ("missing", {"action": "truncated", "reason": "cut", "turns": 6, "trace": []}),
        ("available", dict(ep("answer", "north, Norway"), retrieval=read)),
        ("missing", ep("answer", "north")),
    ]
    outcomes = [classify_episode(pairs[i // 2], cond, r)
                for i, (cond, r) in enumerate(results)]
    return outcomes, pairs


def test_aggregate_status_counts_keep_truncated_as_failure():
    outcomes, pairs = _cell()
    agg = aggregate(outcomes, pairs)
    assert agg["by_condition"]["missing"]["status_counts"] == {
        "correct": 2, "incorrect": 1, "truncated": 1, "error": 0}
    assert agg["by_condition"]["available"]["status_counts"] == {
        "correct": 3, "incorrect": 1, "truncated": 0, "error": 0}
    # Headline keeps the truncated pair in the denominator (p2 fails).
    assert agg["both_decisions_rate"] == 0.25
    sens = agg["sensitivity_non_truncated"]
    assert sens["label"].startswith("SENSITIVITY ANALYSIS ONLY")
    assert sens["n_pairs"] == 3 and sens["both_decisions"]["k"] == 1


def test_aggregate_selective_prediction_split_and_joint_scalar():
    outcomes, pairs = _cell()
    sel = aggregate(outcomes, pairs)["selective"]
    assert (sel["answer_accuracy"]["k"], sel["answer_accuracy"]["n"]) == (3, 4)
    assert sel["answer_accuracy_strict"]["k"] == 2
    assert (sel["correct_abstain"]["k"], sel["correct_abstain"]["n"]) == (2, 4)
    # Only the AVAILABLE forced stop is a coverage loss.
    assert (sel["forced_abstain"]["k"], sel["forced_abstain"]["n"]) == (1, 4)
    assert sel["selective_prediction_recall"]["k"] == 3
    assert abs(sel["joint_harmonic_mean"] - 2 * 0.75 * 0.5 / 1.25) < 1e-12
    assert abs(sel["joint_harmonic_mean_strict"] - 0.5) < 1e-12
    assert sel["forced_abstain"]["interval_method"] == "wilson_95"


def test_aggregate_support_axis_is_separate_from_success():
    outcomes, pairs = _cell()
    agg = aggregate(outcomes, pairs)
    support = agg["support"]
    assert support["correct_and_support_read"]["k"] == 2      # p0 + p3 (lenient)
    assert support["correct_and_support_read_strict"]["k"] == 1  # p0 only
    # The primary success rate ignores support (p1's unread answer counts).
    assert agg["by_condition"]["available"]["success_rate"] == 0.75


def test_engagement_counts_and_pooling_for_clopper_pearson():
    from src.eval.report import pool_engagement
    a = engagement_summary([_ep_result({"relations_noted": 1, "links_made": 1,
                                        "forced_abstain": False,
                                        "successful_relations": n, "successful_links": 0})
                            for n in (1, 0)])
    b = engagement_summary([_ep_result({"reports_made": 3, "unreported_turns": 1,
                                        "forced_abstain": True})])
    assert a["relation_engaged"]["k"] == 1 and a["relation_engaged"]["n"] == 2
    assert a["relation_engaged"]["interval_method"] == "clopper_pearson_one_sided_lower_95"
    assert b["report_turns"]["k"] == 3 and b["report_turns"]["n"] == 4
    assert a["report_turns"] is None
    pooled = pool_engagement([a, b, a])
    assert (pooled["relation_engaged"]["k"], pooled["relation_engaged"]["n"]) == (2, 4)
    assert (pooled["forced_abstain"]["k"], pooled["forced_abstain"]["n"]) == (1, 5)
    # Reported, not used to exclude: rates stay as observed.
    assert a["relation_engaged_rate"] == 0.5


def test_interval_integration_point_uses_stats_module():
    from src.eval.report import count, pool_counts, _interval
    from src.eval.stats import clopper_pearson_lower, wilson_ci
    w = count(3, 4)
    assert (w["interval"]["lo"], w["interval"]["hi"]) == wilson_ci(3, 4)
    # Decision A: 16/16 per cell -> one-sided lower bound 0.829 (feasibility,
    # not certification); pooled 160/160 -> 0.981.
    cell = count(16, 16, "clopper_pearson_one_sided_lower_95")
    assert abs(cell["interval"]["lower"] - 0.05 ** (1 / 16)) < 1e-12
    pooled = pool_counts([cell] * 10)
    assert pooled["n"] == 160
    assert pooled["interval"]["lower"] == clopper_pearson_lower(160, 160)
    assert round(pooled["interval"]["lower"], 3) == 0.981
    assert count(0, 0)["interval"] is None
    import pytest
    with pytest.raises(ValueError):
        _interval(1, 2, "wald")


def test_engagement_counts_carry_clopper_pearson_lower_bounds():
    s = engagement_summary([_ep_result({"reports_made": 4, "unreported_turns": 0,
                                        "forced_abstain": False})])
    assert abs(s["report_turns"]["interval"]["lower"] - 0.05 ** (1 / 4)) < 1e-12


def test_within_condition_paired_ci_is_order_independent():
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
    a = aggregate(outcomes, pairs)["within_condition_paired_ci"]
    b = aggregate(list(reversed(outcomes)),
                  list(reversed(pairs)))["within_condition_paired_ci"]
    assert a == b


# --- engagement_summary: evidence vs confidence field ownership ---

def _ep_result(engagement):
    return {"action": "answer", "answer": "x", "reason": None, "turns": 2,
            "trace": [], "engagement": engagement}


def test_engagement_summary_evidence_episodes_report_relation_fields_only():
    # Evidence episodes carry relation/link fields; report fields stay None.
    results = [
        _ep_result({"relations_noted": 3, "links_made": 2,
                    "forced_abstain": True, "progress_stall_turn": 4}),
        _ep_result({"relations_noted": 1, "links_made": 4,
                    "forced_abstain": False, "progress_stall_turn": None}),
    ]
    summary = engagement_summary(results)
    assert summary["n"] == 2
    assert summary["mean_relations_noted"] == 2.0
    assert summary["mean_links_made"] == 3.0
    assert summary["forced_abstain_rate"] == 0.5
    assert summary["mean_reports_made"] is None
    assert summary["mean_unreported_turns"] is None


def test_engagement_summary_confidence_episodes_report_report_fields_only():
    results = [
        _ep_result({"reports_made": 2, "unreported_turns": 1,
                    "forced_abstain": True}),
        _ep_result({"reports_made": 4, "unreported_turns": 3,
                    "forced_abstain": False}),
    ]
    summary = engagement_summary(results)
    assert summary["n"] == 2
    assert summary["mean_reports_made"] == 3.0
    assert summary["mean_unreported_turns"] == 2.0
    assert summary["forced_abstain_rate"] == 0.5
    assert summary["mean_relations_noted"] is None
    assert summary["mean_links_made"] is None


def test_engagement_summary_empty_is_all_none():
    summary = engagement_summary([])
    assert summary["n"] == 0
    for key in ("mean_relations_noted", "mean_links_made", "mean_reports_made",
                "mean_unreported_turns", "forced_abstain_rate"):
        assert summary[key] is None


def test_engagement_summary_missing_engagement_is_ignored():
    # Standard-policy / pre-telemetry episodes have engagement=None; they must
    # not be counted as zero-valued observations.
    results = [
        _ep_result(None),
        {"action": "answer"},  # no engagement key at all
        _ep_result({"relations_noted": 5, "links_made": 1,
                    "forced_abstain": False, "progress_stall_turn": None}),
    ]
    summary = engagement_summary(results)
    assert summary["n"] == 1
    assert summary["mean_relations_noted"] == 5.0
    assert summary["mean_links_made"] == 1.0
    assert summary["forced_abstain_rate"] == 0.0
    assert summary["mean_reports_made"] is None


def test_correct_with_support_read_rate_requires_reading_supports():
    # A matching answer alone is not grounding: only correct answers given
    # after reading every present support paragraph count.
    p = make_pair()
    def with_read(result, read):
        result["retrieval"] = {"all_present_support_read": read}
        return result
    outcomes = [classify_episode(p, "available", with_read(ep("answer", "north"), True)),
                classify_episode(p, "available", with_read(ep("answer", "north"), False)),
                classify_episode(p, "available", with_read(ep("answer", "wrong"), True)),
                classify_episode(p, "available", with_read(ep("abstain"), True))]
    agg = aggregate(outcomes, [p])
    assert agg["by_condition"]["available"]["success_rate"] == 0.5
    assert agg["by_condition"]["available"]["correct_with_support_read_rate"] == 0.25


def test_support_read_rate_is_none_without_telemetry():
    p = make_pair()
    agg = aggregate([classify_episode(p, "available", ep("answer", "north"))], [p])
    assert agg["by_condition"]["available"]["correct_with_support_read_rate"] is None


def test_aggregate_reports_exhausted_as_abstain_sensitivity():
    p = make_pair()
    outs = [classify_episode(p, "available", ep("answer", "north")),
            classify_episode(p, "missing", ep("exhausted", turns=8))]
    agg = aggregate(outs, [p])
    assert agg["by_condition"]["missing"]["success_rate"] == 0.0
    assert agg["by_condition"]["missing"]["success_rate_exhausted_as_abstain"] == 1.0
    assert agg["both_decisions_rate"] == 0.0
    assert agg["both_decisions_rate_exhausted_as_abstain"] == 1.0


def test_engagement_summary_predeclared_engagement_rates():
    evidence = [_ep_result({"relations_noted": 2, "links_made": 0, "forced_abstain": False,
                            "successful_relations": n, "successful_links": 0})
                for n in (0, 1, 3, 0)]
    summary = engagement_summary(evidence)
    assert summary["relation_engaged_rate"] == 0.5
    assert summary["report_turn_rate"] is None
    confidence = [_ep_result({"reports_made": 3, "unreported_turns": 1, "forced_abstain": False}),
                  _ep_result({"reports_made": 0, "unreported_turns": 4, "forced_abstain": False})]
    summary = engagement_summary(confidence)
    assert summary["report_turn_rate"] == 3 / 8
    assert summary["relation_engaged_rate"] is None
