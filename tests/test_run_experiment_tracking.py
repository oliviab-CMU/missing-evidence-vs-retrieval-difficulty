"""Runner-level wiring tests: guard behavior and per-episode logging.
Mocks LLMClient/Harness minimally; never touches network or wandb."""
import json
import pytest
from src.pairs.schema import Twin, Paragraph, DecompositionStep, Pair


def _pair():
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
    return Pair(pair_id="p1", musique_id="m1", available=avail, missing=miss,
                split="dev", status="frozen")


class _FakeHarness:
    calls = []
    init_calls = 0
    def __init__(self, client, policy, **kw):
        _FakeHarness.init_calls += 1
        self.kw = kw
        self.episode_id = kw.get("episode_id")
    def run_episode(self, twin):
        _FakeHarness.calls.append(dict(self.kw, episode_id=self.episode_id))
        return {"action": "answer", "answer": "y", "reason": None,
                "turns": 1, "trace": [], "confidence_parse_failures": 0,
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


def _run(tmp_path, monkeypatch, argv, env=None):
    from src import run_experiment as rx
    _FakeHarness.calls = []
    _FakeHarness.init_calls = 0
    pairs_file = tmp_path / "p.jsonl"
    pairs_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(rx, "load_pairs", lambda p: [_pair()])
    monkeypatch.setattr(rx, "Harness", _FakeHarness)
    monkeypatch.setattr(rx, "LLMClient", _FakeClient)
    # Runner resolves the fingerprint/meta/out paths relative to cwd; keep the
    # audit gate satisfied inside tmp_path so no real data files are needed.
    (tmp_path / "src" / "data").mkdir(parents=True)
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
    assert len(artifacts) == 2
    assert artifacts[0] == str(out)
    assert "summary_dev_evidence.json" in artifacts[1]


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
