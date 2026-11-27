"""Offline tests for the twin-signal analysis (spec v2): math, rows, training."""
import dataclasses
import json

import numpy as np
import pytest

from src.eval.analysis import Run
from src.eval.metrics import Outcome
from src.eval.trajectory_features import PER_TURN_FEATURES
from src.eval.twin_signal import (FORBIDDEN_FEATURES, STAMP, TAUS, TwinSignalError,
                                  abstain_policy, auc, by_turn, category_table, cell_documents,
                                  check_cell, cross_fit_scores, episode_rows, episode_table,
                                  fit_logistic, joint_by_pair, main, pair_bootstrap,
                                  pair_concordance, pair_folds, reliability, replay_abstain,
                                  score, select_tau, train_cell)
from tests.eval._trace_helpers import (make_record, make_turn, read_event, search_event,
                                       terminal_event)
from tests.eval.test_metrics import pair as base_pair


def test_auc_hand_values():
    assert auc([0.1, 0.4, 0.35, 0.8], [0, 0, 1, 1]) == 0.75


def test_auc_ties_count_half():
    assert auc([0.5, 0.5], [0, 1]) == 0.5


def test_auc_weighted():
    # pos 0.6; neg 0.2 (weight 3) and 0.9 (weight 1): (3*1 + 1*0) / 4
    assert auc([0.6, 0.2, 0.9], [1, 0, 0], weights=[1, 3, 1]) == 0.75


def test_auc_refuses_single_class():
    with pytest.raises(TwinSignalError):
        auc([0.1, 0.2], [1, 1])


def test_fit_logistic_recovers_direction():
    X = np.array([[-2.0], [-1.0], [1.0], [2.0]])
    beta = fit_logistic(X, np.array([0, 0, 1, 1.0]), np.ones(4), lam=0.1)
    assert beta[1] > 0
    p = 1 / (1 + np.exp(-(beta[0] + X[:, 0] * beta[1])))
    assert list(np.argsort(p)) == [0, 1, 2, 3]


def test_pair_folds_keep_pairs_together_and_are_deterministic():
    ids = [f"p{i:03d}" for i in range(12) for _ in (0, 1)]
    a, b = pair_folds(ids, k=5, seed=0), pair_folds(ids, k=5, seed=0)
    assert a == b and set(a) == set(ids) and set(a.values()) == set(range(5))


def _outcome(success=True, category="correct_supported"):
    return Outcome("p1", "available", "answer", success, category, 3, success_strict=success)


def test_episode_rows_are_precommit_and_leak_free():
    trace = [make_turn(1, [search_event("q", ["A"])]),
             make_turn(2, [read_event(0)], read_grace=True),
             make_turn(3, [terminal_event("answer", answer="A")])]
    rows = episode_rows(make_record("p1", "missing", trace), _outcome(False, "unsupported_answer"))
    assert [r["turn"] for r in rows] == [1, 2]
    assert [r["last"] for r in rows] == [False, True]
    for r in rows:
        assert tuple(r["features"]) == PER_TURN_FEATURES
        assert not FORBIDDEN_FEATURES & set(r["features"])
        assert r["missing"] is True and r["success"] is False
        assert r["category"] == "unsupported_answer" and r["episode"] == ("p1", "missing")


def _synthetic_rows(n_pairs=20):
    """Missing twins never read; available twins read from turn 2. Confidence constant."""
    rows = []
    for i in range(n_pairs):
        for cond in ("missing", "available"):
            for t in (1, 2, 3):
                feats = {k: 0 for k in PER_TURN_FEATURES}
                feats.update(turn_index=t, searches_so_far=t + (i % 3),
                             reads_so_far=0 if cond == "missing" else t - 1 + (i % 2))
                rows.append({"features": feats, "pair_id": f"p{i:03d}",
                             "episode": (f"p{i:03d}", cond), "missing": cond == "missing",
                             "success": cond == "available", "success_strict": False,
                             "category": "x", "turn": t, "last": t == 3})
    return rows


