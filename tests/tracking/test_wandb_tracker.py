import types
from src.tracking.run_context import build_run_context
from src.tracking.wandb_tracker import make_tracker, WandbTracker, NullTracker


def _ctx(monkeypatch, tmp_path):
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.setenv("WANDB_ENTITY", "my-team")
    # Ambient WANDB_MODE=disabled would make build_run_context refuse the run.
    monkeypatch.delenv("WANDB_MODE", raising=False)
    return build_run_context(model="m", provider="SAIL", policy="evidence",
                             split="dev", seed=0, params={}, defaults={},
                             timestamp="t", run_root=str(tmp_path))


def test_null_tracker_without_key(monkeypatch, tmp_path):
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    ctx = build_run_context(model="m", provider="SAIL", policy="evidence",
                            split="dev", seed=0, params={}, defaults={},
                            timestamp="t", run_root=str(tmp_path),
                            interactive=False)
    tracker = make_tracker(ctx)
    assert isinstance(tracker, NullTracker)
    tracker.log_episode(0, {})      # no-op, no crash
    tracker.log_summary({}, {})
    tracker.finish([])


def test_wandb_tracker_calls_through(monkeypatch, tmp_path):
    ctx = _ctx(monkeypatch, tmp_path)
    calls = {"log": [], "summary": {}, "artifact": None, "finished": False}

    fake = types.ModuleType("wandb")
    # Minimal fix: item assignment needs __setitem__ on the type, not an instance.
    class _Summary:
        def __setitem__(self, k, v):
            calls["summary"][k] = v
    fake.run = types.SimpleNamespace(summary=_Summary())
    fake.init = lambda **kw: calls.setdefault("init", kw)
    fake.log = lambda d, commit=True: calls["log"].append(d)
    fake.finish = lambda: calls.__setitem__("finished", True)

    class _Art:
        def __init__(self, name, type):
            self.files = []
        def add_file(self, p):
            import os
            if os.path.exists(p):
                self.files.append(p)
    fake.Artifact = _Art
    fake.log_artifact = lambda a: calls.__setitem__("artifact", a.files)

    monkeypatch.setitem(__import__("sys").modules, "wandb", fake)
    tracker = make_tracker(ctx)
    assert isinstance(tracker, WandbTracker)
    assert calls["init"]["project"] == "m"
    assert calls["init"]["entity"] == "my-team"
    assert calls["init"]["name"] == ctx.run_name
    assert calls["init"]["tags"] == ["evidence", "dev", "SAIL"]

    tracker.log_episode(3, {"episode": 3, "answered": 2})
    assert calls["log"] == [{"episode": 3, "answered": 2}]

    summary = {"n_pairs": 10,
               "by_condition": {"available": {"categories": {"premature_refusal": 2},
                                               "success_rate": 0.5,
                                               "mean_turns": 3.0},
                                "missing": {"categories": {"correct_abstention": 4},
                                            "success_rate": 0.4,
                                            "mean_turns": 2.0,
                                            "mean_turns_to_abstain": 2.0}},
               "within_condition_paired_ci": {"mean_diff": 0.1, "lo": 0.0, "hi": 0.2},
               "both_decisions_rate": 0.3}
    tracker.log_summary(summary, {"total_cost_usd": 1.5,
                                  "total_tokens_in": 10, "total_tokens_out": 5})
    assert calls["summary"]["n_pairs"] == 10
    assert calls["summary"]["available/premature_abstention"] == 2
    assert calls["summary"]["missing/correct_abstention"] == 4
    assert calls["summary"]["within_condition_paired_ci/lo"] == 0.0
    assert calls["summary"]["by_condition/missing/mean_turns_to_abstain"] == 2.0
    assert calls["summary"]["total_cost_usd"] == 1.5

    f = tmp_path / "res.jsonl"
    f.write_text("{}", encoding="utf-8")
    tracker.finish([str(f), str(tmp_path / "missing.json")])
    assert calls["artifact"] == [str(f)]  # missing file skipped
    assert calls["finished"] is True


def test_wandb_tracker_projects_policy_engagement(monkeypatch, tmp_path):
    ctx = _ctx(monkeypatch, tmp_path)
    logged = {}

    fake = types.ModuleType("wandb")
    class _Summary:
        def __setitem__(self, k, v):
            logged[k] = v
    fake.run = types.SimpleNamespace(summary=_Summary())
    fake.init = lambda **kw: None
    fake.log = lambda d, commit=True: None
    fake.finish = lambda: None
    fake.Artifact = object
    fake.log_artifact = lambda a: None
    monkeypatch.setitem(__import__("sys").modules, "wandb", fake)

    tracker = make_tracker(ctx)
    assert isinstance(tracker, WandbTracker)
    tracker.log_summary({"policy_engagement": {
        "n": 4,
        "mean_relations_noted": 2.0,
        "forced_abstain_rate": 0.5,
        "mean_reports_made": None,
    }}, {})
    assert logged["engagement/n"] == 4
    assert logged["engagement/mean_relations_noted"] == 2.0
    assert logged["engagement/forced_abstain_rate"] == 0.5
    assert "engagement/mean_reports_made" not in logged


