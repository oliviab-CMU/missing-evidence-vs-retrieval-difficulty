"""Offline tests for the twin-signal analysis (spec v2): math, rows, training."""
import numpy as np
import pytest

from src.eval.metrics import Outcome
from src.eval.trajectory_features import PER_TURN_FEATURES
from src.eval.twin_signal import (FORBIDDEN_FEATURES, TwinSignalError, auc, episode_rows,
                                  fit_logistic, pair_folds, score, train_cell)
from tests.eval._trace_helpers import (make_record, make_turn, read_event, search_event,
                                       terminal_event)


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