def test_train_cell_learns_the_signal_and_drops_constants():
    model = train_cell(_synthetic_rows(), label="missing", seed=0)
    assert "last_confidence" in model["dropped_constant"]
    assert "last_confidence" not in model["features"]
    assert model["coef"]["reads_so_far"] < 0
    assert max(v for v in model["cv_auc"].values() if v is not None) >= 0.85
    assert model["exploratory"] is True
    s = score(model, _synthetic_rows())
    assert s.shape == (120,) and ((s > 0) & (s < 1)).all()


def test_train_cell_refuses_single_class():
    rows = [r for r in _synthetic_rows() if r["missing"]]
    with pytest.raises(TwinSignalError):
        train_cell(rows, label="missing")


# --- Task 3: evaluation tables, provenance refusals, reliability, CLI ---------------

BASE_CFG = {"model": "m", "policy": "confidence", "evidence_patience": 2,
            "confidence_threshold": 0.5, "max_turns": 15, "code_sha256": "abc"}


def _run(split, pair_ids, records=None, **over):
    cfg = {**BASE_CFG, "split": split, **over}
    return Run("f.jsonl", "sha", cfg, records or [{"pair_id": p} for p in pair_ids])


def test_check_cell_accepts_matching_dev_and_heldout():
    check_cell(_run("dev", ["p1"]), _run("heldout", ["p2"]))


@pytest.mark.parametrize("train,ev", [
    (_run("dev", ["p1"]), _run("heldout", ["p2"], policy="evidence")),
    (_run("dev", ["p1"]), _run("heldout", ["p2"], confidence_threshold=0.3)),
    (_run("dev", ["p1"]), _run("heldout", ["p2"], code_sha256="other")),
    (_run("heldout", ["p1"]), _run("heldout", ["p2"])),
    (_run("dev", ["p1"]), _run("dev", ["p2"])),
    (_run("dev", ["p1", "p2"]), _run("heldout", ["p2"])),
])
def test_check_cell_refusals(train, ev):
    with pytest.raises(TwinSignalError):
        check_cell(train, ev)


def _scored(pairs):
    """pairs: {pair_id: (missing_score, available_score)} at turn 1, both last."""
    rows = []
    for pid, (m, a) in pairs.items():
        for cond, s in (("missing", m), ("available", a)):
            rows.append({"pair_id": pid, "episode": (pid, cond), "missing": cond == "missing",
                         "success": cond == "available", "success_strict": False,
                         "category": "correct_abstention" if cond == "missing" else "correct_supported",
                         "turn": 1, "last": True, "score_missing": s, "base_missing": 0.5})
    return rows


def test_pair_bootstrap_is_deterministic_and_counts_reps():
    rows = _scored({f"p{i}": (0.6 + i / 100, 0.4) for i in range(10)})
    stat = lambda s: auc([r["score_missing"] for r in s], [r["missing"] for r in s])
    a = pair_bootstrap(rows, stat, reps=200, seed=0)
    assert a == pair_bootstrap(rows, stat, reps=200, seed=0)
    assert a["reps_used"] + a["reps_skipped"] == 200 and a["estimate"] == 1.0


def test_pair_bootstrap_skips_single_class_resamples():
    rows = [r for r in _scored({"pA": (0.9, 0.1)}) if r["missing"]] + \
           [r for r in _scored({"pB": (0.9, 0.1)}) if not r["missing"]]
    stat = lambda s: auc([r["score_missing"] for r in s], [r["missing"] for r in s])
    out = pair_bootstrap(rows, stat, reps=100, seed=0)
    assert out["reps_skipped"] > 0 and out["reps_used"] + out["reps_skipped"] == 100


def test_pair_concordance_counts_ties_half():
    out = pair_concordance(_scored({"pA": (0.9, 0.1), "pB": (0.3, 0.3)}), "score_missing")
    last = next(e for e in out if e["turn"] == "last")
    assert last["n_pairs"] == 2 and last["concordance"]["estimate"] == 0.75


def test_by_turn_reports_n_and_skips_single_class_views():
    rows = _scored({"pA": (0.9, 0.1), "pB": (0.8, 0.2)})
    out = by_turn(rows, "missing", "score_missing", "base_missing")
    t1 = next(e for e in out if e["turn"] == "1")
    assert (t1["n_episodes"], t1["n_positive"], t1["n_negative"]) == (4, 2, 2)
    assert t1["learned_auc"]["estimate"] == 1.0 and t1["baseline_auc"]["estimate"] == 0.5
    assert t1["delta_auc"]["estimate"] == 0.5
    t2 = next(e for e in out if e["turn"] == "2")
    assert t2["n_episodes"] == 0 and "learned_auc" not in t2


