"""--resume for episode runs (main, --pilot, --calibrate) and --full-context.

Offline: fake harness/client, no network, no wandb.
"""
import json
import threading
import time

import pytest

from tests.test_run_experiment_tracking import (_ENV, _FakeClient, _FakeHarness,
                                                _SpyTracker, _assert_no_tracking,
                                                _pair, _write_default_pairs)

ENV_UNTRACKED = dict(_ENV, ALLOW_UNTRACKED="1")


class _Harness(_FakeHarness):
    """Counts episodes; can die (KeyboardInterrupt) or error on chosen ids."""
    ran = []
    die_after = None          # raise KeyboardInterrupt once this many ran
    error_ids = set()         # episode ids that crash (-> infrastructure error)
    lock = threading.Lock()

    def run_episode(self, twin):
        with _Harness.lock:
            if _Harness.die_after is not None and len(_Harness.ran) >= _Harness.die_after:
                raise KeyboardInterrupt
            _Harness.ran.append(self.episode_id)
        if self.episode_id in _Harness.error_ids:
            raise RuntimeError("503 from provider")
        return dict(super().run_episode(twin), answer=twin.answer)


def _reset(die_after=None, error_ids=()):
    _Harness.ran, _Harness.die_after = [], die_after
    _Harness.error_ids = set(error_ids)
    _FakeHarness.calls, _FakeHarness.fail_after = [], None


def _rows(path):
    return [json.loads(l) for l in path.read_text().splitlines()]


def _keys(rows):
    return sorted((r["pair_id"], r["condition"]) for r in rows)


def _setup(monkeypatch, tmp_path, pairs):
    from src import run_experiment as rx
    monkeypatch.setattr(rx, "load_pairs", lambda p: pairs)
    monkeypatch.setattr(rx, "Harness", _Harness)
    monkeypatch.setattr(rx, "LLMClient", _FakeClient)
    monkeypatch.chdir(tmp_path)
    return rx


# --- run_episodes ------------------------------------------------------------

def test_run_episodes_skips_resumed_rows_and_returns_all_in_order(tmp_path):
    from src import run_experiment as rx
    from src.tracking.wandb_tracker import NullTracker
    pairs = [_pair(f"p{i}") for i in range(3)]
    out = tmp_path / "r.jsonl"
    original = rx.Harness
    rx.Harness = _Harness
    try:
        _reset(die_after=3)
        with pytest.raises(KeyboardInterrupt):
            rx.run_episodes(pairs, _FakeClient(None), "standard", "m", 0, out,
                            NullTracker(), "r", run_config={"k": 1})
        first = _rows(out)
        assert len(first) == 3
        _reset()
        outcomes, results = rx.run_episodes(
            pairs, _FakeClient(None), "standard", "m", 0, out, NullTracker(), "r",
            run_config={"k": 1}, resume_rows=first)
    finally:
        rx.Harness = original
    assert len(_Harness.ran) == 3  # only the 3 unfinished episodes ran
    assert _keys(_rows(out)) == _keys([{"pair_id": p.pair_id, "condition": c}
                                      for p in pairs for c in ("available", "missing")])
    assert [(o.pair_id, o.condition) for o in outcomes] == \
           [(p.pair_id, c) for p in pairs for c in ("available", "missing")]
    assert len(results) == 6


def test_parallel_interrupt_keeps_episodes_that_finished_out_of_order(tmp_path):
    # The head-of-line episode is slow; with 4 workers the others finish
    # first. Ctrl-C while waiting on it must not drop those paid episodes.
    from src import run_experiment as rx
    from src.tracking.wandb_tracker import NullTracker

    class SlowHead(_FakeHarness):
        def run_episode(self, twin):
            if self.episode_id == "p0_available":
                time.sleep(0.2)
            return super().run_episode(twin)

    class Interrupting(NullTracker):
        def log_episode(self, *a):
            raise KeyboardInterrupt  # after the first in-order row

    original = rx.Harness
    rx.Harness = SlowHead
    _reset()
    try:
        with pytest.raises(KeyboardInterrupt):
            rx.run_episodes([_pair("p0"), _pair("p1")], _FakeClient(None), "standard",
                            "m", 0, tmp_path / "r.jsonl", Interrupting(), "r",
                            workers=4)
    finally:
        rx.Harness = original
    assert len(_rows(tmp_path / "r.jsonl")) == 4  # every started episode kept


# --- --pilot -----------------------------------------------------------------

def _pilot(rx, *extra):
    return rx.main_parsed(["--pilot", "--n", "3", "--split", "dev", "--policy",
                           "evidence", "--model-config", "X", "--no-interactive",
                           *extra], env=_ENV)


