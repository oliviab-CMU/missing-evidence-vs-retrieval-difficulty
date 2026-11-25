import dataclasses
import json

import pytest

from src.agents.llm import LLMError
from src.eval import closed_book
from src.eval.closed_book import SYSTEM_PROMPT, run_closed_book, summarize_closed_book
from tests.eval.test_metrics import pair as make_pair
from tests.fakes import FakeLLM


def _reply(text):
    return {"role": "assistant", "content": text}


def test_one_call_per_pair_with_no_documents_and_no_tools():
    llm = FakeLLM([_reply("north")])
    rows = run_closed_book([make_pair()], llm)
    assert len(rows) == 1 and len(llm.calls) == 1
    call = llm.calls[0]
    assert call["tools"] is None
    assert call["messages"][0] == {"role": "system", "content": SYSTEM_PROMPT}
    # Only the question is sent: no paragraph text may leak into a closed-book call.
    user = call["messages"][1]["content"]
    assert user == "Question: q?" and "Norway" not in user


def test_classifies_match_unknown_and_wrong():
    llm = FakeLLM([_reply("North"), _reply("UNKNOWN."), _reply("south")])
    rows = run_closed_book([make_pair(), make_pair(), make_pair()], llm)
    assert [(r["strict"], r["unknown"]) for r in rows] == [(True, False), (False, True),
                                                           (False, False)]
    assert all(r["status"] == "ok" for r in rows)


def test_unknown_never_counts_as_lenient_match():
    # Containment matching must not credit the refusal token as an answer.
    p = make_pair()
    p = dataclasses.replace(p, available=dataclasses.replace(
        p.available, answer="Unknown Soldier", answer_aliases=[]))
    rows = run_closed_book([p], FakeLLM([_reply("UNKNOWN")]))
    assert rows[0]["unknown"] is True and rows[0]["lenient"] is False


def test_infrastructure_error_is_recorded_not_scored_as_not_memorized():
    class Boom(FakeLLM):
        def chat(self, *a, **k):
            raise LLMError("503")
    rows = run_closed_book([make_pair()], Boom([]))
    assert rows[0]["status"] == "error" and rows[0]["strict"] is None
    s = summarize_closed_book(rows)
    assert s["n_error"] == 1 and s["n_ok"] == 0 and s["strict"]["rate"] is None


def test_summary_rates_and_difficulty_split():
    hard = dataclasses.replace(make_pair(), pair_id="p2", hard=True)
    easy = dataclasses.replace(make_pair(), pair_id="p3", hard=False)
    rows = run_closed_book([hard, easy], FakeLLM([_reply("north"), _reply("south")]))
    s = summarize_closed_book(rows)
    assert s["strict"] == {"k": 1, "n": 2, "rate": 0.5}
    assert s["strict_by_difficulty"]["hard"] == {"k": 1, "n": 1, "rate": 1.0}
    assert s["strict_by_difficulty"]["easy"] == {"k": 0, "n": 1, "rate": 0.0}


def test_cli_refuses_existing_out(tmp_path, monkeypatch):
    pairs_file = tmp_path / "dev_pairs.jsonl"
    from src.pairs.schema import to_jsonl
    pairs_file.write_text(to_jsonl(make_pair()) + "\n")
    out = tmp_path / "cb.jsonl"
    out.write_text("x")
    monkeypatch.setenv("SAIL_BASE_URL", "http://fake.invalid")
    monkeypatch.setenv("SAIL_API_KEY", "fake")
    monkeypatch.setenv("SAIL_MODEL", "fake/model")
    monkeypatch.setattr("src.tracking.dotenv.load_dotenv", lambda *a, **k: None)
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        closed_book.main(["--pairs", str(pairs_file), "--out", str(out)])


def test_cli_writes_rows_and_summary_with_provenance(tmp_path, monkeypatch):
    from src.pairs.schema import to_jsonl
    pairs_file = tmp_path / "dev_pairs.jsonl"
    pairs_file.write_text(to_jsonl(make_pair()) + "\n")
    out = tmp_path / "cb.jsonl"
    monkeypatch.setenv("SAIL_BASE_URL", "http://fake.invalid")
    monkeypatch.setenv("SAIL_API_KEY", "fake")
    monkeypatch.setenv("SAIL_MODEL", "fake/model")
    monkeypatch.setattr("src.tracking.dotenv.load_dotenv", lambda *a, **k: None)
    fake = FakeLLM([_reply("north")])
    monkeypatch.setattr("src.agents.llm.LLMClient", lambda cfg: fake)
    assert closed_book.main(["--pairs", str(pairs_file), "--out", str(out)]) == 0
    row = json.loads(out.read_text().splitlines()[0])
    assert row["strict"] is True and row["run_config"]["model"] == "fake/model"
    assert len(row["run_config"]["pairs_sha256"]) == 64
    summary = json.loads(out.with_suffix(".summary.json").read_text())
    assert summary["strict"]["rate"] == 1.0 and summary["n_error"] == 0


