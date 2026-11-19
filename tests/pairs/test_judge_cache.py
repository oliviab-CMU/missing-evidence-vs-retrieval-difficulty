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
