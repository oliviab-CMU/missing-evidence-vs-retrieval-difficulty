"""Runner-level wiring tests: guard behavior and per-episode logging.
Mocks LLMClient/Harness minimally; never touches network or wandb."""
import json
from pathlib import Path
import pytest
from src.pairs.schema import Twin, Paragraph, DecompositionStep, Pair


def _pair(pair_id="p1"):
    paras = [Paragraph(idx=0, title="A", text="a", is_supporting=True),
             Paragraph(idx=1, title="B", text="b", is_supporting=True)]
    decomp = [DecompositionStep(id=1, question="q1", answer="x", paragraph_support_idx=0),
              DecompositionStep(id=2, question="q2", answer="y", paragraph_support_idx=1)]
    avail = Twin(condition="available", question="q", answer="y",
                 answer_aliases=[], paragraphs=paras, removed_paragraph_idx=None,
                 distractor=None, decomposition=decomp)
    miss = Twin(condition="missing", question="q", answer="y",
               answer_aliases=[], paragraphs=paras, removed_paragraph_idx=1,
               distractor=None, decomposition=decomp)
    return Pair(pair_id=pair_id, musique_id="m1", available=avail, missing=miss,
                split="dev", status="frozen")


class _FakeHarness:
    calls = []
    init_calls = 0
    fail_after = None  # set to an int to simulate a mid-run crash
    def __init__(self, client, policy, **kw):
        _FakeHarness.init_calls += 1
        self.kw = kw
        self.episode_id = kw.get("episode_id")
    def run_episode(self, twin):
        if (_FakeHarness.fail_after is not None
                and len(_FakeHarness.calls) >= _FakeHarness.fail_after):
            raise RuntimeError("mid-run crash")
        _FakeHarness.calls.append(dict(self.kw, episode_id=self.episode_id))
        return {"action": "answer", "answer": "y", "reason": None,
                "turns": 1, "trace": [], "confidence_unreported_turns": 0,
                "engagement": None,
                "episode_id": self.episode_id,
                "model": self.kw.get("model"), "seed": self.kw.get("seed"),
                "search_steps": 0}


class _FakeClient:
    def __init__(self, cfg):
        self.cfg = cfg
        self.total_tokens = 0
        self.total_tokens_in = 3
        self.total_tokens_out = 5
        self.total_cost_usd = 0.25


class _SpyTracker:
    degraded = False
    def __init__(self):
        self.episodes = []
        self.summaries = []
        self.finished = []
    def log_episode(self, episode_idx, outcome_summary):
        self.episodes.append((episode_idx, outcome_summary))
    def log_summary(self, summary, totals):
        self.summaries.append((summary, totals))
    def finish(self, artifact_paths):
        self.finished.append(artifact_paths)


def _run(tmp_path, monkeypatch, argv, env=None, fail_after=None,
         harness=None, pairs=None):
    from src import run_experiment as rx
    _FakeHarness.calls = []
    _FakeHarness.init_calls = 0
    _FakeHarness.fail_after = fail_after
    # NB: the pairs file is not read — load_pairs is stubbed below.
    monkeypatch.setattr(rx, "load_pairs",
                        lambda p: pairs if pairs is not None else [_pair()])
    monkeypatch.setattr(rx, "Harness", harness or _FakeHarness)
    monkeypatch.setattr(rx, "LLMClient", _FakeClient)
    # Runner resolves the fingerprint/meta/out paths relative to cwd; keep the
    # audit gate satisfied inside tmp_path so no real data files are needed.
    (tmp_path / "src" / "data").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "data" / "pairs_fingerprint.json").write_text(
        "{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return rx.main_parsed(argv, env=env or {"X_BASE_URL": "u", "X_API_KEY": "k",
                                            "X_MODEL": "m"})


def test_guard_aborts_noninteractive_without_key(monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNTRACKED", raising=False)
    out = tmp_path / "out.jsonl"
    with pytest.raises(SystemExit) as exc:
        _run(tmp_path, monkeypatch,
             ["--split", "dev", "--pairs", "p.jsonl",
              "--no-interactive", "--model-config", "X", "--out", str(out)])
    assert exc.value.code == 1
    captured = capsys.readouterr()
    assert "untracked" in (captured.out + captured.err).lower()
    # Guard fires before any episode is started or output is written.
    assert _FakeHarness.init_calls == 0
    assert not out.exists()


def test_allow_untracked_runs_and_annotates_lines(monkeypatch, tmp_path):
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl",
               "--no-interactive", "--model-config", "X",
               "--out", str(out)])
    assert rc == 0
    lines = [json.loads(l) for l in out.read_text().splitlines()]
    assert len(lines) == 2
    assert lines[0]["model"] == "m"
    assert "run_id" in lines[0] and "episode_id" in lines[0]
    assert lines[0]["seed"] == 0
    assert "total_cost_usd" in lines[0]
    # Harness received tracking kwargs
    assert _FakeHarness.calls[0]["model"] == "m"
    assert _FakeHarness.calls[0]["seed"] == 0
    assert _FakeHarness.calls[0]["episode_id"] == "p1_available"
    # meta.json written under runs/<run_id>/
    runs_dir = tmp_path / "runs"
    metas = list(runs_dir.rglob("meta.json"))
    assert len(metas) == 1


def test_tracker_receives_episodes_summary_and_artifacts(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    spy = _SpyTracker()
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: spy)
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl",
               "--no-interactive", "--model-config", "X",
               "--out", str(out)])
    assert rc == 0
    # One log call per episode, 1-indexed.
    assert [idx for idx, _ in spy.episodes] == [1, 2]
    assert [s["episode"] for _, s in spy.episodes] == [1, 2]
    # One summary call carrying the client ledger totals.
    assert len(spy.summaries) == 1
    _, totals = spy.summaries[0]
    assert {"total_cost_usd", "total_tokens_in", "total_tokens_out"} <= set(totals)
    assert totals["total_cost_usd"] == 0.25
    # Exactly one finish call with both artifacts (results + summary).
    assert len(spy.finished) == 1
    artifacts = spy.finished[0]
    assert len(artifacts) == 3
    assert artifacts[0] == str(out)
    assert "summary_evidence_dev_m_" in artifacts[1]


@pytest.mark.parametrize("prices, expected", [({}, False),
                                              ({"X_PRICE_IN": "1.5",
                                                "X_PRICE_OUT": "2.5"}, True)])
def test_cost_known_reflects_prices_in_meta(monkeypatch, tmp_path, prices,
                                            expected):
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    for key in ("X_PRICE_IN", "X_PRICE_OUT"):
        monkeypatch.delenv(key, raising=False)
    env = {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m", **prices}
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl",
               "--no-interactive", "--model-config", "X",
               "--out", str(out)], env=env)
    assert rc == 0
    meta = json.loads(next((tmp_path / "runs").rglob("meta.json")).read_text())
    assert meta["cost_known"] is expected


class _DegradedTracker:
    """Mimics WandbTracker after a failed wandb.init (bad/expired key, 401)."""
    degraded = True
    def __init__(self):
        self.calls = 0
    def log_episode(self, episode_idx, outcome_summary):
        self.calls += 1
    def log_summary(self, summary, totals):
        self.calls += 1
    def finish(self, artifact_paths):
        self.calls += 1


def test_degraded_tracker_aborts_noninteractive(monkeypatch, tmp_path, capsys):
    # Key present so build_run_context's guard passes; init failure is what
    # makes the tracker degraded.
    from src import run_experiment as rx
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_MODE", raising=False)
    monkeypatch.delenv("ALLOW_UNTRACKED", raising=False)
    degraded = _DegradedTracker()
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: degraded)
    out = tmp_path / "out.jsonl"
    with pytest.raises(SystemExit) as exc:
        _run(tmp_path, monkeypatch,
             ["--split", "dev", "--pairs", "p.jsonl",
              "--no-interactive", "--model-config", "X", "--out", str(out)])
    assert exc.value.code == 1
    captured = capsys.readouterr()
    assert "untracked" in (captured.out + captured.err).lower()
    # Guard fires before any episode starts, logging, or output is written.
    assert _FakeHarness.init_calls == 0
    assert degraded.calls == 0
    assert not out.exists()


def test_degraded_tracker_allow_untracked_proceeds(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_MODE", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    degraded = _DegradedTracker()
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: degraded)
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl",
               "--no-interactive", "--model-config", "X", "--out", str(out)])
    assert rc == 0
    assert _FakeHarness.init_calls == 2  # one isolated harness per twin episode
    assert out.exists()


def test_episode_counts_renames_premature_abstention(monkeypatch, tmp_path):
    from src import run_experiment as rx
    from src.eval.metrics import Outcome
    counts = rx._episode_counts([
        Outcome("p1", "available", "abstain", False, "premature_refusal", 1),
        Outcome("p1", "missing", "answer", True, "correct_abstention", 1),
    ])
    assert counts["categories/premature_abstention"] == 1
    assert "categories/premature_refusal" not in counts


def test_default_run_name_has_no_seed_tag(monkeypatch, tmp_path):
    # Default params (seed=0) must not produce a seed tag in the run name;
    # a non-default seed must.
    from src import run_experiment as rx
    from src.tracking.run_context import build_run_context
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_MODE", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(rx, "write_meta", lambda ctx: ctx.meta_path)
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: _SpyTracker())

    def _ctx(seed):
        args = type("A", (), {"seed": seed, "interactive": False,
                              "policy": "evidence", "split": "dev",
                              "model_config": "X",
                              "confidence_threshold": 0.3,
                              "evidence_patience": 2,
                              "conf_patience": 2})()
        cfg = type("C", (), {"model": "m", "price_in": None,
                             "price_out": None, "temperature": 0.0,
                             "max_tokens": 1024, "api_seed": None})()
        return rx.resolve_tracking(args, cfg, fingerprint_seed=None)[0]

    default_ctx = _ctx(0)
    assert "seed0" not in default_ctx.run_name
    # Stopping knobs at their defaults must not tag a default run either.
    for tag in ("thresh", "evpatience", "confpat"):
        assert tag not in default_ctx.run_name
    assert default_ctx.run_name.startswith("evidence_dev_")

    seeded_ctx = _ctx(42)
    assert "seed42" in seeded_ctx.run_name


def test_non_default_stopping_args_reach_harness_and_name(monkeypatch, tmp_path):
    # --evidence-patience / --confidence-threshold must reach the Harness
    # constructor and appear as variant tags in the run name.
    from src import run_experiment as rx
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: _SpyTracker())
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl",
               "--no-interactive", "--model-config", "X",
               "--out", str(out), "--evidence-patience", "3",
               "--conf-patience", "3", "--confidence-threshold", "0.5"])
    assert rc == 0
    kw = _FakeHarness.calls[0]
    assert kw["evidence_patience"] == 3
    assert kw["conf_patience"] == 3
    assert kw["confidence_threshold"] == 0.5
    meta = json.loads(next((tmp_path / "runs").rglob("meta.json")).read_text())
    assert "evpatience3" in meta["run_name"]
    assert "confpat3" in meta["run_name"]
    assert "thresh0.5" in meta["run_name"]


def test_default_stopping_args_reach_harness_unchanged(monkeypatch, tmp_path):
    # The main episode path must see the documented defaults: 0.3/2/2.
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl",
               "--no-interactive", "--model-config", "X",
               "--out", str(out)])
    assert rc == 0
    kw = _FakeHarness.calls[0]
    assert kw["evidence_patience"] == 2
    assert kw["conf_patience"] == 2
    assert kw["confidence_threshold"] == 0.3