def test_category_table_groups_by_condition_and_category():
    out = category_table(_scored({"pA": (0.9, 0.1), "pB": (0.7, 0.3)}), "score_missing")
    miss = next(e for e in out if e["condition"] == "missing")
    assert miss["category"] == "correct_abstention" and miss["n"] == 2
    assert miss["mean_score"] == pytest.approx(0.8)


def _conf_record(condition, answer, conf):
    trace = [make_turn(1, [search_event("q", ["Norway"])], confidence=0.5),
             make_turn(2, [terminal_event("answer", answer=answer)], confidence=conf)]
    return {"pair_id": "p001", "condition": condition, "policy": "confidence",
            "result": {"action": "answer", "answer": answer, "reason": None, "turns": 2,
                       "trace": trace}}


def test_reliability_bins_include_the_commit_confidence():
    recs = [_conf_record("available", "north", 0.95), _conf_record("missing", "north", 0.1)]
    out = reliability(_run("heldout", [], records=recs), [base_pair()])
    assert out["exploratory"] is True
    top = out["bins"]["all"][-1]
    bottom = out["bins"]["all"][0]
    assert (top["n"], top["successes"]) == (1, 1)
    assert (bottom["n"], bottom["successes"]) == (1, 0)
    assert out["bins"]["available"][-1]["n"] == 1 and out["bins"]["missing"][0]["n"] == 1


def test_reliability_puts_confidence_one_in_the_top_bin():
    out = reliability(_run("heldout", [], records=[_conf_record("available", "north", 1.0)]),
                      [base_pair()])
    assert out["bins"]["all"][-1]["n"] == 1


def test_reliability_refuses_other_policies():
    recs = [_conf_record("available", "north", 0.95)]
    with pytest.raises(TwinSignalError):
        reliability(_run("heldout", [], records=recs, policy="evidence"), [base_pair()])


def test_cli_refuses_existing_out(tmp_path):
    with pytest.raises(SystemExit, match="exists"):
        main(["cell", "--train", "x", "--train-pairs", "x", "--eval", "x",
              "--eval-pairs", "x", "--out", str(tmp_path)])


def test_cli_reliability_refuses_existing_out(tmp_path):
    out = tmp_path / "r.json"
    out.write_text("{}")
    with pytest.raises(SystemExit, match="exists"):
        main(["reliability", "--results", "x", "--pairs", "x", "--out", str(out)])


def _synthetic_episode(pid, condition, i):
    """Available twins read and answer correctly; missing twins search without reading
    and abstain, except every third one, which answers (a failure)."""
    n_search = 2 + i % 3
    trace = [make_turn(t, [search_event(f"q{pid}{t}", [f"T{t}", f"U{i}"])])
             for t in range(1, n_search + 1)]
    if condition == "available":
        trace.insert(1, make_turn(2, [read_event(0)], read_grace=True))
        for t, e in enumerate(trace, start=1):
            e["turn"] = t
        action, answer = "answer", "north" if i % 4 else "wrong"
    else:
        action, answer = ("answer", "north") if i % 3 == 0 else ("abstain", None)
    term = (terminal_event(action, answer=answer) if action == "answer"
            else terminal_event("abstain", reason="missing"))
    trace.append(make_turn(len(trace) + 1, [term]))
    return {"pair_id": pid, "condition": condition, "policy": "standard",
            "result": {"action": action, "answer": answer, "reason": None,
                       "turns": len(trace), "trace": trace}}


def _synthetic_run(split, prefix, n=16):
    pairs = [dataclasses.replace(base_pair(), pair_id=f"{prefix}{i:03d}", split=split)
             for i in range(n)]
    recs = [_synthetic_episode(p.pair_id, c, i) for i, p in enumerate(pairs)
            for c in ("available", "missing")]
    return _run(split, [], records=recs, policy="standard"), pairs


