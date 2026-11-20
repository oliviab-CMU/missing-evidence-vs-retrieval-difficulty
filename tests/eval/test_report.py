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


def test_aggregate_reports_lenient_rate():
    p = make_pair()
    outs = [classify_episode(p, "available", ep("answer", "north, Norway"))]
    agg = aggregate(outs, [p])
    assert agg["by_condition"]["available"]["success_rate"] == 0.0
    assert agg["by_condition"]["available"]["success_rate_lenient"] == 1.0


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
