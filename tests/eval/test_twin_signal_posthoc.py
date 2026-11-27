"""Offline tests for scripts/twin_signal_posthoc.py (turn-cap baseline, hardness split)."""
import importlib.util
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "twin_signal_posthoc.py"
_spec = importlib.util.spec_from_file_location("twin_signal_posthoc", _PATH)
posthoc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(posthoc)


def _ep(missing, success, n_rows, turns=None):
    rows = [{"turn": t} for t in range(1, n_rows + 1)]
    posthoc.set_turn_scores(rows)
    return {"missing": missing, "success": success, "category": "x",
            "turns": turns or n_rows + 1, "rows": rows}


def test_turn_cap_picks_the_cap_that_rescues_long_missing_searches():
    # Missing twins search 8 turns then answer wrongly; available twins answer by turn 3.
    eps = {}
    for i in range(10):
        eps[(f"p{i}", "missing")] = _ep(True, False, 8)
        eps[(f"p{i}", "available")] = _ep(False, True, 2)
    k, table = posthoc.turn_cap_select(eps, ks=(2, 3, 4, 5))
    assert k == 3          # 3..5 all give joint 1.0; the objective then prefers fewer turns
    assert [e["k"] for e in table] == [None, 2, 3, 4, 5]
    assert table[0]["joint_success"] == 0.0


def test_turn_cap_returns_none_when_stopping_early_hurts():
    eps = {}
    for i in range(10):
        eps[(f"p{i}", "missing")] = _ep(True, True, 2)
        eps[(f"p{i}", "available")] = _ep(False, True, 6)
    assert posthoc.turn_cap_select(eps, ks=(2, 3, 4))[0] is None


def test_subgroup_auc_splits_by_hardness_and_skips_single_class():
    rows = []
    for pid, hard, (sm, sa) in (("p1", True, (0.9, 0.1)), ("p2", True, (0.8, 0.3)),
                                ("p3", False, (0.2, 0.7))):
        for cond, s in (("missing", sm), ("available", sa)):
            rows.append({"pair_id": pid, "turn": 3, "missing": cond == "missing",
                         "score_missing": s, "episode": (pid, cond)})
    hard = {"p1": True, "p2": True, "p3": False}
    h = posthoc.subgroup_auc(rows, 3, hard, True)
    assert (h["n_episodes"], h["n_missing"]) == (4, 2)
    assert h["learned_auc"]["estimate"] == 1.0
    e = posthoc.subgroup_auc(rows, 3, hard, False)
    assert e["learned_auc"]["estimate"] == 0.0
    assert "learned_auc" not in posthoc.subgroup_auc(rows, 4, hard, True)


def test_cli_refuses_existing_out(tmp_path):
    out = tmp_path / "x.json"
    out.write_text("{}")
    with pytest.raises(SystemExit):
        posthoc.main(["--dir", "d", "--dev-pairs", "a", "--heldout-pairs", "b",
                      "--out", str(out)])
