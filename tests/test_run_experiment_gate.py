"""Runner wiring tests for --gate-model (step 14f): validation, provenance,
threading into the harness. $0; fakes only, no network.
"""
import json

import pytest

from tests.test_run_experiment_tracking import _FakeHarness, _run


def _gate_spec(tmp_path):
    d = tmp_path / "gate_spec"
    d.mkdir(exist_ok=True)
    model = {"label": "missing", "features": ["turn_index"],
             "mean": [1.0], "sd": [1.0], "intercept": 0.0,
             "coef": {"turn_index": 1.0}, "lambda": 1.0}
    (d / "model_missing.json").write_text(json.dumps(model), encoding="utf-8")
    (d / "abstain_policy.json").write_text(json.dumps({"tau": 0.9}),
                                           encoding="utf-8")
    return d


@pytest.fixture(autouse=True)
def _untracked(monkeypatch):
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")


def _base_argv(out, gate=None, **over):
    argv = ["--split", "dev", "--pairs", "p.jsonl", "--no-interactive",
            "--model-config", "X", "--out", str(out)]
    if gate:
        argv += ["--gate-model", str(gate)]
    for k, v in over.items():
        argv += [f"--{k.replace('_', '-')}", str(v)]
    return argv


def test_gate_run_passes_gate_to_harness(tmp_path, monkeypatch):
    out = tmp_path / "out.jsonl"
    gate_spec = _gate_spec(tmp_path)
    rc = _run(tmp_path, monkeypatch,
              _base_argv(out, gate=gate_spec, policy="standard"))
    assert rc == 0
    assert _FakeHarness.calls[0]["gate"].tau == 0.9
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    assert rows[0]["run_config"]["gate_tau"] == 0.9
    assert len(rows[0]["run_config"]["gate_model_sha256"]) == 64


def test_no_gate_model_leaves_harness_gate_none_and_config_null(tmp_path, monkeypatch):
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch, _base_argv(out, policy="standard"))
    assert rc == 0
    assert "gate" not in _FakeHarness.calls[0]
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    assert rows[0]["run_config"]["gate_model_sha256"] is None
    assert rows[0]["run_config"]["gate_tau"] is None


def test_gate_run_name_carries_gate_tag(tmp_path, monkeypatch):
    out = tmp_path / "out.jsonl"
    _run(tmp_path, monkeypatch,
         _base_argv(out, gate=_gate_spec(tmp_path), policy="standard"))
    run_dirs = list((tmp_path / "runs").iterdir())
    # stem = policy_split_model_tags..., the gate tag must appear
    assert any("gatelearned" in d.name for d in run_dirs)


def test_gate_refused_with_unsupported_policies(tmp_path, monkeypatch):
    for policy in ("scratchpad", "evidence_record"):
        with pytest.raises(SystemExit, match="composites over an episode arm"):
            _run(tmp_path, monkeypatch,
                 _base_argv(tmp_path / "o.jsonl",
                            gate=_gate_spec(tmp_path), policy=policy))


def test_gate_refused_with_missing_spec(tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match="--gate-model"):
        _run(tmp_path, monkeypatch,
             _base_argv(tmp_path / "o.jsonl",
                        gate=tmp_path / "does_not_exist", policy="standard"))


def test_gate_refused_with_pilot_and_calibrate(tmp_path, monkeypatch):
    for extra in ("--pilot", "--calibrate", "--compare"):
        with pytest.raises(SystemExit, match="only valid with an episode run"):
            _run(tmp_path, monkeypatch,
                 _base_argv(tmp_path / "o.jsonl",
                            gate=_gate_spec(tmp_path), policy="standard") + [extra])


def test_gate_runs_with_confidence_and_evidence_arms(tmp_path, monkeypatch):
    for policy in ("confidence", "evidence"):
        out = tmp_path / f"out_{policy}.jsonl"
        rc = _run(tmp_path, monkeypatch,
                  _base_argv(out, gate=_gate_spec(tmp_path), policy=policy))
        assert rc == 0
        assert _FakeHarness.calls[0]["gate"].tau == 0.9