def test_cell_documents_end_to_end_on_synthetic_runs():
    train, tp = _synthetic_run("dev", "d")
    ev, ep = _synthetic_run("heldout", "h")
    docs = cell_documents(train, tp, ev, ep)
    assert set(docs) == {"provenance.json", "model_missing.json", "model_success.json",
                         "heldout_by_turn.json", "q3_by_turn.json", "concordance.json",
                         "categories.json", "abstain_policy.json"}
    for doc in docs.values():
        assert doc["exploratory"] is True and doc["scope"] == STAMP["scope"]
        json.dumps(doc)                                   # serialisable as written
    prov = docs["provenance.json"]
    assert prov["baseline_feature"] == "reads_so_far"
    assert prov["baseline_direction"]["missing"] == -1    # more reads -> less likely missing
    assert prov["train"]["n_episodes"] == 32 and prov["eval"]["config"]["split"] == "heldout"
    t2 = next(e for e in docs["heldout_by_turn.json"]["turns"] if e["turn"] == "2")
    assert t2["learned_auc"]["estimate"] > 0.9            # the read at turn 2 separates twins
    cats = {(e["condition"], e["category"]) for e in docs["categories.json"]["table"]}
    assert ("missing", "correct_abstention") in cats and ("missing", "unsupported_answer") in cats
    q4 = docs["abstain_policy.json"]
    assert q4["exploratory"] is True and len(q4["dev_table"]) == len(TAUS) + 1
    assert q4["heldout"]["comparison"]["n_pairs"] == 16


def test_cell_documents_refuses_policy_without_baseline():
    train, tp = _synthetic_run("dev", "d")
    ev, ep = _synthetic_run("heldout", "h")
    train.config["policy"] = ev.config["policy"] = "scratchpad"
    with pytest.raises(TwinSignalError, match="baseline"):
        cell_documents(train, tp, ev, ep)


# --- Task 4: learned abstain-stopping policy, exact offline replay ----------------


def _ep(missing, success, scores, turns=None, category="x"):
    rows = [{"turn": i + 1, "score_missing": s} for i, s in enumerate(scores)]
    return {"missing": missing, "success": success, "category": category,
            "turns": turns or len(scores) + 1, "rows": rows}


def test_replay_fires_first_turn_over_tau():
    eps = {("p1", "missing"): _ep(True, False, [0.2, 0.9, 0.95]),
           ("p1", "available"): _ep(False, True, [0.85]),
           ("p2", "available"): _ep(False, True, [0.1, 0.2])}
    out = replay_abstain(eps, 0.8)
    assert out[("p1", "missing")] == {"success": True, "category": "correct_abstention",
                                      "turns": 2, "fired": True}
    assert out[("p1", "available")]["success"] is False
    assert out[("p1", "available")]["category"] == "policy_abstention"
    assert out[("p2", "available")]["fired"] is False
    assert out[("p2", "available")]["success"] is True


def test_replay_none_is_the_logged_policy():
    eps = {("p1", "missing"): _ep(True, False, [0.99])}
    assert replay_abstain(eps, None)[("p1", "missing")]["success"] is False


def test_replay_never_fires_on_an_episode_without_rows():
    eps = {("p1", "missing"): _ep(True, False, [], turns=1)}
    out = replay_abstain(eps, 0.5)[("p1", "missing")]
    assert out["fired"] is False and out["success"] is False and out["turns"] == 1


def test_joint_needs_both_twins():
    res = {("p1", "missing"): {"success": True}, ("p1", "available"): {"success": False},
           ("p2", "missing"): {"success": True}, ("p2", "available"): {"success": True}}
    assert joint_by_pair(res) == [("p1", False), ("p2", True)]


def test_joint_refuses_incomplete_twins():
    with pytest.raises(TwinSignalError):
        joint_by_pair({("p1", "missing"): {"success": True}})


def test_select_tau_picks_a_helpful_threshold():
    # missing twins answer wrongly in the log but score high; available twins score low.
    eps = {}
    for i in range(10):
        eps[(f"p{i}", "missing")] = _ep(True, False, [0.3, 0.92])
        eps[(f"p{i}", "available")] = _ep(False, True, [0.2, 0.4])
    tau, table = select_tau(eps)
    assert tau == 0.9 and len(table) == 7      # 6 taus + None; ties -> highest tau