def test_wandb_tracker_degrades_on_init_failure(monkeypatch, tmp_path):
    ctx = _ctx(monkeypatch, tmp_path)
    def boom():
        raise RuntimeError("no network")
    fake = types.ModuleType("wandb")
    fake.init = boom
    import sys
    monkeypatch.setitem(sys.modules, "wandb", fake)
    tracker = make_tracker(ctx)
    assert tracker.degraded is True
    tracker.log_episode(0, {})   # no crash
    tracker.finish([])


def test_wandb_tracker_degrades_mid_run(monkeypatch, tmp_path):
    ctx = _ctx(monkeypatch, tmp_path)
    calls = {"log": 0, "finished": False}

    def _log(d, commit=True):
        calls["log"] += 1
        raise RuntimeError("network blip")

    fake = types.ModuleType("wandb")
    fake.init = lambda **kw: None
    fake.log = _log
    fake.finish = lambda: calls.__setitem__("finished", True)
    fake.run = types.SimpleNamespace(summary=object())
    fake.Artifact = object
    fake.log_artifact = lambda a: None
    import sys
    monkeypatch.setitem(sys.modules, "wandb", fake)

    tracker = make_tracker(ctx)
    assert tracker.degraded is False
    tracker.log_episode(0, {"episode": 0})   # wandb.log raises -> degrade
    assert tracker.degraded is True
    assert calls["log"] == 1

    # Subsequent calls are no-ops: no further wandb calls, no crash.
    tracker.log_episode(1, {"episode": 1})
    tracker.log_summary({"n_pairs": 1}, {})
    tracker.finish([])
    assert calls["log"] == 1
    assert calls["finished"] is False



def test_full_context_rates_are_written_to_tracker_summary(monkeypatch, tmp_path):
    ctx = _ctx(monkeypatch, tmp_path)
    fake = types.ModuleType("wandb")
    fake.init = lambda **kw: None
    fake.run = types.SimpleNamespace(summary={})
    monkeypatch.setitem(__import__("sys").modules, "wandb", fake)
    tracker = make_tracker(ctx)
    tracker.log_summary({"full_context": {"leakage_rate": 0.5,
                         "by_condition": {"missing": {"n": 2, "matched_rate": 0.5}}}}, {})
    assert fake.run.summary["full_context/leakage_rate"] == 0.5
    assert fake.run.summary["full_context/missing/n"] == 2


def test_wandb_tracker_logs_lenient_primary_strict_and_kn_counts(monkeypatch, tmp_path):
    # Amendment 2026-11-22: the tracker boundary carries the primary/strict
    # pair, the per-cell status columns, and k/n for later intervals.
    from src.eval.report import aggregate, engagement_summary
    from src.eval.metrics import classify_episode
    from tests.eval.test_metrics import pair as make_pair
    ctx = _ctx(monkeypatch, tmp_path)
    fake = types.ModuleType("wandb")
    fake.init = lambda **kw: None
    fake.run = types.SimpleNamespace(summary={})
    monkeypatch.setitem(__import__("sys").modules, "wandb", fake)
    p = make_pair()

    def ep(action, answer=None, **kw):
        return dict({"action": action, "answer": answer, "reason": None,
                     "turns": 2, "trace": []}, **kw)
    outcomes = [classify_episode(p, "available", ep("answer", "north, Norway")),
                classify_episode(p, "missing", ep("truncated"))]
    summary = aggregate(outcomes, [p])
    summary["policy_engagement"] = engagement_summary(
        [ep("abstain", engagement={"reports_made": 3, "unreported_turns": 1,
                                   "forced_abstain": True})])
    make_tracker(ctx).log_summary(summary, {})
    logged = fake.run.summary
    assert logged["primary_metric"] == "lenient"
    assert logged["by_condition/available/success_rate"] == 1.0
    assert logged["by_condition/available/success_rate_strict"] == 0.0
    assert logged["both_decisions_rate_strict"] == 0.0
    assert logged["missing/status/truncated"] == 1
    assert logged["selective/answer_accuracy/k"] == 1
    assert logged["selective/forced_abstain/n"] == 1
    assert logged["support/correct_and_support_read"] == 0.0
    assert (logged["engagement/report_turns/k"], logged["engagement/report_turns/n"]) == (3, 4)