def test_pilot_resume_finishes_without_rerunning_done_episodes(monkeypatch, tmp_path, capsys):
    _write_default_pairs(tmp_path)
    rx = _setup(monkeypatch, tmp_path, [_pair(f"p{i}") for i in range(3)])
    _assert_no_tracking(monkeypatch)
    _reset(die_after=4)
    with pytest.raises(KeyboardInterrupt):
        _pilot(rx)
    [out] = list((tmp_path / "results" / "pilot").glob("*.jsonl"))
    assert len(_rows(out)) == 4
    assert f"--resume {out.relative_to(tmp_path)}" in capsys.readouterr().err

    _reset()
    assert _pilot(rx, "--resume", str(out)) == 0
    assert len(_Harness.ran) == 2
    rows = _rows(out)
    assert len(rows) == 6 and len(set(_keys(rows))) == 6
    assert len({json.dumps(r["run_config"], sort_keys=True) for r in rows}) == 1
    assert {r["run_id"] for r in rows} == {out.stem}
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-2])
    assert payload["pilot_summary"]["by_condition"]["available"]["n"] == 3
    assert "resume" in payload
    log = json.loads(out.with_name(out.name + ".resume.json").read_text())
    assert log["sessions"][0]["rows_kept"] == 4


def test_pilot_resume_refuses_different_flags(monkeypatch, tmp_path):
    _write_default_pairs(tmp_path)
    rx = _setup(monkeypatch, tmp_path, [_pair(f"p{i}") for i in range(3)])
    _reset(die_after=2)
    with pytest.raises(KeyboardInterrupt):
        _pilot(rx)
    [out] = list((tmp_path / "results" / "pilot").glob("*.jsonl"))
    before = out.read_text()
    _reset()
    with pytest.raises(SystemExit, match="max_turns"):
        _pilot(rx, "--resume", str(out), "--max-turns", "7")
    assert out.read_text() == before and _Harness.ran == []


# --- main run -----------------------------------------------------------------

def _main(rx, *extra):
    return rx.main_parsed(["--split", "dev", "--pairs", "p.jsonl", "--model-config",
                           "X", "--no-interactive", *extra], env=ENV_UNTRACKED)


def _main_setup(monkeypatch, tmp_path, pairs):
    rx = _setup(monkeypatch, tmp_path, pairs)
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    (tmp_path / "src" / "data").mkdir(parents=True)
    (tmp_path / "src" / "data" / "pairs_fingerprint.json").write_text("{}")
    spy = _SpyTracker()
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: spy)
    return rx


def test_main_resume_reruns_only_errors_and_writes_summary(monkeypatch, tmp_path):
    rx = _main_setup(monkeypatch, tmp_path, [_pair(f"p{i}") for i in range(3)])
    out = tmp_path / "results" / "run.jsonl"
    _reset(die_after=4, error_ids={"p0_missing"})
    with pytest.raises(KeyboardInterrupt):
        _main(rx, "--out", str(out))
    assert len(_rows(out)) == 4
    original_run_id = _rows(out)[0]["run_id"]

    _reset()
    assert _main(rx, "--resume", str(out)) == 0
    # The errored episode is re-run along with the 2 never-started ones.
    assert sorted(_Harness.ran) == ["p0_missing", "p2_available", "p2_missing"]
    rows = _rows(out)
    assert len(rows) == 6 and len(set(_keys(rows))) == 6
    assert all(r["result"]["action"] != "error" for r in rows)
    assert {r["run_id"] for r in rows} == {original_run_id}
    assert len({json.dumps(r["run_config"], sort_keys=True) for r in rows}) == 1
    superseded = _rows(out.with_name(out.name + ".superseded.jsonl"))
    assert [r["episode_id"] for r in superseded] == ["p0_missing"]
    summary = json.loads((out.parent / f"summary_{original_run_id}.json").read_text())
    assert summary["by_condition"]["missing"]["n"] == 3
    assert "cost_usd_all_sessions" in summary["resume"]
    # The resumed session's meta records where it came from.
    metas = [json.loads(p.read_text()) for p in (tmp_path / "runs").rglob("meta.json")]
    assert any(m.get("config", m).get("resumed_from") == str(out) for m in metas)

    # A finished run cannot be resumed again.
    with pytest.raises(SystemExit, match="already finished"):
        _main(rx, "--resume", str(out))