def test_select_tau_returns_none_when_firing_hurts():
    eps = {}
    for i in range(10):
        eps[(f"p{i}", "missing")] = _ep(True, True, [0.1])
        eps[(f"p{i}", "available")] = _ep(False, True, [0.99])
    assert select_tau(eps)[0] is None


def test_cross_fit_scores_are_out_of_fold_and_deterministic():
    rows = _synthetic_rows()
    a = cross_fit_scores(rows, "missing", lam=1.0, seed=0)
    assert a.shape == (len(rows),) and not np.isnan(a).any()
    assert np.array_equal(a, cross_fit_scores(rows, "missing", lam=1.0, seed=0))


def test_cross_fit_scores_differ_from_in_sample_fit():
    rows = _synthetic_rows()
    model = train_cell(rows, "missing")
    oof = cross_fit_scores(rows, "missing", lam=model["lambda"])
    assert not np.allclose(oof, score(model, rows))


def test_episode_table_shares_row_objects():
    run, pairs = _synthetic_run("dev", "d", n=4)
    rows, eps = episode_table(run, pairs)
    assert len(eps) == 8 and sum(len(e["rows"]) for e in eps.values()) == len(rows)
    rows[0]["score_missing"] = 0.123
    assert any(r.get("score_missing") == 0.123 for e in eps.values() for r in e["rows"])


def _policy_eps(prefix, n=12):
    """Missing twins answer wrongly but score high from turn 2; available twins succeed
    and score low. A learned early abstention should rescue every missing twin."""
    eps = {}
    for i in range(n):
        eps[(f"{prefix}{i:02d}", "missing")] = _ep(True, False, [0.3, 0.97, 0.99],
                                                   category="unsupported_answer")
        eps[(f"{prefix}{i:02d}", "available")] = _ep(False, True, [0.1, 0.2, 0.3],
                                                     category="correct_supported")
    return eps


def test_abstain_policy_scores_heldout_with_the_frozen_tau(monkeypatch):
    import src.eval.twin_signal as ts
    dev_eps, ho_eps = _policy_eps("d"), _policy_eps("h")
    dev_rows = [r for e in dev_eps.values() for r in e["rows"]]
    # Scores are fixed by the fixtures; isolate the selection/replay logic.
    monkeypatch.setattr(ts, "cross_fit_scores",
                        lambda rows, label, lam, seed=0: np.array([r["score_missing"] for r in rows]))
    monkeypatch.setattr(ts, "score", lambda model, rows: np.array([r["score_missing"] for r in rows]))
    out = abstain_policy(dev_rows, dev_eps, ho_eps, {"lambda": 1.0})
    assert out["tau"] == 0.95 and out["exploratory"] is True
    ho = out["heldout"]
    assert ho["logged_joint"]["successes"] == 0 and ho["policy_joint"]["successes"] == 12
    assert (ho["fired"], ho["rescued"], ho["lost"]) == (12, 12, 0)
    assert ho["mean_turns_saved"] == pytest.approx(1.0)    # 12 missing save 2 turns / 24 eps
    assert ho["comparison"]["risk_difference"] == pytest.approx(1.0)


def test_abstain_policy_with_no_tau_equals_the_logged_run(monkeypatch):
    import src.eval.twin_signal as ts
    eps = {}
    for i in range(10):
        eps[(f"p{i}", "missing")] = _ep(True, True, [0.1])
        eps[(f"p{i}", "available")] = _ep(False, True, [0.99])
    rows = [r for e in eps.values() for r in e["rows"]]
    monkeypatch.setattr(ts, "cross_fit_scores",
                        lambda rows, label, lam, seed=0: np.array([r["score_missing"] for r in rows]))
    monkeypatch.setattr(ts, "score", lambda model, rows: np.array([r["score_missing"] for r in rows]))
    out = abstain_policy(rows, eps, eps, {"lambda": 1.0})
    assert out["tau"] is None and "adds nothing" in out["note"]
    assert out["heldout"]["policy_joint"] == out["heldout"]["logged_joint"]
    assert out["heldout"]["fired"] == 0