def test_on_row_called_per_pair_including_errors():
    class FailSecond(FakeLLM):
        def chat(self, *a, **k):
            if len(self.calls) == 1:
                self.calls.append({})
                raise LLMError("503")
            return super().chat(*a, **k)
    seen = []
    pairs = [dataclasses.replace(make_pair(), pair_id=f"p{i}") for i in range(3)]
    rows = run_closed_book(pairs, FailSecond([_reply("north"), _reply("south")]),
                           on_row=lambda r: seen.append((r["pair_id"], r["status"])))
    assert seen == [("p0", "ok"), ("p1", "error"), ("p2", "ok")]
    assert [r["pair_id"] for r in rows] == ["p0", "p1", "p2"]


def test_cli_interrupted_run_keeps_completed_rows_and_writes_no_summary(tmp_path, monkeypatch):
    # Rows must be on disk as each call finishes, so a killed run loses only
    # the in-flight call; the summary (a whole-run statistic) is not written.
    from src.pairs.schema import to_jsonl
    pairs_file = tmp_path / "dev_pairs.jsonl"
    pairs_file.write_text("".join(
        to_jsonl(dataclasses.replace(make_pair(), pair_id=f"p{i}")) + "\n" for i in range(3)))
    monkeypatch.setenv("SAIL_BASE_URL", "http://fake.invalid")
    monkeypatch.setenv("SAIL_API_KEY", "fake")
    monkeypatch.setenv("SAIL_MODEL", "fake/model")
    monkeypatch.setattr("src.tracking.dotenv.load_dotenv", lambda *a, **k: None)
    out = tmp_path / "cb.jsonl"

    class DiesOnThird(FakeLLM):
        def chat(self, *a, **k):
            if len(self.calls) == 2:
                raise KeyboardInterrupt
            return super().chat(*a, **k)
    fake = DiesOnThird([_reply("north"), _reply("south")])
    monkeypatch.setattr("src.agents.llm.LLMClient", lambda cfg: fake)
    with pytest.raises(KeyboardInterrupt):
        closed_book.main(["--pairs", str(pairs_file), "--out", str(out)])
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    assert [r["pair_id"] for r in rows] == ["p0", "p1"]
    assert rows[0]["run_config"]["model"] == "fake/model"
    assert not out.with_suffix(".summary.json").exists()


def test_error_row_cost_includes_every_attempt():
    # last_cost_usd only saw the final attempt, so a truncated call (two full
    # generations) was under-counted.
    class TwoAttemptsThenFail(FakeLLM):
        def chat(self, *a, **k):
            self.thread_cost_usd += 0.002   # first attempt
            self.thread_cost_usd += 0.002   # re-ask
            self.last_cost_usd = 0.002
            raise LLMError("truncated twice")
    rows = run_closed_book([make_pair()], TwoAttemptsThenFail([]))
    assert rows[0]["status"] == "error" and abs(rows[0]["cost_usd"] - 0.004) < 1e-12


def test_workers_return_input_order_and_match_sequential():
    import time
    pairs = [dataclasses.replace(make_pair(), pair_id=f"p{i}") for i in range(6)]

    class Slow(FakeLLM):
        def chat(self, messages, *a, **k):
            time.sleep(0.01)
            return _reply("north")
    seq = run_closed_book(pairs, Slow([]))
    seen = []
    par = run_closed_book(pairs, Slow([]), workers=3,
                          on_row=lambda r: seen.append(r["pair_id"]))
    assert par == seq
    assert sorted(seen) == [f"p{i}" for i in range(6)]


