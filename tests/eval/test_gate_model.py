"""Offline tests for the live abstain gate: spec loading, refusals, scoring.

$0: the real-artifact tests read committed B32 artifacts; the rest use
synthetic specs and traces. No network calls.
"""
import json

import pytest

from src.eval.gate_model import AbstainGate, GateSpecError, load_gate
from tests.eval._trace_helpers import make_turn, search_event


def _spec_dir(tmp_path, model=None, tau=0.9):
    model = model or {
        "label": "missing",
        "features": ["turn_index", "searches_so_far"],
        "mean": [1.0, 1.0], "sd": [1.0, 1.0],
        "intercept": 0.0,
        "coef": {"turn_index": 1.0, "searches_so_far": 0.0},
        "lambda": 1.0,
    }
    d = tmp_path / "cell"
    d.mkdir(exist_ok=True)
    (d / "model_missing.json").write_text(json.dumps(model), encoding="utf-8")
    (d / "abstain_policy.json").write_text(
        json.dumps({"tau": tau}), encoding="utf-8")
    return d


def test_load_gate_reads_model_and_tau(tmp_path):
    gate = load_gate(_spec_dir(tmp_path))
    assert isinstance(gate, AbstainGate)
    assert gate.tau == 0.9 and gate.features == ("turn_index", "searches_so_far")


@pytest.mark.parametrize("mutate,match", [
    ({"label": "success"}, "label"),
    ({"features": ["bogus"]}, "unknown feature"),
    ({"mean": []}, "matching"),
    ({"intercept": None}, "lacks 'intercept'"),
])
def test_load_gate_refuses_malformed_models(tmp_path, mutate, match):
    model = {
        "label": "missing", "features": ["turn_index"],
        "mean": [1.0], "sd": [1.0], "intercept": 0.0,
        "coef": {"turn_index": 1.0}, "lambda": 1.0,
    }
    model.update(mutate)
    with pytest.raises(GateSpecError, match=match):
        load_gate(_spec_dir(tmp_path, model=model))


def test_load_gate_refuses_tau_none_and_out_of_range(tmp_path):
    with pytest.raises(GateSpecError, match="tau=None"):
        load_gate(_spec_dir(tmp_path, tau=None))
    with pytest.raises(GateSpecError, match=r"\(0, 1\]"):
        load_gate(_spec_dir(tmp_path, tau=1.5))
    with pytest.raises(GateSpecError, match=r"\(0, 1\]"):
        load_gate(_spec_dir(tmp_path, tau=0.0))


def test_load_gate_refuses_missing_files(tmp_path):
    with pytest.raises(GateSpecError, match="missing"):
        load_gate(tmp_path / "nope")


def test_probability_monotone_in_turn_and_threshold_fires(tmp_path):
    gate = load_gate(_spec_dir(tmp_path, tau=0.7))
    trace = [make_turn(1, [search_event("q", ["A"])]),
             make_turn(2, [search_event("q2", ["B"])]),
             make_turn(3, [search_event("q3", ["C"])])]
    p1, p3 = gate.missing_probability(trace[:1]), gate.missing_probability(trace)
    assert 0.0 < p1 < p3 < 1.0          # positive turn coefficient
    assert not gate.should_abstain(trace[:1])
    assert gate.should_abstain(trace)   # turn_index=3 pushes past 0.7


def test_probability_refuses_empty_trace(tmp_path):
    with pytest.raises(GateSpecError):
        load_gate(_spec_dir(tmp_path)).missing_probability([])


@pytest.mark.parametrize("cell", ["deepseek_evidence", "deepseek_confidence",
                                  "glmflash_evidence", "glmflash_confidence"])
def test_real_gate_specs_load_and_score_in_range(cell):
    """The committed B32 artifacts must load and score sanely on a toy trace."""
    gate = load_gate(f"results/analysis/twin_signal_20261127/{cell}")
    assert 0.5 <= gate.tau <= 0.95
    trace = [make_turn(t, [search_event(f"q{t}", [f"T{t}"])]) for t in (1, 2, 3)]
    p = gate.missing_probability(trace)
    assert 0.0 <= p <= 1.0