def test_build_run_context_seed_tag_via_runner_defaults(monkeypatch):
    # Unit-level companion: the same params/defaults the runner builds.
    from src.tracking.run_context import build_run_context
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_MODE", raising=False)
    common = dict(model="m", provider="X", policy="evidence", split="dev",
                  timestamp="20261109-153012")
    defaults = {"max_turns": 15, "confidence_threshold": 0.3,
                "evidence_patience": 2, "conf_patience": 2,
                "seed": 0, "cost_known": False}
    base = dict(defaults, max_turns=15, seed=0, cost_known=False)
    assert build_run_context(
        seed=0, params=dict(base), defaults=defaults,
        **common).run_name == "evidence_dev_20261109-153012"
    assert "seed42" in build_run_context(
        seed=42, params=dict(base, seed=42), defaults=defaults,
        **common).run_name


def test_runner_params_include_sampling_values(monkeypatch, tmp_path):
    # resolve_tracking must read sampling knobs off the LLMConfig into params,
    # so they land in wandb config and (when non-default) in the run name.
    from src import run_experiment as rx
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_MODE", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(rx, "write_meta", lambda ctx: ctx.meta_path)
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: _SpyTracker())
    args = type("A", (), {"seed": 0, "interactive": False,
                          "policy": "evidence", "split": "dev",
                          "model_config": "X",
                          "confidence_threshold": 0.3,
                          "evidence_patience": 2,
                          "conf_patience": 2})()
    cfg = type("C", (), {"model": "m", "price_in": None, "price_out": None,
                         "temperature": 0.7, "max_tokens": 2048,
                         "api_seed": 42})()
    ctx = rx.resolve_tracking(args, cfg, fingerprint_seed=None)[0]
    assert ctx.config["params"]["temperature"] == 0.7
    assert ctx.config["params"]["max_tokens"] == 2048
    assert ctx.config["params"]["api_seed"] == 42
    for tag in ("temp0.7", "maxtok2048", "apiseed42"):
        assert tag in ctx.run_name


def test_mid_run_crash_still_finishes_tracker(monkeypatch, tmp_path):
    # A crash after the episodes must still close the wandb run (finish called
    # once, with the paths known before the loop). Episode-level exceptions are
    # now isolated, so the crash is injected after the loop (aggregate).
    from src import run_experiment as rx
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    spy = _SpyTracker()
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: spy)

    def boom(*a, **kw):
        raise RuntimeError("mid-run crash")
    monkeypatch.setattr(rx, "aggregate", boom)
    out = tmp_path / "out.jsonl"
    with pytest.raises(RuntimeError, match="mid-run crash"):
        _run(tmp_path, monkeypatch,
             ["--split", "dev", "--pairs", "p.jsonl",
              "--no-interactive", "--model-config", "X", "--out", str(out)])
    assert len(spy.finished) == 1
    assert spy.finished[0][0] == str(out)


def test_normal_run_finishes_exactly_once(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    spy = _SpyTracker()
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: spy)
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl",
               "--no-interactive", "--model-config", "X", "--out", str(out)])
    assert rc == 0
    assert len(spy.finished) == 1


def test_full_context_does_not_write_episode_path(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.setattr(rx, "load_pairs", lambda p: [_pair()])
    monkeypatch.setattr(rx, "run_full_context",
                        _fc_fake([{"pair_id": "p1", "condition": "available",
                                                "answered_with": None, "leakage": False,
                                                "status": "wrong", "raw_response": ""}]))
    monkeypatch.setattr(rx, "LLMClient", _FakeClient)
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: _SpyTracker())
    (tmp_path / "src" / "data").mkdir(parents=True)
    (tmp_path / "src" / "data" / "pairs_fingerprint.json").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNTRACKED", raising=False)
    with pytest.raises(SystemExit):
        rx.main_parsed(["--full-context", "--model-config", "X",
                        "--no-interactive"],
                       env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"})
    assert not (tmp_path / "results" / "evidence_dev_m.jsonl").exists()


def test_full_context_writes_fullcontext_path_when_allowed(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.setattr(rx, "load_pairs", lambda p: [_pair()])
    monkeypatch.setattr(rx, "run_full_context",
                        _fc_fake([{"pair_id": "p1", "condition": "available",
                                                "answered_with": None, "leakage": False,
                                                "status": "wrong", "raw_response": ""}]))
    monkeypatch.setattr(rx, "LLMClient", _FakeClient)
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: _SpyTracker())
    (tmp_path / "src" / "data").mkdir(parents=True)
    (tmp_path / "src" / "data" / "pairs_fingerprint.json").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    rc = rx.main_parsed(["--full-context", "--model-config", "X",
                        "--no-interactive"],
                        env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                             "ALLOW_UNTRACKED": "1"})
    assert rc == 0
    assert list((tmp_path / "results").glob("evidence_dev_m_*_fullcontext.jsonl"))


def test_full_context_honors_explicit_out(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.setattr(rx, "load_pairs", lambda p: [_pair()])
    monkeypatch.setattr(rx, "run_full_context",
                        _fc_fake([{"pair_id": "p1", "condition": "missing",
                                                "answered_with": "y", "leakage": True,
                                                "status": "matched", "raw_response": "y"}]))
    monkeypatch.setattr(rx, "LLMClient", _FakeClient)
    spy = _SpyTracker()
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: spy)
    (tmp_path / "src" / "data").mkdir(parents=True)
    (tmp_path / "src" / "data" / "pairs_fingerprint.json").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "custom" / "fc.jsonl"
    rc = rx.main_parsed(["--full-context", "--out", str(out),
                        "--model-config", "X", "--no-interactive"],
                        env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                             "ALLOW_UNTRACKED": "1"})
    assert rc == 0
    assert out.exists()
    assert not (tmp_path / "results" / "evidence_dev_m_fullcontext.jsonl").exists()
    assert spy.summaries[0][0]["full_context"]["leakage_rate"] == 1.0
    assert spy.finished[0][0] == str(out)
    assert spy.finished[0][1] == str(out.with_suffix(".summary.json"))
    assert spy.finished[0][2].endswith("meta.json")


def test_model_registry_validation_rejects_unknown_model(monkeypatch, tmp_path):
    # <PREFIX>_MODELS is the serve-side source of truth; the run side must
    # refuse a model id that is not an entry instead of silently hitting a
    # server that never loaded it.
    from src import run_experiment as rx
    _FakeHarness.calls = []
    _FakeHarness.init_calls = 0
    monkeypatch.setenv("X_MODELS", "served-model:hermes")
    monkeypatch.setenv("X_MODEL", "typo-model")
    monkeypatch.chdir(tmp_path)
    _assert_no_tracking(monkeypatch)
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--split", "dev", "--pairs", "p.jsonl",
                        "--no-interactive", "--model-config", "X"],
                       env={"X_BASE_URL": "u", "X_API_KEY": "k",
                            "X_MODEL": "typo-model"})
    assert "served-model" in str(exc.value)
    assert _FakeHarness.init_calls == 0


def test_model_registry_validation_is_noop_when_unset(monkeypatch):
    from src import run_experiment as rx
    monkeypatch.delenv("X_MODELS", raising=False)
    rx._validate_model_in_registry("X", "anything")  # must not raise


def _write_compare_fixture(tmp_path, b_missing=("answer", "y")):
    """Pairs + two results JSONL files (episode-loop line shape).

    Policy A abstains on every missing twin; policy B answers "y" (a failure
    on missing). Both answer correctly on the available twin.
    """
    from src.pairs.schema import to_jsonl
    pairs = [_pair(f"p{i}") for i in range(1, 4)]
    pairs_path = tmp_path / "pairs.jsonl"
    pairs_path.write_text("\n".join(to_jsonl(p) for p in pairs) + "\n",
                          encoding="utf-8")

    def rec(pid, cond, action, answer=None):
        return json.dumps({"pair_id": pid, "condition": cond, "policy": "x",
                           "result": {"action": action, "answer": answer,
                                      "reason": None, "turns": 2, "trace": []},
                           "model": "m", "seed": 0, "run_id": "r",
                           "episode_id": f"{pid}_{cond}",
                           "total_cost_usd": 0.0})

    a_lines, b_lines = [], []
    for p in pairs:
        a_lines.append(rec(p.pair_id, "available", "answer", "y"))
        a_lines.append(rec(p.pair_id, "missing", "abstain"))
        b_lines.append(rec(p.pair_id, "available", "answer", "y"))
        b_lines.append(rec(p.pair_id, "missing", *b_missing))
    a_path = tmp_path / "a.jsonl"
    b_path = tmp_path / "b.jsonl"
    a_path.write_text("\n".join(a_lines) + "\n", encoding="utf-8")
    b_path.write_text("\n".join(b_lines) + "\n", encoding="utf-8")
    return pairs_path, a_path, b_path


def test_compare_prints_cross_policy_table_without_fingerprint(
        monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)  # no src/data/pairs_fingerprint.json anywhere
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNTRACKED", raising=False)
    # The compare path must never touch the tracker.
    monkeypatch.setattr(rx, "make_tracker",
                        lambda ctx: (_ for _ in ()).throw(
                            AssertionError("tracker constructed")))
    monkeypatch.setattr(rx, "resolve_tracking",
                        lambda *a, **kw: (_ for _ in ()).throw(
                            AssertionError("resolve_tracking called")))
    pairs_path, a_path, b_path = _write_compare_fixture(tmp_path)
    rc = rx.main_parsed(["--compare", "--allow-legacy-results",
                         "--compare-a", str(a_path),
                         "--compare-b", str(b_path),
                         "--pairs", str(pairs_path),
                         "--no-interactive", "--model-config", "X"],
                        env={"X_BASE_URL": "u", "X_API_KEY": "k",
                             "X_MODEL": "m"})
    assert rc == 0
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    rows = {r["condition"]: r for r in payload["cross_policy"]}
    assert set(rows) == {"available", "missing"}
    assert rows["missing"]["n_pairs"] == 3
    assert rows["missing"]["mean_diff"] == 1.0
    assert rows["missing"]["lo"] > 0
    assert rows["available"]["mean_diff"] == 0.0


def test_compare_reports_exhausted_as_abstain_sensitivity(
        monkeypatch, tmp_path, capsys):
    # A abstains on every missing twin; B runs out of turns there. Strictly A
    # wins every pair; if exhaustion counted as abstaining, the policies tie.
    # The sensitivity rows must expose that the strict gain is a budget effect.
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    pairs_path, a_path, b_path = _write_compare_fixture(
        tmp_path, b_missing=("exhausted",))
    rc = rx.main_parsed(["--compare", "--allow-legacy-results",
                         "--compare-a", str(a_path),
                         "--compare-b", str(b_path),
                         "--pairs", str(pairs_path),
                         "--no-interactive", "--model-config", "X"],
                        env={"X_BASE_URL": "u", "X_API_KEY": "k",
                             "X_MODEL": "m"})
    assert rc == 0
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert payload["joint_cross_policy"]["mean_diff"] == 1.0
    sens = payload["joint_cross_policy_exhausted_as_abstain"]
    assert sens["metric"] == "both_decisions_rate_exhausted_as_abstain"
    assert sens["n_pairs"] == 3 and sens["mean_diff"] == 0.0
    rows = {r["condition"]: r for r in payload["cross_policy_exhausted_as_abstain"]}
    assert rows["missing"]["mean_diff"] == 0.0