def test_cli_records_call_settings_and_rejects_bad_workers(tmp_path, monkeypatch):
    from src.pairs.schema import to_jsonl
    pairs_file = tmp_path / "dev_pairs.jsonl"
    pairs_file.write_text(to_jsonl(make_pair()) + "\n")
    monkeypatch.setenv("SAIL_BASE_URL", "http://fake.invalid")
    monkeypatch.setenv("SAIL_API_KEY", "fake")
    monkeypatch.setenv("SAIL_MODEL", "fake/model")
    monkeypatch.setattr("src.tracking.dotenv.load_dotenv", lambda *a, **k: None)
    with pytest.raises(SystemExit):
        closed_book.main(["--pairs", str(pairs_file), "--workers", "0"])
    fake = FakeLLM([_reply("north")])
    monkeypatch.setattr("src.agents.llm.LLMClient", lambda cfg: fake)
    out = tmp_path / "cb.jsonl"
    assert closed_book.main(["--pairs", str(pairs_file), "--out", str(out),
                             "--workers", "2"]) == 0
    rc = json.loads(out.read_text().splitlines()[0])["run_config"]
    assert rc["workers"] == 2 and rc["truncation_retries"] == 0
    assert rc["timeout_s"] == 600.0 and rc["reasoning_effort"] is None


def _cb_env(monkeypatch):
    monkeypatch.setenv("SAIL_BASE_URL", "http://fake.invalid")
    monkeypatch.setenv("SAIL_API_KEY", "fake")
    monkeypatch.setenv("SAIL_MODEL", "fake/model")
    monkeypatch.setattr("src.tracking.dotenv.load_dotenv", lambda *a, **k: None)


def test_cli_resume_asks_only_unfinished_and_errored_pairs(tmp_path, monkeypatch):
    from src.pairs.schema import to_jsonl
    pairs_file = tmp_path / "dev_pairs.jsonl"
    pairs_file.write_text("".join(
        to_jsonl(dataclasses.replace(make_pair(), pair_id=f"p{i}")) + "\n" for i in range(4)))
    _cb_env(monkeypatch)
    out = tmp_path / "cb.jsonl"

    class Session1(FakeLLM):  # p0 ok, p1 503, killed on p2
        def chat(self, *a, **k):
            if len(self.calls) == 1:
                self.calls.append({})
                raise LLMError("503")
            if len(self.calls) == 2:
                raise KeyboardInterrupt
            return super().chat(*a, **k)
    monkeypatch.setattr("src.agents.llm.LLMClient",
                        lambda cfg: Session1([_reply("north")]))
    with pytest.raises(KeyboardInterrupt):
        closed_book.main(["--pairs", str(pairs_file), "--out", str(out)])
    assert [json.loads(l)["status"] for l in out.read_text().splitlines()] == ["ok", "error"]

    fake = FakeLLM([_reply("north")] * 3)
    monkeypatch.setattr("src.agents.llm.LLMClient", lambda cfg: fake)
    # workers may differ between sessions (wall-clock only).
    assert closed_book.main(["--pairs", str(pairs_file), "--resume", str(out),
                             "--workers", "2"]) == 0
    assert len(fake.calls) == 3  # p1 (errored), p2, p3; p0 is not re-asked
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    assert sorted(r["pair_id"] for r in rows) == ["p0", "p1", "p2", "p3"]
    assert all(r["status"] == "ok" for r in rows)
    assert len({json.dumps(r["run_config"], sort_keys=True) for r in rows}) == 1
    summary = json.loads(out.with_suffix(".summary.json").read_text())
    assert summary["n"] == 4 and summary["n_error"] == 0
    assert "503" in out.with_name(out.name + ".superseded.jsonl").read_text()
    with pytest.raises(SystemExit, match="already finished"):
        closed_book.main(["--pairs", str(pairs_file), "--resume", str(out)])


def test_cli_resume_refuses_different_pairs(tmp_path, monkeypatch):
    from src.pairs.schema import to_jsonl
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    a.write_text(to_jsonl(make_pair()) + "\n")
    b.write_text(to_jsonl(dataclasses.replace(make_pair(), pair_id="other")) + "\n")
    _cb_env(monkeypatch)
    out = tmp_path / "cb.jsonl"
    monkeypatch.setattr("src.agents.llm.LLMClient", lambda cfg: FakeLLM([_reply("x")]))
    closed_book.main(["--pairs", str(a), "--out", str(out)])
    out.with_suffix(".summary.json").unlink()  # pretend it was interrupted
    with pytest.raises(SystemExit, match="pairs_sha256"):
        closed_book.main(["--pairs", str(b), "--resume", str(out)])
