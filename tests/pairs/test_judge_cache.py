import json
from src.pairs.audit import JudgeClient
from src.pairs.judge_cache import CachedJudge


class _Judge(JudgeClient):
    def __init__(self):
        self.calls = 0
        self.total_cost_usd = 0.0
    def complete(self, system, user):
        self.calls += 1
        self.total_cost_usd += 0.01
        return json.dumps({"derivable": True, "answer": user})


def test_rerun_replays_cached_verdicts_without_judge_calls(tmp_path):
    path = tmp_path / "judge_cache.jsonl"
    first = CachedJudge(_Judge(), path, model="judge-a")
    raw = first.complete("GATE_1 sys", "q1")
    first.complete("GATE_1 sys", "q1")
    assert first.judge.calls == 1 and first.hits == 1 and first.misses == 1
    # A fresh process (e.g. after a crash) reads the cache from disk.
    second = CachedJudge(_Judge(), path, model="judge-a")
    assert second.complete("GATE_1 sys", "q1") == raw
    assert second.judge.calls == 0 and second.total_cost_usd == 0.0


def test_cache_key_covers_model_and_prompts(tmp_path):
    path = tmp_path / "judge_cache.jsonl"
    CachedJudge(_Judge(), path, model="judge-a").complete("GATE_1 sys", "q1")
    other_model = CachedJudge(_Judge(), path, model="judge-b")
    other_model.complete("GATE_1 sys", "q1")
    assert other_model.judge.calls == 1
    same_model = CachedJudge(_Judge(), path, model="judge-a")
    same_model.complete("GATE_2 sys", "q1")
    same_model.complete("GATE_1 sys", "q2")
    assert same_model.judge.calls == 2


def test_torn_last_line_is_ignored(tmp_path):
    path = tmp_path / "judge_cache.jsonl"
    CachedJudge(_Judge(), path, model="m").complete("s", "u")
    with path.open("a") as f:
        f.write('{"key": "trunc')
    judge = CachedJudge(_Judge(), path, model="m")
    judge.complete("s", "u")
    assert judge.judge.calls == 0


class _TruncJudge(_Judge):
    """Returns the truncation marker until `ok` is set (a larger budget)."""
    def __init__(self):
        super().__init__()
        self.ok = False
    def complete(self, system, user):
        from src.agents.llm import TRUNCATION_MARKER
        raw = super().complete(system, user)
        return raw if self.ok else TRUNCATION_MARKER


def test_truncated_reply_is_returned_but_never_cached(tmp_path):
    from src.agents.llm import TRUNCATION_MARKER
    path = tmp_path / "judge_cache.jsonl"
    judge = CachedJudge(_TruncJudge(), path, model="m")
    assert judge.complete("GATE_1 sys", "q1") == TRUNCATION_MARKER
    assert judge.truncated_not_cached == 1 and judge.misses == 1
    assert not path.exists() or "llm_truncated" not in path.read_text()
    # Same process: the next ask re-judges instead of replaying the cut.
    judge.judge.ok = True
    assert judge.complete("GATE_1 sys", "q1") != TRUNCATION_MARKER
    assert judge.judge.calls == 2
    assert judge.stats()["truncated_not_cached"] == 1


def test_truncated_records_on_disk_are_skipped_and_counted(tmp_path):
    # Caches written before this fix hold truncation markers; a re-run must
    # re-judge them, and the skip must be observable.
    from src.agents.llm import TRUNCATION_MARKER
    path = tmp_path / "judge_cache.jsonl"
    seed = CachedJudge(_Judge(), path, model="m")
    key = seed.key("GATE_1 sys", "q1")
    path.write_text(json.dumps({"key": key, "model": "m",
                                "raw": TRUNCATION_MARKER}) + "\n")
    judge = CachedJudge(_Judge(), path, model="m")
    assert judge.skipped_truncated == 1
    assert judge.stats()["skipped_truncated_on_load"] == 1
    assert judge.complete("GATE_1 sys", "q1") != TRUNCATION_MARKER
    assert judge.judge.calls == 1 and judge.hits == 0


def test_cache_key_covers_generation_config(tmp_path):
    # A reply produced under max_tokens=1024 (or another effort) must not be
    # replayed under a different budget.
    path = tmp_path / "judge_cache.jsonl"
    base = {"temperature": None, "max_tokens": 1024, "api_seed": None,
            "reasoning_effort": None, "use_max_completion_tokens": False}
    CachedJudge(_Judge(), path, model="m", config=base).complete("s", "u")
    for change in ({"max_tokens": 2048}, {"reasoning_effort": "high"},
                   {"use_max_completion_tokens": True}, {"temperature": 0.0},
                   {"api_seed": 7}):
        other = CachedJudge(_Judge(), path, model="m", config={**base, **change})
        other.complete("s", "u")
        assert other.judge.calls == 1, change
    same = CachedJudge(_Judge(), path, model="m", config=dict(base))
    same.complete("s", "u")
    assert same.judge.calls == 0


def test_config_is_read_off_wrapped_judge_cfg_without_credentials(tmp_path):
    from types import SimpleNamespace
    inner = _Judge()
    inner.cfg = SimpleNamespace(model="m", base_url="https://secret/v1",
                                api_key="sk-secret", temperature=None,
                                max_tokens=2048, api_seed=None,
                                reasoning_effort="high",
                                use_max_completion_tokens=True,
                                service_tier="flex")
    path = tmp_path / "judge_cache.jsonl"
    judge = CachedJudge(inner, path, model="m")
    assert judge.config["max_tokens"] == 2048
    assert judge.config["reasoning_effort"] == "high"
    assert judge.cfg is inner.cfg  # forwarded for judge_summary provenance
    judge.complete("s", "u")
    text = path.read_text()
    assert "sk-secret" not in text and "secret/v1" not in text
    assert json.loads(text)["config"]["max_tokens"] == 2048


def test_old_scheme_entries_no_longer_hit(tmp_path):
    # Pre-2026-11-22 keys were sha256([model, system, user]) with no config.
    # They stay on disk but intentionally miss (no config provenance).
    import hashlib
    path = tmp_path / "judge_cache.jsonl"
    old_key = hashlib.sha256(json.dumps(["m", "s", "u"]).encode()).hexdigest()
    path.write_text(json.dumps({"key": old_key, "model": "m", "raw": "{}"}) + "\n")
    judge = CachedJudge(_Judge(), path, model="m")
    judge.complete("s", "u")
    assert judge.judge.calls == 1 and judge.hits == 0
    assert path.read_text().splitlines()[0].startswith('{"key": "' + old_key)


def test_hit_reports_no_usage_miss_forwards_judge_usage(tmp_path):
    # Per-verdict judge_usage must survive caching: a replayed verdict spent no
    # tokens (None, like an offline gate) while a fresh call forwards the
    # wrapped judge's snapshot so the audit can account for it.
    class UsageJudge(_Judge):
        def __init__(self):
            super().__init__()
            self.last_usage = None
        def complete(self, system, user):
            self.last_usage = {"total_tokens": 7, "prompt_tokens": 6,
                               "completion_tokens": 1}
            return super().complete(system, user)

    path = tmp_path / "judge_cache.jsonl"
    judge = CachedJudge(UsageJudge(), path, model="m")
    judge.complete("GATE_1 sys", "q1")
    assert judge.last_usage == {"total_tokens": 7, "prompt_tokens": 6,
                                "completion_tokens": 1}
    judge.complete("GATE_1 sys", "q1")  # cache hit
    assert judge.last_usage is None