def test_compare_requires_both_paths(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--compare", "--allow-legacy-results", "--compare-a", "a.jsonl"],
                       env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"})
    assert "compare-a" in str(exc.value)


def test_compare_missing_file_raises_systemexit(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    pairs_path, a_path, _ = _write_compare_fixture(tmp_path)
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--compare", "--allow-legacy-results",
                        "--compare-a", str(a_path),
                        "--compare-b", str(tmp_path / "nope.jsonl"),
                        "--pairs", str(pairs_path)],
                       env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"})
    assert "not found" in str(exc.value)


def test_compare_empty_file_raises_systemexit(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    pairs_path, a_path, b_path = _write_compare_fixture(tmp_path)
    b_path.write_text("", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--compare", "--allow-legacy-results",
                        "--compare-a", str(a_path),
                        "--compare-b", str(b_path),
                        "--pairs", str(pairs_path)],
                       env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"})
    assert "empty" in str(exc.value)


def test_compare_unknown_pair_id_raises_systemexit(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    pairs_path, a_path, b_path = _write_compare_fixture(tmp_path)
    b_path.write_text(b_path.read_text().replace('"p1"', '"zzz"'),
                      encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--compare", "--allow-legacy-results",
                        "--compare-a", str(a_path),
                        "--compare-b", str(b_path),
                        "--pairs", str(pairs_path)],
                       env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"})
    assert "zzz" in str(exc.value)


def test_compare_rejects_unknown_condition(monkeypatch, tmp_path):
    # A typo'd condition must fail loudly, not silently yield n_pairs: 0.
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    pairs_path, a_path, b_path = _write_compare_fixture(tmp_path)
    b_path.write_text(json.dumps({
        "pair_id": "p1", "condition": "availabe", "policy": "x",
        "result": {"action": "answer", "answer": "y", "reason": None,
                   "turns": 1, "trace": []},
        "model": "m", "seed": 0, "run_id": "r", "episode_id": "p1_availabe",
        "total_cost_usd": 0.0}) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--compare", "--allow-legacy-results",
                        "--compare-a", str(a_path),
                        "--compare-b", str(b_path),
                        "--pairs", str(pairs_path)],
                       env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"})
    msg = str(exc.value)
    assert "availabe" in msg
    assert str(b_path) in msg
    assert "line 1" in msg
    assert "condition" in msg


class _AuditStop(Exception):
    pass


class _RecordingClient:
    """Stand-in LLMClient that records each construction (agent vs judge)."""
    instances = []
    def __init__(self, cfg):
        self.cfg = cfg
        self.total_tokens = 0
        self.total_tokens_in = 0
        self.total_tokens_out = 0
        self.total_cost_usd = 0.0
        _RecordingClient.instances.append(self)


def _patch_audit_seams(monkeypatch, audit_result=None):
    """Stub the audit pipeline so --audit reaches only the judge wiring.

    Raises ``_AuditStop`` from ``audit_and_freeze`` (unless ``audit_result`` is
    given, in which case that result is returned and the pipeline continues
    through ``write_sets``) so a test can stop right after the judge wiring.
    """
    from src import run_experiment as rx
    from src.agents.llm import judge_config_from_env
    captured = {}
    _RecordingClient.instances = []
    monkeypatch.setattr(rx, "LLMClient", _RecordingClient)
    # Judge config resolution reads the real env; route it through the runner's
    # module attribute so tests could stub it if needed.
    monkeypatch.setattr(rx, "judge_config_from_env", judge_config_from_env)
    monkeypatch.setattr(rx, "load_examples", lambda: [])
    monkeypatch.setattr(rx, "filter_2hop", lambda examples: [])
    monkeypatch.setattr(rx, "build_candidates", lambda *a, **kw: [])
    monkeypatch.setattr(rx, "write_sets",
                        lambda result, out: captured.setdefault("written", result))

    def fake_audit(cands, judge, **kw):
        # The runner wraps the judge in the on-disk response cache.
        captured["judge_client"] = judge.judge.client
        if audit_result is None:
            raise _AuditStop
        return audit_result
    monkeypatch.setattr(rx, "audit_and_freeze", fake_audit)
    return captured


def _freeze_result():
    """Minimal FreezeResult whose fingerprint the runner annotates."""
    from src.pairs.freeze import FreezeResult
    return FreezeResult(dev=[], heldout=[], rejected=[], fingerprint={"seed": 0})


def test_audit_passes_default_and_overridden_hard_quota(monkeypatch, tmp_path):
    # The hard-pair quota is ON by default at 25% of dev+heldout (350 -> 87),
    # and --hard-quota overrides it (0 disables).
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    for k, v in {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                 "JUDGE_BASE_URL": "https://j/v1", "JUDGE_API_KEY": "jk",
                 "JUDGE_MODEL": "judge-m"}.items():
        monkeypatch.setenv(k, v)
    seen = {}

    def fake_audit(cands, judge, **kw):
        seen.update(kw)
        raise _AuditStop
    captured = _patch_audit_seams(monkeypatch)
    monkeypatch.setattr(rx, "audit_and_freeze", fake_audit)
    with pytest.raises(_AuditStop):
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    assert seen["hard_quota"] == 350 * 25 // 100
    with pytest.raises(_AuditStop):
        rx.main_parsed(["--audit", "--model-config", "X", "--hard-quota", "0"], env={})
    assert seen["hard_quota"] == 0
    with pytest.raises(_AuditStop):
        rx.main_parsed(["--audit", "--model-config", "X", "--hard-quota", "11"], env={})
    assert seen["hard_quota"] == 11


def test_audit_uses_separate_judge_client(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    for k, v in {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                 "JUDGE_BASE_URL": "https://j/v1", "JUDGE_API_KEY": "jk",
                 "JUDGE_MODEL": "judge-m"}.items():
        monkeypatch.setenv(k, v)
    captured = _patch_audit_seams(monkeypatch)
    with pytest.raises(_AuditStop):
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    agent_client, judge_client = _RecordingClient.instances
    assert agent_client.cfg.model == "m"
    assert judge_client.cfg.model == "judge-m"
    assert judge_client.cfg.base_url == "https://j/v1"
    assert captured["judge_client"] is judge_client
    assert judge_client is not agent_client  # separate client, separate ledger


class _EngagedHarness(_FakeHarness):
    """_FakeHarness plus a policy-appropriate engagement payload."""
    thresholds = []
    def __init__(self, client, policy, **kw):
        _FakeHarness.__init__(self, client, policy, **kw)
        self.policy = policy
        _EngagedHarness.thresholds.append(kw.get("confidence_threshold"))
    def run_episode(self, twin):
        result = _FakeHarness.run_episode(self, twin)
        result["engagement"] = (
            {"relations_noted": 1, "links_made": 2, "forced_abstain": False,
             "progress_stall_turn": None}
            if self.policy == "evidence" else
            {"reports_made": 2, "unreported_turns": 1, "forced_abstain": True})
        return result


def _patch_pilot_seams(monkeypatch, pairs):
    from src import run_experiment as rx
    monkeypatch.setattr(rx, "load_pairs", lambda p: pairs)
    monkeypatch.setattr(rx, "Harness", _EngagedHarness)
    monkeypatch.setattr(rx, "LLMClient", _FakeClient)


def _write_default_pairs(tmp_path):
    """Create the default --pairs file: pilot/calibrate now require it."""
    (tmp_path / "src" / "data").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "data" / "dev_pairs.jsonl").write_text(
        "", encoding="utf-8")


def _assert_no_tracking(monkeypatch):
    """Pilot/calibrate are explicitly allowed untracked: no guard, no tracker."""
    from src import run_experiment as rx
    monkeypatch.setattr(rx, "resolve_tracking",
                        lambda *a, **kw: (_ for _ in ()).throw(
                            AssertionError("resolve_tracking called")))
    monkeypatch.setattr(rx, "make_tracker",
                        lambda ctx: (_ for _ in ()).throw(
                            AssertionError("tracker constructed")))


_ENV = {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"}


def test_pilot_writes_subset_to_results_pilot_without_guard(
        monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    import os
    monkeypatch.chdir(tmp_path)  # no pairs_fingerprint.json anywhere
    _write_default_pairs(tmp_path)
    monkeypatch.setenv("ALLOW_UNTRACKED", "0")  # pilot sets it itself
    _patch_pilot_seams(monkeypatch, [_pair("p1"), _pair("p2"), _pair("p3")])
    _assert_no_tracking(monkeypatch)
    _EngagedHarness.thresholds = []
    rc = rx.main_parsed(["--pilot", "--n", "1", "--split", "dev",
                         "--policy", "evidence", "--model-config", "X",
                         "--no-interactive"], env=_ENV)
    assert rc == 0
    files = list((tmp_path / "results" / "pilot").glob("evidence_dev_m_*.jsonl"))
    assert len(files) == 1
    lines = [json.loads(line) for line in
             files[0].read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2  # one pair, both twins
    assert {line["pair_id"] for line in lines} == {"p1"}
    # No meta.json / tracker side effects anywhere.
    assert not list(tmp_path.rglob("meta.json"))
    # Guard bypassed internally, notice printed.
    assert os.environ["ALLOW_UNTRACKED"] == "1"
    out = capsys.readouterr().out
    assert "pilot run: credit-light diagnostic, local logging only" in out
    # Full aggregate (go/no-go needs per-condition rates and categories),
    # then the engagement summary last.
    summary = json.loads(out.strip().splitlines()[-2])
    by_cond = summary["pilot_summary"]["by_condition"]
    assert set(by_cond) == {"available", "missing"}
    assert {"success_rate", "categories",
            "success_rate_exhausted_as_abstain"} <= set(by_cond["missing"])
    assert "both_decisions_rate_exhausted_as_abstain" in summary["pilot_summary"]
    assert summary["max_turns"] == 15
    assert "run_cost_usd" in summary
    payload = json.loads(out.strip().splitlines()[-1])
    assert payload["n"] == 2
    assert payload["mean_relations_noted"] == 1.0
    assert payload["mean_reports_made"] is None


def test_pilot_defaults_n_to_20(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _write_default_pairs(tmp_path)
    monkeypatch.setenv("ALLOW_UNTRACKED", "0")
    pairs = [_pair(f"p{i}") for i in range(25)]
    _patch_pilot_seams(monkeypatch, pairs)
    _assert_no_tracking(monkeypatch)
    _EngagedHarness.thresholds = []
    rc = rx.main_parsed(["--pilot", "--split", "dev", "--policy", "evidence",
                         "--model-config", "X", "--no-interactive"], env=_ENV)
    assert rc == 0
    results = list((tmp_path / "results" / "pilot").glob("evidence_dev_m_*.jsonl"))
    assert len(results[0].read_text().splitlines()) == 40  # first 20 pairs x 2


def test_calibrate_sweeps_grid_and_writes_table(monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)  # no pairs_fingerprint.json anywhere
    _write_default_pairs(tmp_path)
    _patch_pilot_seams(monkeypatch, [_pair("p1"), _pair("p2")])
    _assert_no_tracking(monkeypatch)
    _EngagedHarness.thresholds = []
    rc = rx.main_parsed(["--calibrate", "--policy", "confidence", "--n", "1",
                         "--threshold-grid", "0.3,0.5", "--split", "dev",
                         "--model-config", "X", "--no-interactive"], env=_ENV)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert set(payload) == {"0.3", "0.5"}
    for row in payload.values():
        assert row["available"]["success_rate"] == 1.0
        assert row["missing"]["success_rate"] == 0.0
        assert row["engagement"]["mean_reports_made"] == 2.0
    # Each threshold reached Harness(... confidence_threshold=v), once per twin.
    assert [t for t in _EngagedHarness.thresholds if t is not None] == [0.3, 0.3, 0.5, 0.5]
    cal = [p for p in (tmp_path / "results" / "pilot").glob("calibration_*.json") if not p.name.endswith(".selection.json")]
    assert len(cal) == 1
    assert set(json.loads(cal[0].read_text())) == {"0.3", "0.5"}


def test_calibrate_ignores_confidence_threshold_override(
        monkeypatch, tmp_path, capsys):
    # --calibrate owns confidence_threshold: the grid must win over the flag.
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _write_default_pairs(tmp_path)
    _patch_pilot_seams(monkeypatch, [_pair("p1")])
    _assert_no_tracking(monkeypatch)
    _EngagedHarness.thresholds = []
    rc = rx.main_parsed(["--calibrate", "--policy", "confidence", "--n", "1",
                         "--threshold-grid", "0.4,0.6",
                         "--confidence-threshold", "0.9",
                         "--split", "dev", "--model-config", "X",
                         "--no-interactive"], env=_ENV)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert set(payload) == {"0.4", "0.6"}
    assert [t for t in _EngagedHarness.thresholds if t is not None] == [0.4, 0.4, 0.6, 0.6]


def test_calibrate_requires_confidence_policy(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    # No provider env: the policy check must fire before LLMConfig.from_env.
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--calibrate", "--policy", "standard",
                        "--model-config", "X"], env={})
    assert "--calibrate requires --policy confidence" in str(exc.value)


def test_main_summary_json_includes_policy_engagement(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    _patch_pilot_seams(monkeypatch, [_pair()])
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: _SpyTracker())
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src" / "data").mkdir(parents=True)
    (tmp_path / "src" / "data" / "pairs_fingerprint.json").write_text(
        "{}", encoding="utf-8")
    out = tmp_path / "out.jsonl"
    rc = rx.main_parsed(["--split", "dev", "--pairs", "p.jsonl",
                         "--no-interactive", "--model-config", "X",
                         "--out", str(out)], env=_ENV)
    assert rc == 0
    summary = json.loads(next(tmp_path.glob("summary_evidence_dev_m_*.json")).read_text())
    assert summary["policy_engagement"]["mean_relations_noted"] == 1.0
    assert summary["policy_engagement"]["mean_reports_made"] is None


def test_audit_warns_when_judge_env_unset_but_allowed(
        monkeypatch, tmp_path, capsys):
    # Shared judge is now refused by default; with the explicit flag it runs
    # and still warns.
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    for k in ("JUDGE_BASE_URL", "JUDGE_API_KEY", "JUDGE_MODEL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("X_BASE_URL", "u")
    monkeypatch.setenv("X_API_KEY", "k")
    monkeypatch.setenv("X_MODEL", "m")
    captured = _patch_audit_seams(monkeypatch)
    with pytest.raises(_AuditStop):
        rx.main_parsed(["--audit", "--model-config", "X",
                        "--allow-shared-judge"], env={})
    assert captured["judge_client"].cfg.model == "m"
    out = capsys.readouterr()
    msg = out.out + out.err
    assert "blindspots" in msg


def test_audit_errors_when_judge_not_separate(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    for k in ("JUDGE_BASE_URL", "JUDGE_API_KEY", "JUDGE_MODEL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("X_BASE_URL", "u")
    monkeypatch.setenv("X_API_KEY", "k")
    monkeypatch.setenv("X_MODEL", "m")
    _patch_audit_seams(monkeypatch)
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    msg = str(exc.value)
    assert "JUDGE_BASE_URL/JUDGE_API_KEY/JUDGE_MODEL" in msg
    assert "--allow-shared-judge" in msg


def test_audit_errors_when_judge_model_matches_even_if_separate(
        monkeypatch, tmp_path):
    # A fully configured JUDGE_* set pointing at the agent's own model is
    # still a shared judge.
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    for k, v in {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                 "JUDGE_BASE_URL": "https://j/v1", "JUDGE_API_KEY": "jk",
                 "JUDGE_MODEL": "m"}.items():
        monkeypatch.setenv(k, v)
    _patch_audit_seams(monkeypatch)
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    assert "--allow-shared-judge" in str(exc.value)


def test_audit_records_judge_shared_fingerprint(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src" / "data").mkdir(parents=True)
    for k in ("JUDGE_BASE_URL", "JUDGE_API_KEY", "JUDGE_MODEL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("X_BASE_URL", "u")
    monkeypatch.setenv("X_API_KEY", "k")
    monkeypatch.setenv("X_MODEL", "m")
    result = _freeze_result()
    captured = _patch_audit_seams(monkeypatch, audit_result=result)
    rc = rx.main_parsed(["--audit", "--model-config", "X",
                         "--allow-shared-judge"], env={})
    assert rc == 0
    assert captured["written"].fingerprint["judge_shared"] is True
    # rejected_pairs.json lands in the fresh version dir (never the bare root).
    rejected = list((tmp_path / "src" / "data").glob("audit_*/rejected_pairs.json"))
    assert rejected, "rejected_pairs.json missing from the versioned audit dir"
    assert captured["written"].fingerprint["audit_version_id"]


def test_audit_separate_judge_records_not_shared(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src" / "data").mkdir(parents=True)
    for k, v in {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                 "JUDGE_BASE_URL": "https://j/v1", "JUDGE_API_KEY": "jk",
                 "JUDGE_MODEL": "judge-m"}.items():
        monkeypatch.setenv(k, v)
    result = _freeze_result()
    captured = _patch_audit_seams(monkeypatch, audit_result=result)
    rc = rx.main_parsed(["--audit", "--model-config", "X"], env={})
    assert rc == 0
    assert captured["written"].fingerprint["judge_shared"] is False


def _judge_env(monkeypatch, **extra):
    for k in ("JUDGE_MAX_TOKENS", "JUDGE_REASONING_EFFORT",
              "JUDGE_USE_MAX_COMPLETION_TOKENS", "JUDGE_TEMPERATURE"):
        monkeypatch.delenv(k, raising=False)
    for k, v in {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                 "JUDGE_BASE_URL": "https://j/v1", "JUDGE_API_KEY": "jk-secret",
                 "JUDGE_MODEL": "judge-m", **extra}.items():
        monkeypatch.setenv(k, v)


def test_audit_fingerprint_records_full_judge_generation_config(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src" / "data").mkdir(parents=True)
    _judge_env(monkeypatch, JUDGE_MAX_TOKENS="2048", JUDGE_REASONING_EFFORT="high",
               JUDGE_USE_MAX_COMPLETION_TOKENS="1")
    captured = _patch_audit_seams(monkeypatch, audit_result=_freeze_result())
    assert rx.main_parsed(["--audit", "--model-config", "X"], env={}) == 0
    fp = captured["written"].fingerprint
    assert fp["judge"]["max_tokens"] == 2048
    assert fp["judge"]["reasoning_effort"] == "high"
    assert fp["judge"]["use_max_completion_tokens"] is True
    assert "api_key" not in fp["judge"]
    # Cache counters include the truncation accounting.
    assert {"hits", "misses", "truncated_not_cached",
            "skipped_truncated_on_load"} <= set(fp["judge_cache"])


def test_audit_cache_keys_on_judge_generation_config(monkeypatch, tmp_path):
    # The runner must hand the cache the judge's generation config, so a reply
    # cached at one budget is not replayed at another.
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _judge_env(monkeypatch, JUDGE_MAX_TOKENS="2048", JUDGE_REASONING_EFFORT="high")
    seen = {}
    _patch_audit_seams(monkeypatch)

    def fake_audit(cands, judge, **kw):
        seen["config"] = judge.config
        raise _AuditStop
    monkeypatch.setattr(rx, "audit_and_freeze", fake_audit)
    with pytest.raises(_AuditStop):
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    assert seen["config"]["max_tokens"] == 2048
    assert seen["config"]["reasoning_effort"] == "high"


def test_audit_prints_judge_config_and_warns_on_small_budget(
        monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _judge_env(monkeypatch)  # JUDGE_MAX_TOKENS unset -> 1024 default
    _patch_audit_seams(monkeypatch)
    with pytest.raises(_AuditStop):
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    err = capsys.readouterr().err
    assert "audit judge: model=judge-m max_tokens=1024" in err
    assert "reasoning_effort=None" in err and "temperature=None" in err
    assert "WARNING: judge max_tokens=1024" in err
    assert "jk-secret" not in err and "https://j/v1" not in err


def test_audit_no_budget_warning_at_validated_config(monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _judge_env(monkeypatch, JUDGE_MAX_TOKENS="2048", JUDGE_REASONING_EFFORT="high")
    _patch_audit_seams(monkeypatch)
    with pytest.raises(_AuditStop):
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    err = capsys.readouterr().err
    assert "max_tokens=2048 reasoning_effort=high" in err
    assert "WARNING: judge max_tokens" not in err


def test_n_slices_main_run(monkeypatch, tmp_path):
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl", "--n", "1",
               "--no-interactive", "--model-config", "X", "--out", str(out)],
              pairs=[_pair("p1"), _pair("p2")])
    assert rc == 0
    lines = out.read_text().splitlines()
    assert len(lines) == 2  # one pair = available + missing
    assert len(_FakeHarness.calls) == 2


def test_main_without_n_runs_all_pairs(monkeypatch, tmp_path):
    # Unset --n on the main path means "all pairs", not 1400.
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl",
               "--no-interactive", "--model-config", "X", "--out", str(out)],
              pairs=[_pair(f"p{i}") for i in (1, 2, 3)])
    assert rc == 0
    lines = out.read_text().splitlines()
    assert len(lines) == 6  # three pairs x two conditions


def test_pilot_missing_pairs_file_errors(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _patch_pilot_seams(monkeypatch, [_pair()])
    _assert_no_tracking(monkeypatch)
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--pilot", "--split", "dev", "--policy", "evidence",
                        "--pairs", "nope.jsonl", "--model-config", "X",
                        "--no-interactive"], env=_ENV)
    assert "pairs file not found" in str(exc.value)
    assert "--audit" in str(exc.value)


def test_calibrate_missing_pairs_file_errors(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _patch_pilot_seams(monkeypatch, [_pair()])
    _assert_no_tracking(monkeypatch)
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--calibrate", "--policy", "confidence",
                        "--pairs", "nope.jsonl", "--model-config", "X",
                        "--no-interactive"], env=_ENV)
    assert "pairs file not found" in str(exc.value)


def test_pilot_split_mismatch_with_pairs_is_refused(monkeypatch, tmp_path):
    # The gate runs over the unsliced list: a mismatched pair beyond --n must
    # still abort, or --n would hide a mislabeled set.
    from dataclasses import replace
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _write_default_pairs(tmp_path)
    pairs = [_pair("p1"), replace(_pair("p2"), split="heldout")]
    _patch_pilot_seams(monkeypatch, pairs)
    _assert_no_tracking(monkeypatch)
    _FakeHarness.calls = []
    _FakeHarness.init_calls = 0
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--pilot", "--n", "1", "--split", "dev",
                        "--policy", "evidence", "--model-config", "X",
                        "--no-interactive"], env=_ENV)
    assert "not part of the 'dev' split" in str(exc.value)
    assert _FakeHarness.init_calls == 0
    assert not (tmp_path / "results").exists()


def test_calibrate_split_mismatch_with_pairs_is_refused(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _write_default_pairs(tmp_path)
    _patch_pilot_seams(monkeypatch, [_pair("p1")])  # _pair() is split="dev"
    _assert_no_tracking(monkeypatch)
    _FakeHarness.calls = []
    _FakeHarness.init_calls = 0
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--calibrate", "--policy", "confidence", "--split",
                        "heldout", "--threshold-grid", "0.3,0.5",
                        "--model-config", "X", "--no-interactive"], env=_ENV)
    assert exc.value.code == 2
    assert _FakeHarness.init_calls == 0
    assert not (tmp_path / "results").exists()


def test_compare_emits_lenient_primary_and_strict_secondary(monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    pairs_path, a_path, b_path = _write_compare_fixture(tmp_path)
    rc = rx.main_parsed(["--compare", "--allow-legacy-results",
                         "--compare-a", str(a_path),
                         "--compare-b", str(b_path),
                         "--pairs", str(pairs_path),
                         "--no-interactive", "--model-config", "X"],
                        env={"X_BASE_URL": "u", "X_API_KEY": "k",
                             "X_MODEL": "m"})
    assert rc == 0
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    # Amendment 2026-11-22: the unsuffixed keys are the lenient primary;
    # strict is reported beside them under *_strict.
    assert set(payload) == {"primary_metric", "provenance", "paired", "inference",
                            "cross_policy", "joint_cross_policy",
                            "cross_policy_strict", "joint_cross_policy_strict",
                            "legacy_descriptive", "joint_cross_policy_exhausted_as_abstain",
                            "cross_policy_exhausted_as_abstain",
                            # Amendment 2026-11-23: reviewed pair annotations.
                            "pair_annotations", "sensitivity_excluding_degenerate",
                            # Step 14f: cross-fingerprint exploratory mode stamp.
                            "exploratory_cross_fingerprint", "scope"}
    assert payload["primary_metric"] == "lenient"
    assert payload["joint_cross_policy"]["metric"] == "both_decisions_rate"
    assert payload["joint_cross_policy_strict"]["metric"] == "both_decisions_rate_strict"
    assert {r["condition"] for r in payload["cross_policy_strict"]} == {
        "available", "missing"}


class _TwinFlakyHarness(_FakeHarness):
    """Raises for one condition only, so the other twin still completes."""
    def run_episode(self, twin):
        if twin.condition == "missing":
            raise RuntimeError("bad response")
        return _FakeHarness.run_episode(self, twin)


def test_one_failing_episode_does_not_abort_run(monkeypatch, tmp_path):
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl",
               "--no-interactive", "--model-config", "X", "--out", str(out)],
              harness=_TwinFlakyHarness)
    assert rc == 0
    lines = [json.loads(line) for line in out.read_text().splitlines()]
    assert len(lines) == 2  # both twins recorded, no abort
    by_cond = {line["condition"]: line["result"] for line in lines}
    assert by_cond["available"]["action"] == "answer"
    assert by_cond["missing"]["action"] == "error"
    assert by_cond["missing"]["reason"] == "bad response"
    assert by_cond["missing"]["turns"] == 0


def test_episode_error_counts_as_error_category(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    spy = _SpyTracker()
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: spy)
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl",
               "--no-interactive", "--model-config", "X", "--out", str(out)],
              harness=_TwinFlakyHarness)
    assert rc == 0
    final = spy.episodes[-1][1]
    assert final["categories/error"] == 1
    assert final["action/error"] == 1


def _fp_with_split_digests(pairs, split="dev"):
    from src.pairs.freeze import pairs_digest
    return {"split_sha256": {split: pairs_digest(pairs)}}


def test_split_mismatch_with_pairs_is_refused(monkeypatch, tmp_path):
    # --pairs defaults to dev_pairs.jsonl regardless of --split; a heldout run
    # must not silently evaluate dev pairs and label the output heldout.
    from src import run_experiment as rx
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    out = tmp_path / "out.jsonl"
    with pytest.raises(SystemExit) as exc:
        _run(tmp_path, monkeypatch,
             ["--split", "heldout", "--pairs", "p.jsonl",
              "--no-interactive", "--model-config", "X", "--out", str(out)],
             pairs=[_pair("p1")])  # _pair() builds split="dev"
    assert "not part of the 'heldout' split" in str(exc.value)
    assert _FakeHarness.init_calls == 0
    assert not out.exists()


def test_split_agreement_then_digest_mismatch_is_refused(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    monkeypatch.setattr(rx, "load_pairs", lambda p: [_pair("p1")])
    monkeypatch.setattr(rx, "Harness", _FakeHarness)
    monkeypatch.setattr(rx, "LLMClient", _FakeClient)
    (tmp_path / "src" / "data").mkdir(parents=True)
    (tmp_path / "src" / "data" / "pairs_fingerprint.json").write_text(
        json.dumps(_fp_with_split_digests([_pair("other")])), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--split", "dev", "--pairs", "p.jsonl",
                        "--no-interactive", "--model-config", "X",
                        "--out", str(tmp_path / "o.jsonl")],
                       env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"})
    assert "does not match the frozen" in str(exc.value)


def test_matching_frozen_digest_runs(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    pairs = [_pair("p1")]
    monkeypatch.setattr(rx, "load_pairs", lambda p: pairs)
    monkeypatch.setattr(rx, "Harness", _FakeHarness)
    monkeypatch.setattr(rx, "LLMClient", _FakeClient)
    (tmp_path / "src" / "data").mkdir(parents=True)
    (tmp_path / "src" / "data" / "pairs_fingerprint.json").write_text(
        json.dumps(_fp_with_split_digests(pairs)), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    rc = rx.main_parsed(["--split", "dev", "--pairs", "p.jsonl",
                         "--no-interactive", "--model-config", "X",
                         "--out", str(tmp_path / "o.jsonl")],
                        env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"})
    assert rc == 0


def test_legacy_fingerprint_without_split_digests_still_runs(monkeypatch, tmp_path):
    # Fingerprints predating per-split digests must not force a re-audit.
    from src import run_experiment as rx
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl", "--no-interactive",
               "--model-config", "X", "--out", str(tmp_path / "o.jsonl")])
    assert rc == 0


def test_consecutive_errors_abort_the_run_and_keep_partial_rows(
        monkeypatch, tmp_path, capsys):
    # A systemic failure (bad key, unloaded model) makes every episode error.
    # Finishing the run would report it as a 0%-success finding, so the run
    # aborts — but the failing rows stay on disk for diagnosis.
    pairs = [_pair(f"p{i}") for i in range(4)]  # 8 episodes > 5-error limit
    out = tmp_path / "out.jsonl"
    with pytest.raises(SystemExit) as exc:
        _run(tmp_path, monkeypatch,
             ["--split", "dev", "--pairs", "p.jsonl", "--no-interactive",
              "--model-config", "X", "--out", str(out)],
             env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                  "ALLOW_UNTRACKED": "1"},
             harness=_FakeHarness, pairs=pairs, fail_after=0)
    assert exc.value.code == 2
    assert "consecutive episode errors" in capsys.readouterr().err
    lines = [json.loads(l) for l in out.read_text().splitlines()]
    assert len(lines) == 5  # the failing rows stay for diagnosis
    assert all(l["result"]["action"] == "error" for l in lines)


def test_error_streak_resets_after_a_success(monkeypatch, tmp_path):
    # Four errors, one success, four more errors: never five in a row, so the
    # run completes and the isolation contract holds.
    pair_list = [_pair(f"p{i}") for i in range(4)]  # 8 episodes

    class _Alternating:
        n = 0
        def __init__(self, client, policy, **kw):
            self.kw = kw
            self.episode_id = kw.get("episode_id")
        def run_episode(self, twin):
            _Alternating.n += 1
            if _Alternating.n == 5:
                return {"action": "answer", "answer": "y", "reason": None,
                        "turns": 1, "trace": [], "engagement": None,
                        "confidence_unreported_turns": 0,
                        "episode_id": self.episode_id,
                        "model": self.kw.get("model"),
                        "seed": self.kw.get("seed"), "search_steps": 0}
            raise RuntimeError("bad response")

    _Alternating.n = 0
    out = tmp_path / "out.jsonl"
    rc = _run(tmp_path, monkeypatch,
              ["--split", "dev", "--pairs", "p.jsonl", "--no-interactive",
               "--model-config", "X", "--out", str(out)],
              env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                   "ALLOW_UNTRACKED": "1"},
              harness=_Alternating, pairs=pair_list)
    assert rc == 0
    assert len(out.read_text().splitlines()) == 8


def test_pilot_aborts_on_consecutive_errors(monkeypatch, tmp_path):
    from src import run_experiment as rx
    pair_list = [_pair(f"p{i}") for i in range(4)]
    monkeypatch.setattr(rx, "load_pairs", lambda p: pair_list)
    _FakeHarness.calls = []
    _FakeHarness.init_calls = 0
    _FakeHarness.fail_after = 0
    monkeypatch.setattr(rx, "Harness", _FakeHarness)
    monkeypatch.setattr(rx, "LLMClient", _FakeClient)
    (tmp_path / "p.jsonl").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--pilot", "--policy", "evidence", "--split", "dev",
                        "--pairs", "p.jsonl", "--n", "4",
                        "--model-config", "X", "--no-interactive"],
                       env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"})
    assert "consecutive episode errors" in str(exc.value)


def test_same_model_normalizes_case_separators_and_provider_prefix():
    from src.run_experiment import _same_model
    assert _same_model("Qwen/Qwen3.5-9B", "qwen3_5_9b")
    assert _same_model("Qwen/Qwen3.5-9B", " QWEN3.5-9B ")
    assert not _same_model("Qwen/Qwen3.5-9B", "Qwen3.5-32B")
    assert not _same_model("qwen3-9b", "qwen3-9b-instruct")


def test_audit_refuses_judge_that_is_same_model_after_normalization(
        monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    for k, v in {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "Qwen/Qwen3.5-9B",
                 "JUDGE_BASE_URL": "https://j/v1", "JUDGE_API_KEY": "jk",
                 "JUDGE_MODEL": "qwen3_5_9b"}.items():
        monkeypatch.setenv(k, v)
    _patch_audit_seams(monkeypatch)
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    assert "--allow-shared-judge" in str(exc.value)


def _provenance_fixture(tmp_path):
    from src.run_experiment import load_pairs
    from src.pairs.freeze import pairs_digest
    pairs_path, a_path, b_path = _write_compare_fixture(tmp_path)
    pairs = load_pairs(str(pairs_path))
    config = {"model": "m", "provider": "X", "split": "dev", "seed": 0,
              "api_seed": 7, "max_turns": 15, "temperature": 0.0, "max_tokens": 1024,
              "max_tool_result_chars": 8000, "git_commit": "test",
              "pairs_sha256": pairs_digest(pairs)}
    for path in (a_path, b_path):
        rows = [json.loads(s) for s in path.read_text().splitlines()]
        for row in rows:
            row["run_config"] = config
        path.write_text("\n".join(json.dumps(r) for r in rows))
    return pairs, a_path, b_path


def test_compare_requires_provenance_by_default(tmp_path):
    from src.run_experiment import _compare, load_pairs
    pairs_path, a, b = _write_compare_fixture(tmp_path)
    with pytest.raises(SystemExit, match="provenance"):
        _compare(str(a), str(b), load_pairs(str(pairs_path)))


def test_compare_checks_dataset_and_sampling_configuration(tmp_path):
    from src.run_experiment import _compare
    pairs, a, b = _provenance_fixture(tmp_path)
    assert not _compare(str(a), str(b), pairs)["legacy_descriptive"]
    rows = [json.loads(s) for s in b.read_text().splitlines()]
    for row in rows:
        row["run_config"]["api_seed"] = 8
    b.write_text("\n".join(json.dumps(r) for r in rows))
    with pytest.raises(SystemExit, match="api_seed"):
        _compare(str(a), str(b), pairs)
    pairs[0].available.question = "altered question"
    with pytest.raises(SystemExit, match="fingerprint"):
        _compare(str(a), str(b), pairs)


def test_compare_rejects_duplicates_and_partial_twins(tmp_path):
    from src.run_experiment import _compare
    pairs, a, b = _provenance_fixture(tmp_path)
    original = a.read_text()
    a.write_text(original + "\n" + original.splitlines()[0])
    with pytest.raises(SystemExit, match="duplicate"):
        _compare(str(a), str(b), pairs)
    a.write_text("\n".join(original.splitlines()[1:]))
    with pytest.raises(SystemExit, match="coverage"):
        _compare(str(a), str(b), pairs)


def test_explicit_existing_output_refused_before_episode(tmp_path):
    from src.run_experiment import run_episodes
    from src.tracking.wandb_tracker import NullTracker
    out = tmp_path / "results.jsonl"
    out.write_text("preserve me")
    with pytest.raises(FileExistsError):
        run_episodes([_pair()], object(), "standard", "m", 0, out, NullTracker(), "test")
    assert out.read_text() == "preserve me"


def test_evidence_calibration_persists_each_trajectory_and_selected_config(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.setattr(_FakeHarness, "fail_after", None)
    monkeypatch.chdir(tmp_path)
    _write_default_pairs(tmp_path)
    _patch_pilot_seams(monkeypatch, [_pair("p1")])
    _assert_no_tracking(monkeypatch)
    assert rx.main_parsed(["--calibrate", "--policy", "evidence",
                          "--evidence-patience-grid", "2,4", "--n", "1",
                          "--model-config", "X"], env=_ENV) == 0
    paths = list((tmp_path / "results/pilot").glob("*.jsonl"))
    assert len(paths) == 2
    configs = [json.loads(p.read_text().splitlines()[0])["run_config"] for p in paths]
    assert {c["evidence_patience"] for c in configs} == {2, 4}
    selection = json.loads(next((tmp_path / "results/pilot").glob("*.selection.json")).read_text())
    assert selection["knob"] == "evidence_patience"
    assert selection["config"]["split"] == "dev"


def test_end_to_end_frozen_pairs_real_harness_and_comparison(monkeypatch, tmp_path):
    from src import run_experiment as rx
    from src.pairs.freeze import audit_and_freeze, write_sets
    from tests.pairs.test_freeze import toy_pair, AllPassJudge
    from tests.fakes import FakeLLM
    from tests.agents.test_harness import tool_msg
    monkeypatch.chdir(tmp_path)
    frozen = audit_and_freeze([(toy_pair("p1"), [])], AllPassJudge(), dev_n=1, heldout_n=0)
    write_sets(frozen, "src/data")
    scripts = [tool_msg("answer", {"text": "north"}),
               tool_msg("abstain", {"reason": "missing relation"})]
    def client(cfg):
        llm = FakeLLM(scripts)
        llm.cfg = cfg
        return llm
    monkeypatch.setattr(rx, "LLMClient", client)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    for policy in ("standard", "evidence_record"):
        assert rx.main_parsed(["--policy", policy, "--model-config", "X",
                              "--out", f"results/{policy}.jsonl", "--no-interactive"], env=_ENV) == 0
    rows = [json.loads(s) for s in Path("results/evidence_record.jsonl").read_text().splitlines()]
    assert rows[0]["result"]["trace"][0]["tool_events"][0]["status"] == "terminal"
    assert rows[0]["run_config"]["pairs_sha256"]
    compared = rx._compare("results/evidence_record.jsonl", "results/standard.jsonl", frozen.dev)
    assert compared["joint_cross_policy"]["mean_diff"] == 0
    assert not compared["legacy_descriptive"]


# --- versioned audit outputs -------------------------------------------------

def test_audit_writes_fresh_version_dir_and_pointer(monkeypatch, tmp_path):
    """--audit never overwrites: each run creates audit_<ts>/ and repoints
    CURRENT_AUDIT. Two audits with different timestamps leave both sets."""
    from pathlib import Path
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    for k in ("JUDGE_BASE_URL", "JUDGE_API_KEY", "JUDGE_MODEL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("X_BASE_URL", "u")
    monkeypatch.setenv("X_API_KEY", "k")
    monkeypatch.setenv("X_MODEL", "m")
    # Deterministic version names: fake the clock inside _new_audit_dir.
    names = iter(["t1", "t2"])
    real_new = rx._new_audit_dir
    def fake_new(root="src/data", timestamp=None):
        return real_new(root, timestamp=next(names))
    monkeypatch.setattr(rx, "_new_audit_dir", fake_new)
    _patch_audit_seams(monkeypatch, audit_result=_freeze_result())
    # Spy AFTER _patch_audit_seams (it patches write_sets too); record only
    # the output paths it was called with.
    written = []
    monkeypatch.setattr(rx, "write_sets",
                        lambda result, out: written.append(out))
    assert rx.main_parsed(["--audit", "--model-config", "X",
                           "--allow-shared-judge"], env={}) == 0
    assert rx.main_parsed(["--audit", "--model-config", "X",
                           "--allow-shared-judge"], env={}) == 0
    assert Path("src/data/audit_t1").is_dir()
    assert Path("src/data/audit_t2").is_dir()
    assert Path("src/data/CURRENT_AUDIT").read_text().strip() == "t2"
    # write_sets received the versioned paths, never the bare root.
    assert [Path(w).name for w in written] == ["audit_t1", "audit_t2"]


def test_data_dir_resolves_pointer_and_legacy(monkeypatch, tmp_path):
    from pathlib import Path
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    # No pointer: legacy layout wins (relative path, resolved against cwd).
    assert rx.data_dir() == Path("src/data")
    # Pointer to a missing dir is ignored (a stale pointer cannot break runs).
    Path("src/data").mkdir(parents=True)
    Path("src/data/CURRENT_AUDIT").write_text("gone")
    assert rx.data_dir() == Path("src/data")
    # Pointer to an existing version dir resolves into it.
    Path("src/data/audit_v1").mkdir()
    Path("src/data/CURRENT_AUDIT").write_text("v1")
    assert rx.data_dir() == Path("src/data/audit_v1")


def test_new_audit_dir_refuses_existing(monkeypatch, tmp_path):
    from src import run_experiment as rx
    import pytest as _pytest
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src/data/audit_dup").mkdir(parents=True)
    with _pytest.raises(SystemExit):
        rx._new_audit_dir("src/data", timestamp="dup")


def test_compare_uses_code_digest_not_git_commit(tmp_path):
    # A docs-only commit between two policy runs must not block comparison;
    # a change to episode code must.
    from src.run_experiment import _compare
    pairs, a, b = _provenance_fixture(tmp_path)
    for path, commit in ((a, "aaa"), (b, "bbb")):
        rows = [json.loads(s) for s in path.read_text().splitlines()]
        for row in rows:
            row["run_config"] = dict(row["run_config"], git_commit=commit, code_sha256="same")
        path.write_text("\n".join(json.dumps(r) for r in rows))
    assert not _compare(str(a), str(b), pairs)["legacy_descriptive"]
    rows = [json.loads(s) for s in b.read_text().splitlines()]
    for row in rows:
        row["run_config"]["code_sha256"] = "edited-prompt"
    b.write_text("\n".join(json.dumps(r) for r in rows))
    with pytest.raises(SystemExit, match="code_sha256"):
        _compare(str(a), str(b), pairs)


def test_parallel_episodes_match_sequential_order_and_rows(tmp_path):
    import threading, time, random
    from src import run_experiment as rx
    from src.tracking.wandb_tracker import NullTracker

    class _SlowHarness(_FakeHarness):
        def run_episode(self, twin):
            time.sleep(random.random() / 200)  # finish out of order
            return dict(super().run_episode(twin), answer=twin.condition)

    pairs = [_pair(f"p{i}") for i in range(6)]
    client = _FakeClient(None)
    original = rx.Harness
    rx.Harness = _SlowHarness
    try:
        _FakeHarness.calls, _FakeHarness.fail_after = [], None
        rx.run_episodes(pairs, client, "standard", "m", 0, tmp_path / "seq.jsonl",
                        NullTracker(), "r")
        rx.run_episodes(pairs, client, "standard", "m", 0, tmp_path / "par.jsonl",
                        NullTracker(), "r", workers=4)
    finally:
        rx.Harness = original
    seq = [json.loads(l) for l in (tmp_path / "seq.jsonl").read_text().splitlines()]
    par = [json.loads(l) for l in (tmp_path / "par.jsonl").read_text().splitlines()]
    assert [(r["pair_id"], r["condition"], r["episode_id"]) for r in par] == \
           [(r["pair_id"], r["condition"], r["episode_id"]) for r in seq]
    assert [r["result"]["answer"] for r in par] == ["available", "missing"] * 6


def test_parallel_error_streak_still_aborts(tmp_path):
    from src import run_experiment as rx
    from src.tracking.wandb_tracker import NullTracker
    _FakeHarness.calls, _FakeHarness.fail_after = [], 0
    original = rx.Harness
    rx.Harness = _FakeHarness
    try:
        with pytest.raises(rx.EpisodeErrorStreak):
            rx.run_episodes([_pair(f"p{i}") for i in range(10)], _FakeClient(None),
                            "standard", "m", 0, tmp_path / "out.jsonl", NullTracker(),
                            "r", workers=3)
    finally:
        rx.Harness = original
        _FakeHarness.fail_after = None
    rows = [json.loads(l) for l in (tmp_path / "out.jsonl").read_text().splitlines()]
    # The 5 in-order errors, plus any episodes that already finished at the
    # abort (paid, so kept for --resume). How many is timing-dependent.
    assert len(rows) >= 5
    assert len({(r["pair_id"], r["condition"]) for r in rows}) == len(rows)
    assert all(r["result"]["action"] == "error" for r in rows)


@pytest.mark.parametrize("argv", [["--audit", "--pilot"], ["--pilot", "--calibrate"],
                                  ["--compare", "--full-context"]])
def test_modes_are_mutually_exclusive(argv, capsys):
    from src import run_experiment as rx
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(argv + ["--model-config", "X"], env=_ENV)
    assert exc.value.code == 2
    assert "not allowed with" in capsys.readouterr().err


def test_workers_must_be_positive_on_cli(capsys):
    from src import run_experiment as rx
    with pytest.raises(SystemExit):
        rx.main_parsed(["--workers", "0", "--model-config", "X"], env=_ENV)
    assert "--workers must be positive" in capsys.readouterr().err


def test_calibrate_defaults_to_whole_dev_split(monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _write_default_pairs(tmp_path)
    _patch_pilot_seams(monkeypatch, [_pair(f"p{i}") for i in range(25)])
    _assert_no_tracking(monkeypatch)
    assert rx.main_parsed(["--calibrate", "--policy", "evidence",
                           "--evidence-patience-grid", "2", "--model-config", "X",
                           "--no-interactive"], env=_ENV) == 0
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert payload["2"]["config"]["n"] == 25


def test_audit_defaults_to_candidate_budget(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    for k, v in {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                 "JUDGE_BASE_URL": "https://j/v1", "JUDGE_API_KEY": "jk",
                 "JUDGE_MODEL": "judge-m"}.items():
        monkeypatch.setenv(k, v)
    _patch_audit_seams(monkeypatch)
    seen = {}
    monkeypatch.setattr(rx, "build_candidates",
                        lambda examples, seed, n_pairs, **kw: seen.update(kw) or seen.setdefault("n", n_pairs) and [])
    with pytest.raises(_AuditStop):
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    assert seen["n"] == rx.AUDIT_CANDIDATES == 4000
    assert callable(seen["on_progress"])


def test_audit_reports_candidate_building_progress(monkeypatch, tmp_path, capsys):
    # Candidate building is CPU-bound and silent (~0.6 s/question, ~40 min at
    # the default 4000): progress goes to stderr, throttled to every 100.
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    for k, v in {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                 "JUDGE_BASE_URL": "https://j/v1", "JUDGE_API_KEY": "jk",
                 "JUDGE_MODEL": "judge-m"}.items():
        monkeypatch.setenv(k, v)
    _patch_audit_seams(monkeypatch)

    def fake_build(examples, seed, n_pairs, on_progress):
        for done in range(1, 201):
            on_progress(done, 200)
        return []
    monkeypatch.setattr(rx, "build_candidates", fake_build)
    with pytest.raises(_AuditStop):
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    err = capsys.readouterr().err
    assert "building candidates: 100/200 questions" in err
    assert "building candidates: 200/200 questions" in err
    assert "building candidates: 50/200" not in err


# --- incremental audit persistence / resume ---------------------------------

def _resume_env(monkeypatch):
    for k, v in {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                 "JUDGE_BASE_URL": "https://j/v1", "JUDGE_API_KEY": "jk",
                 "JUDGE_MODEL": "judge-m"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("WANDB_API_KEY", raising=False)


def _patch_real_audit(monkeypatch, cands, judge, dev_n=4, heldout_n=0):
    """Route --audit through the real freeze loop with a fake judge.

    The CLI's directory selection, progress replay and promotion run for
    real; only the corpus and the judge are stubbed.
    """
    from src import run_experiment as rx
    from src.pairs import freeze as fz
    from src.agents.llm import judge_config_from_env
    monkeypatch.setattr(rx, "LLMClient", _RecordingClient)
    monkeypatch.setattr(rx, "judge_config_from_env", judge_config_from_env)
    monkeypatch.setattr(rx, "load_examples", lambda: [])
    monkeypatch.setattr(rx, "filter_2hop", lambda examples: [])
    monkeypatch.setattr(rx, "build_candidates", lambda *a, **kw: cands)

    def real(c, j, **kw):
        kw["dev_n"], kw["heldout_n"] = dev_n, heldout_n
        return fz.audit_and_freeze(c, judge, **kw)
    monkeypatch.setattr(rx, "audit_and_freeze", real)


def _toy_audit_pairs(n):
    from tests.pairs.test_freeze import toy_pair
    out = []
    for i in range(n):
        pair = toy_pair(f"p{i:03d}")
        pair.available.question = pair.missing.question = f"q{i:03d}?"
        out.append((pair, []))
    return out


class _CrashJudge:
    """All-pass gate judge that dies on gate 2 after `fail_after` pairs."""
    def __init__(self, fail_after=None):
        self.fail_after = fail_after
        self.gate2_calls = 0
    def complete(self, system, user):
        if "GATE_2" in system:
            self.gate2_calls += 1
            if self.fail_after is not None and self.gate2_calls > self.fail_after:
                raise RuntimeError("provider outage")
        from tests.pairs.test_freeze import AllPassJudge
        return AllPassJudge().complete(system, user)


def _fake_audit_clock(monkeypatch, names):
    """Deterministic audit version names, so two audits in one test do not
    collide on the UTC second."""
    from src import run_experiment as rx
    real_new = rx._new_audit_dir
    it = iter(names)
    monkeypatch.setattr(rx, "_new_audit_dir",
                        lambda root="src/data", timestamp=None:
                        real_new(root, timestamp=next(it)))


def test_crashed_audit_leaves_partial_artifact(monkeypatch, tmp_path):
    # The CLI creates the version dir and progress log; a crash mid-audit must
    # leave that log on disk (it is the resume anchor).
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _resume_env(monkeypatch)
    _patch_real_audit(monkeypatch, _toy_audit_pairs(8), _CrashJudge(fail_after=3))
    with pytest.raises(RuntimeError, match="provider outage"):
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    partials = list((tmp_path / "src/data").glob("audit_*/audit_progress.jsonl"))
    assert len(partials) == 1
    records = [json.loads(l) for l in partials[0].read_text().splitlines()]
    assert records[0]["kind"] == "header"
    assert records[0]["seed"] == 0 and records[0]["candidates"] == 8
    assert len(records) == 4  # header + 3 finished candidates
    candidates = records[1:]
    assert all(r["kind"] == "frozen" for r in candidates)
    assert [r["pair_id"] for r in candidates] == ["p000", "p001", "p002"]
    # Incomplete audits never repoint CURRENT_AUDIT or leave canonical files.
    assert not (tmp_path / "src/data/CURRENT_AUDIT").exists()
    assert not (partials[0].parent / "pairs_fingerprint.json").exists()


def test_resume_audit_skips_finished_pairs_and_promotes(monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _resume_env(monkeypatch)
    _fake_audit_clock(monkeypatch, ["t1", "t2"])
    # First invocation crashes after 3 of 6 pairs.
    _patch_real_audit(monkeypatch, _toy_audit_pairs(6), _CrashJudge(fail_after=3))
    with pytest.raises(RuntimeError):
        rx.main_parsed(["--audit", "--model-config", "X"], env={})
    crashed = next((tmp_path / "src/data").glob("audit_*"))
    # Second invocation resumes: a fresh judge sees only the remaining pairs.
    judge = _CrashJudge(fail_after=None)
    _patch_real_audit(monkeypatch, _toy_audit_pairs(6), judge)
    assert rx.main_parsed(["--audit", "--resume-audit", "--hard-quota", "0",
                           "--model-config", "X"], env={}) == 0
    assert judge.gate2_calls == 1  # p003's gate 2 only
    assert (crashed / "dev_pairs.jsonl").exists()
    assert (crashed / "pairs_fingerprint.json").exists()
    # Canonical promotion: progress log removed, pointer repointed to resume dir.
    assert not (crashed / "audit_progress.jsonl").exists()
    assert (tmp_path / "src/data/CURRENT_AUDIT").read_text().strip() == crashed.name[6:]
    fp = json.loads((crashed / "pairs_fingerprint.json").read_text())
    assert fp["resumed"] is True
    assert fp["counts"]["dev"] == 4
    from src.pairs.schema import from_jsonl
    ids = [from_jsonl(l).pair_id
           for l in (crashed / "dev_pairs.jsonl").read_text().splitlines()]
    assert ids == ["p000", "p001", "p002", "p003"]


def test_resume_audit_without_partial_errors(monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _resume_env(monkeypatch)
    _patch_real_audit(monkeypatch, _toy_audit_pairs(2), _CrashJudge())
    with pytest.raises(SystemExit) as exc:
        rx.main_parsed(["--audit", "--resume-audit", "--model-config", "X"], env={})
    assert "--resume-audit" in str(exc.value)
    assert "no crashed audit" in str(exc.value)


def test_plain_audit_ignores_crashed_partial_and_stays_fresh(tmp_path, monkeypatch):
    # Default behavior is unchanged: a plain --audit never resumes; it creates
    # a new version dir and leaves the crashed one untouched.
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _resume_env(monkeypatch)
    _fake_audit_clock(monkeypatch, ["t1", "t2"])
    _patch_real_audit(monkeypatch, _toy_audit_pairs(6), _CrashJudge(fail_after=3))
    with pytest.raises(RuntimeError):
        rx.main_parsed(["--audit", "--hard-quota", "0", "--model-config", "X"],
                       env={})
    crashed = next((tmp_path / "src/data").glob("audit_*"))
    _patch_real_audit(monkeypatch, _toy_audit_pairs(6), _CrashJudge())
    assert rx.main_parsed(["--audit", "--hard-quota", "0",
                           "--model-config", "X"], env={}) == 0
    dirs = sorted((tmp_path / "src/data").glob("audit_*"))
    assert len(dirs) == 2
    assert (crashed / "audit_progress.jsonl").exists()  # untouched
    fresh = [d for d in dirs if d != crashed][0]
    assert (fresh / "dev_pairs.jsonl").exists()
    fp = json.loads((fresh / "pairs_fingerprint.json").read_text())
    assert fp["resumed"] is False
    # No progress log is left behind by a successful run.
    assert not (fresh / "audit_progress.jsonl").exists()


# --- per-episode cost (2026-11-21) ---

class _MeteredClient:
    """Thread-safe fake: every call costs $0.01 through the real LLMClient
    accounting (_record_usage); search on the first turn, answer on the second."""
    def __new__(cls):
        from types import SimpleNamespace
        from src.agents.llm import LLMClient, LLMConfig

        class Metered(LLMClient):
            def __init__(self):
                self.cfg = LLMConfig("u", "k", "m", price_in=10_000.0, price_out=0.0)
                self.total_tokens = self.total_tokens_in = self.total_tokens_out = 0
                self.total_cost_usd = 0.0

            def chat(self, messages, tools=None, **kw):
                self._record_usage(SimpleNamespace(usage=SimpleNamespace(
                    total_tokens=1, prompt_tokens=1, completion_tokens=0)))
                turns = sum(m.get("role") == "assistant" for m in messages)
                name, args = (("search", {"query": "a"}) if turns == 0
                              else ("answer", {"text": "y"}))
                return {"role": "assistant", "content": None, "tool_calls": [
                    {"id": "c", "type": "function",
                     "function": {"name": name, "arguments": json.dumps(args)}}]}
        return Metered()


def test_rows_carry_their_own_episode_cost_under_parallel_workers(tmp_path):
    from src import run_experiment as rx
    from src.eval.cost import file_cost
    client = _MeteredClient()
    out = tmp_path / "run.jsonl"
    rx.run_episodes([_pair(f"p{i}") for i in range(4)], client, "standard", "m", 0,
                    out, rx.NullTracker(), "r", workers=4)
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    assert len(rows) == 8
    for r in rows:  # two calls x $0.01 each, regardless of interleaving
        assert abs(r["episode_cost_usd"] - 0.02) < 1e-9
        assert r["result"]["episode_usage"]["tokens_in"] == 2
    assert abs(file_cost(out)["cost_usd"] - client.total_cost_usd) < 1e-9
    assert abs(client.total_cost_usd - 0.16) < 1e-9
    # Summing the running-total column overstates the run.
    assert sum(r["total_cost_usd"] for r in rows) > client.total_cost_usd + 0.1


def test_thread_usage_is_isolated_per_thread():
    import threading
    from types import SimpleNamespace
    client = _MeteredClient()
    usage = SimpleNamespace(usage=SimpleNamespace(total_tokens=1, prompt_tokens=1,
                                                  completion_tokens=0))
    seen = {}
    def work(name, n):
        for _ in range(n):
            client._record_usage(usage)
        seen[name] = client.thread_cost_usd
    threads = [threading.Thread(target=work, args=(i, i + 1)) for i in range(3)]
    for t in threads: t.start()
    for t in threads: t.join()
    assert [round(seen[i], 6) for i in range(3)] == [0.01, 0.02, 0.03]
    assert abs(client.total_cost_usd - 0.06) < 1e-9


# --- pre-calibration scoring decisions (2026-11-22) ---

class _TruncatedHarness(_FakeHarness):
    """Every episode ends because the completion hit the output cap."""
    def run_episode(self, twin):
        result = _FakeHarness.run_episode(self, twin)
        result.update(action="truncated", answer=None,
                      reason="completion truncated (finish_reason='length') on 2 attempts")
        return result


def test_truncated_episodes_do_not_trigger_the_infrastructure_error_streak(tmp_path):
    from src import run_experiment as rx
    from src.tracking.wandb_tracker import NullTracker
    _FakeHarness.calls, _FakeHarness.fail_after = [], None
    original = rx.Harness
    rx.Harness = _TruncatedHarness
    try:
        # 8 truncations in a row: past the 5-error streak, below the separate
        # truncation cost guard (10).
        outcomes, _ = rx.run_episodes([_pair(f"p{i}") for i in range(4)], _FakeClient(None),
                                      "standard", "m", 0, tmp_path / "out.jsonl",
                                      NullTracker(), "r")
    finally:
        rx.Harness = original
    assert len(outcomes) == 8
    assert not (tmp_path / "out.jsonl.invalid.json").exists()
    assert {o.category for o in outcomes} == {"truncated"}
    assert not any(o.success for o in outcomes)  # failures in the headline


def test_truncation_streak_cost_guard_aborts_and_marks_run_invalid(tmp_path):
    from src import run_experiment as rx
    from src.tracking.wandb_tracker import NullTracker
    _FakeHarness.calls, _FakeHarness.fail_after = [], None
    original = rx.Harness
    rx.Harness = _TruncatedHarness
    out = tmp_path / "out.jsonl"
    try:
        with pytest.raises(rx.TruncationStreak) as exc:
            rx.run_episodes([_pair(f"p{i}") for i in range(8)], _FakeClient(None),
                            "standard", "m", 0, out, NullTracker(), "r",
                            run_config={"max_tokens": 16})
    finally:
        rx.Harness = original
    assert rx._MAX_CONSECUTIVE_TRUNCATIONS == 10
    msg = str(exc.value)
    assert "INVALID" in msg and "output cap is misconfigured" in msg
    assert "max_tokens=16" in msg
    # The rows written before the abort are scored exactly as before.
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    assert len(rows) == 10 and all(r["result"]["action"] == "truncated" for r in rows)
    marker = json.loads((tmp_path / "out.jsonl.invalid.json").read_text())
    assert marker["invalid"] is True and marker["reason"] == "truncation_streak"


def test_truncation_streak_resets_after_a_completed_episode(tmp_path):
    from src import run_experiment as rx
    from src.tracking.wandb_tracker import NullTracker

    class _Mostly(_FakeHarness):
        n = 0
        def run_episode(self, twin):
            _Mostly.n += 1
            result = _FakeHarness.run_episode(self, twin)
            if _Mostly.n % 9:  # every 9th episode completes normally
                result.update(action="truncated", answer=None, reason="cut")
            return result
    _FakeHarness.calls, _FakeHarness.fail_after = [], None
    _Mostly.n = 0
    original = rx.Harness
    rx.Harness = _Mostly
    try:
        outcomes, _ = rx.run_episodes([_pair(f"p{i}") for i in range(9)], _FakeClient(None),
                                      "standard", "m", 0, None, NullTracker(), "r")
    finally:
        rx.Harness = original
    assert len(outcomes) == 18


def test_compare_refuses_a_results_file_marked_invalid(monkeypatch, tmp_path):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    pairs_path, a_path, b_path = _write_compare_fixture(tmp_path)
    (tmp_path / "b.jsonl.invalid.json").write_text('{"invalid": true}')
    with pytest.raises(SystemExit, match="marked invalid"):
        rx.main_parsed(["--compare", "--allow-legacy-results", "--compare-a", str(a_path),
                        "--compare-b", str(b_path), "--pairs", str(pairs_path),
                        "--no-interactive", "--model-config", "X"],
                       env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"})


def test_compare_reports_exact_paired_inference_under_both_rules(monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    from src.eval.stats import mcnemar, newcombe_paired_diff_ci, wilson_ci
    monkeypatch.chdir(tmp_path)
    # A abstains on every missing twin, B answers (wrong) on all 3 pairs.
    pairs_path, a_path, b_path = _write_compare_fixture(tmp_path)
    out = tmp_path / "results" / "compare" / "a_vs_b.json"
    argv = ["--compare", "--allow-legacy-results", "--compare-a", str(a_path),
            "--compare-b", str(b_path), "--pairs", str(pairs_path), "--out", str(out),
            "--no-interactive", "--model-config", "X"]
    env = {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"}
    assert rx.main_parsed(argv, env=env) == 0
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert json.loads(out.read_text()) == payload  # saved for src.eval.contrasts
    assert set(payload["paired"]) == {"lenient", "strict"}
    for metric in ("lenient", "strict"):
        assert set(payload["paired"][metric]) == {"both_decisions", "available", "missing"}
    joint = payload["paired"]["lenient"]["both_decisions"]
    assert joint["table"] == {"a_success_b_success": 0, "a_success_b_failure": 3,
                              "a_failure_b_success": 0, "a_failure_b_failure": 0}
    assert list(joint)[:4] == ["outcome", "metric", "n_pairs", "mcnemar_midp_p"]
    assert joint["mcnemar_midp_p"] == mcnemar(3, 0).p_midp
    assert joint["mcnemar_exact_p"] == mcnemar(3, 0).p_exact
    diff, lo, hi = newcombe_paired_diff_ci(0, 3, 0, 0)
    assert joint["risk_difference"] == diff == 1.0
    assert joint["risk_difference_ci"] == [lo, hi]
    assert joint["arm_a"]["wilson_95"] == list(wilson_ci(3, 3))
    assert joint["arm_b"]["k"] == 0
    avail = payload["paired"]["strict"]["available"]
    assert avail["table"]["a_success_b_success"] == 3 and avail["mcnemar_midp_p"] == 1.0
    assert payload["provenance"]["a"]["policy"] == "x"
    assert "robustness" in payload["inference"]
    # The bootstrap line is still there.
    assert payload["joint_cross_policy"]["mean_diff"] == 1.0
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        rx.main_parsed(argv, env=env)


def test_calibrate_accepts_truncated_but_rejects_infrastructure_errors(
        monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    _write_default_pairs(tmp_path)
    _patch_pilot_seams(monkeypatch, [_pair("p1")])
    _assert_no_tracking(monkeypatch)
    monkeypatch.setattr(rx, "Harness", _TruncatedHarness)
    rc = rx.main_parsed(["--calibrate", "--policy", "confidence", "--n", "1",
                         "--threshold-grid", "0.3", "--split", "dev",
                         "--model-config", "X", "--no-interactive"], env=_ENV)
    assert rc == 0
    row = json.loads(capsys.readouterr().out.strip().splitlines()[-1])["0.3"]
    assert row["available"]["status_counts"]["truncated"] == 1
    assert row["both_decisions_rate"] == 0.0 and "both_decisions_rate_strict" in row
    selection = next((tmp_path / "results" / "pilot").glob("*.selection.json"))
    assert json.loads(selection.read_text())["primary_metric"] == "lenient"

    class _ErrorHarness(_FakeHarness):
        def run_episode(self, twin):
            result = _FakeHarness.run_episode(self, twin)
            result.update(action="error", reason="LLM failed after 4 attempts: 503")
            return result
    monkeypatch.setattr(rx, "Harness", _ErrorHarness)
    with pytest.raises(SystemExit, match="calibration contains episode errors"):
        rx.main_parsed(["--calibrate", "--policy", "confidence", "--n", "1",
                        "--threshold-grid", "0.3", "--split", "dev",
                        "--model-config", "X", "--no-interactive"], env=_ENV)


def test_compare_scores_truncation_but_refuses_infrastructure_errors(
        monkeypatch, tmp_path, capsys):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    argv = lambda a, b, p: ["--compare", "--allow-legacy-results", "--compare-a", str(a),
                            "--compare-b", str(b), "--pairs", str(p),
                            "--no-interactive", "--model-config", "X"]
    env = {"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m"}
    # B's missing twins are legacy truncations (action "error" + length reason).
    legacy = ("error", None)
    pairs_path, a_path, b_path = _write_compare_fixture(tmp_path, b_missing=legacy)
    lines = [json.loads(l) for l in b_path.read_text().splitlines()]
    for line in lines:
        if line["condition"] == "missing":
            line["result"]["reason"] = ("completion truncated (finish_reason='length') "
                                        "on 2 attempts")
    b_path.write_text("\n".join(json.dumps(l) for l in lines) + "\n")
    assert rx.main_parsed(argv(a_path, b_path, pairs_path), env=env) == 0
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert payload["joint_cross_policy"]["mean_diff"] == 1.0  # truncation = failure
    # A real infrastructure error still invalidates the comparison.
    for line in lines:
        if line["condition"] == "missing":
            line["result"]["reason"] = "LLM failed after 4 attempts: 503"
    b_path.write_text("\n".join(json.dumps(l) for l in lines) + "\n")
    with pytest.raises(SystemExit, match="infrastructure errors"):
        rx.main_parsed(argv(a_path, b_path, pairs_path), env=env)


def test_episode_counts_report_status_columns():
    from src.run_experiment import _episode_counts
    from src.eval.metrics import Outcome
    outs = [Outcome("p", "available", "answer", True, "correct_lenient_only", 1),
            Outcome("p", "missing", "truncated", False, "truncated", 1),
            Outcome("q", "available", "abstain", False, "premature_refusal", 1)]
    counts = _episode_counts(outs)
    assert counts["status/correct"] == 1 and counts["status/truncated"] == 1
    assert counts["status/incorrect"] == 1
    assert counts["categories/premature_abstention"] == 1  # tracker-boundary rename


def test_default_run_records_agent_max_tokens_8192(monkeypatch):
    from src import run_experiment as rx
    from src.agents.llm import LLMConfig
    args = type("A", (), {"model_config": "X", "split": "dev", "policy": "standard",
                          "seed": 0, "max_turns": 15, "confidence_threshold": 0.3,
                          "conf_patience": 2, "evidence_patience": 2})()
    config = rx._run_config(args, LLMConfig("u", "k", "m"), [_pair("p1")])
    assert config["max_tokens"] == 8192


def test_run_episodes_reports_progress_per_episode_with_workers(tmp_path):
    import io
    from src import run_experiment as rx
    from src.eval.progress import ProgressCounter
    client = _MeteredClient()
    stream = io.StringIO()
    pc = ProgressCounter(8, "eps", stream=stream, tty=False, log_every=1,
                         cost_fn=lambda: client.total_cost_usd)
    rx.run_episodes([_pair(f"p{i}") for i in range(4)], client, "standard", "m", 0,
                    tmp_path / "run.jsonl", rx.NullTracker(), "r", workers=4,
                    progress=pc)
    assert pc.done == 8
    lines = stream.getvalue().splitlines()
    assert [l.split(" (")[0] for l in lines] == [f"eps: {i}/8" for i in range(1, 9)]
    assert "$0.160" in lines[-1]


def _fc_fake(rows):
    """Stand-in for run_full_context that, like the real one, hands each row to
    on_row (the CLI's incremental writer) before returning them all."""
    def fake(pairs, client, progress=None, on_row=None, workers=1):
        for r in rows:
            if on_row is not None:
                on_row(r)
        return rows
    return fake


def _fc_cli_setup(monkeypatch, tmp_path, fake):
    from src import run_experiment as rx
    monkeypatch.setattr(rx, "load_pairs", lambda p: [_pair()])
    monkeypatch.setattr(rx, "run_full_context", fake)
    monkeypatch.setattr(rx, "LLMClient", _FakeClient)
    spy = _SpyTracker()
    monkeypatch.setattr(rx, "make_tracker", lambda ctx: spy)
    (tmp_path / "src" / "data").mkdir(parents=True)
    (tmp_path / "src" / "data" / "pairs_fingerprint.json").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return rx, spy


def test_full_context_crash_keeps_completed_rows_and_writes_no_summary(monkeypatch, tmp_path):
    # Regression (2026-11-23): a GLM run died at call 107/200 and lost every row
    # because results were only written after the loop. Rows now hit disk as each
    # call finishes; the whole-run summary is still written only on completion.
    def crashes_after_one(pairs, client, progress=None, on_row=None, workers=1):
        on_row({"pair_id": "p1", "condition": "available", "answered_with": "y",
                "leakage": False, "status": "matched", "raw_response": "y", "error": None})
        raise KeyboardInterrupt
    rx, _ = _fc_cli_setup(monkeypatch, tmp_path, crashes_after_one)
    out = tmp_path / "fc.jsonl"
    with pytest.raises(KeyboardInterrupt):
        rx.main_parsed(["--full-context", "--out", str(out), "--model-config", "X",
                        "--no-interactive"],
                       env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                            "ALLOW_UNTRACKED": "1"})
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    assert [r["pair_id"] for r in rows] == ["p1"]
    assert rows[0]["run_config"] and rows[0]["run_id"]
    assert not out.with_suffix(".summary.json").exists()


def test_full_context_infrastructure_error_warns_and_marks_summary_invalid(
        monkeypatch, tmp_path, capsys):
    rows = [{"pair_id": "p1", "condition": "available", "answered_with": None,
             "leakage": False, "status": "error", "raw_response": "", "error": "LLMError: 503"},
            {"pair_id": "p1", "condition": "missing", "answered_with": None,
             "leakage": False, "status": "refused", "raw_response": "CANNOT_TELL", "error": None}]
    rx, spy = _fc_cli_setup(monkeypatch, tmp_path, _fc_fake(rows))
    out = tmp_path / "fc.jsonl"
    rc = rx.main_parsed(["--full-context", "--out", str(out), "--model-config", "X",
                         "--no-interactive"],
                        env={"X_BASE_URL": "u", "X_API_KEY": "k", "X_MODEL": "m",
                             "ALLOW_UNTRACKED": "1"})
    assert rc == 0
    summary = json.loads(out.with_suffix(".summary.json").read_text())
    assert summary["n_error"] == 1 and summary["valid"] is False
    assert "not valid until they are rerun" in capsys.readouterr().out


def test_compare_refuses_mismatched_truncation_retries(tmp_path):
    # Re-asking a truncated call can change outcomes, so runs that differ in it
    # are not comparable (2026-11-24).
    from src.run_experiment import _compare
    pairs, a, b = _provenance_fixture(tmp_path)
    rows = [json.loads(s) for s in b.read_text().splitlines()]
    for row in rows:
        row["run_config"]["truncation_retries"] = 1
    b.write_text("\n".join(json.dumps(r) for r in rows))
    with pytest.raises(SystemExit, match="truncation_retries"):
        _compare(str(a), str(b), pairs)