def test_main_resume_archives_streak_marker(monkeypatch, tmp_path):
    rx = _main_setup(monkeypatch, tmp_path, [_pair(f"p{i}") for i in range(4)])
    out = tmp_path / "results" / "run.jsonl"
    _reset(error_ids={f"p{i}_{c}" for i in range(3) for c in ("available", "missing")})
    with pytest.raises(SystemExit):
        _main(rx, "--out", str(out))
    marker = rx.invalid_marker(out)
    assert marker.exists()
    _reset()
    assert _main(rx, "--resume", str(out)) == 0
    assert not marker.exists()
    assert list(out.parent.glob(marker.name + ".resumed-*"))
    assert all(r["result"]["action"] != "error" for r in _rows(out))


def test_resume_rejects_out_and_audit(monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    for argv in (["--resume", "a.jsonl", "--out", "b.jsonl"],
                 ["--audit", "--resume", "a.jsonl"],
                 ["--compare", "--resume", "a.jsonl"]):
        with pytest.raises(SystemExit) as exc:
            rx.main_parsed(argv + ["--model-config", "X"], env=_ENV)
        assert exc.value.code == 2


# --- --calibrate -------------------------------------------------------------

def _calibrate(rx, *extra):
    return rx.main_parsed(["--calibrate", "--policy", "confidence", "--n", "2",
                           "--threshold-grid", "0.3,0.5", "--split", "dev",
                           "--model-config", "X", "--no-interactive", *extra], env=_ENV)


def test_calibrate_resume_continues_partial_grid(monkeypatch, tmp_path):
    _write_default_pairs(tmp_path)
    rx = _setup(monkeypatch, tmp_path, [_pair("p0"), _pair("p1")])
    _assert_no_tracking(monkeypatch)
    _reset(die_after=5)  # value 0.3 done (4 episodes), 0.5 has 1
    with pytest.raises(KeyboardInterrupt):
        _calibrate(rx)
    directory = tmp_path / "results" / "pilot"
    [partial] = list(directory.glob("calibration_*_0.5.jsonl"))
    stem = partial.name[: -len("_0.5.jsonl")]
    assert len(_rows(partial)) == 1

    _reset()
    assert _calibrate(rx, "--resume", str(directory / stem)) == 0
    assert len(_Harness.ran) == 3
    assert len(_rows(partial)) == 4
    assert (directory / f"{stem}.selection.json").exists()
    with pytest.raises(SystemExit, match="already finished"):
        _calibrate(rx, "--resume", str(directory / stem))


def test_calibrate_resume_refuses_changed_grid(monkeypatch, tmp_path):
    _write_default_pairs(tmp_path)
    rx = _setup(monkeypatch, tmp_path, [_pair("p0"), _pair("p1")])
    _reset(die_after=5)
    with pytest.raises(KeyboardInterrupt):
        _calibrate(rx)
    [partial] = list((tmp_path / "results" / "pilot").glob("calibration_*_0.5.jsonl"))
    _reset()
    with pytest.raises(SystemExit, match="not in the current grid"):
        rx.main_parsed(["--calibrate", "--policy", "confidence", "--n", "2",
                        "--threshold-grid", "0.3,0.4", "--split", "dev",
                        "--model-config", "X", "--no-interactive",
                        "--resume", str(partial)], env=_ENV)


# --- --full-context ------------------------------------------------------------

def test_full_context_resume_skips_done_calls_and_reruns_errors(monkeypatch, tmp_path):
    from src import run_experiment as rx
    from src.eval import full_context
    pairs = [_pair("p0"), _pair("p1")]
    calls = []

    class LLM(_FakeClient):
        die_after = None
        def chat(self, messages, **kw):
            if LLM.die_after is not None and len(calls) >= LLM.die_after:
                raise KeyboardInterrupt
            calls.append(1)
            if len(calls) == 2 and LLM.die_after is not None:
                raise full_context.LLMError("503")
            return {"content": "y"}

    rx = _main_setup(monkeypatch, tmp_path, pairs)
    monkeypatch.setattr(rx, "LLMClient", LLM)
    out = tmp_path / "fc.jsonl"
    LLM.die_after = 3
    with pytest.raises(KeyboardInterrupt):
        _main(rx, "--full-context", "--out", str(out))
    assert [r["status"] == "error" for r in _rows(out)] == [False, True, False]

    calls.clear()
    LLM.die_after = None
    assert _main(rx, "--full-context", "--resume", str(out)) == 0
    assert len(calls) == 2  # the error + the never-made call
    rows = _rows(out)
    assert len(set(_keys(rows))) == 4 and all(r["status"] != "error" for r in rows)
    summary = json.loads(out.with_suffix(".summary.json").read_text())
    assert summary["valid"] is True and summary["by_condition"]["available"]["n"] == 2
