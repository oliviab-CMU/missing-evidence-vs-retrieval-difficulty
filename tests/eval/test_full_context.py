import json
from src.eval.full_context import run_full_context
from tests.eval.test_metrics import pair as make_pair
from tests.fakes import FakeLLM

def test_missing_twin_answer_is_leakage():
    # model answers "north" given the FULL missing pool -> leakage
    llm = FakeLLM([{"role": "assistant", "content": "north"},
                    {"role": "assistant", "content": "north"}])
    out = run_full_context([make_pair()], llm)
    by_cond = {r["condition"]: r for r in out}
    assert by_cond["available"]["answered_with"] == "north"
    assert by_cond["available"]["leakage"] is False
    assert by_cond["missing"]["leakage"] is True
    assert by_cond["available"]["status"] == "matched"
    assert by_cond["available"]["raw_response"] == "north"


def test_available_failure_flagged_not_leakage():
    llm = FakeLLM([{"role": "assistant", "content": "no idea"},
                    {"role": "assistant", "content": "still no idea"}])
    out = run_full_context([make_pair()], llm)
    assert out[0]["leakage"] is False and out[0]["answered_with"] is None


def test_status_distinguishes_refused_wrong_and_matched():
    # I9: all three used to collapse to answered_with=None.
    llm = FakeLLM([{"role": "assistant", "content": "CANNOT_TELL"},     # available: refused
                    {"role": "assistant", "content": "I cannot answer that."},  # missing: refused
                    {"role": "assistant", "content": "south"},          # available: wrong
                    {"role": "assistant", "content": "north"}])         # missing: matched (leak)
    results = run_full_context([make_pair(), make_pair()], llm)
    statuses = [(r["condition"], r["status"]) for r in results]
    assert statuses == [("available", "refused"), ("missing", "refused"),
                        ("available", "wrong"), ("missing", "matched")]
    assert results[0]["answered_with"] is None
    assert results[2]["answered_with"] is None and results[2]["raw_response"] == "south"
    assert results[3]["leakage"] is True


def test_missing_leakage_denominator_excludes_available_twins():
    from src.eval.full_context import summarize_full_context
    rows = [{"condition": c, "status": "matched"} for c in ("available", "missing")]
    summary = summarize_full_context(rows)
    assert summary["leakage_rate"] == 1.0
    assert summary["by_condition"]["available"]["n"] == 1
    assert summarize_full_context([])["leakage_rate"] is None


def test_truncation_is_recorded_as_failure_and_run_continues():
    # Regression (2026-11-23): one LLMTruncationError at call 107/200 aborted the
    # whole GLM control. Truncation is a failure (2026-11-18 amendment): never
    # matched or leakage, even if the partial text contains the gold answer.
    from src.agents.llm import LLMTruncationError

    class TruncatesFirst(FakeLLM):
        def chat(self, messages, *a, **k):
            if not self.calls:
                self.calls.append({"messages": messages})
                raise LLMTruncationError("completion truncated", partial_content="north is")
            return super().chat(messages, *a, **k)
    llm = TruncatesFirst([{"role": "assistant", "content": "north"}])
    seen = []
    out = run_full_context([make_pair()], llm, on_row=seen.append)
    assert [r["status"] for r in out] == ["truncated", "matched"]
    t = out[0]
    assert t["answered_with"] is None and t["leakage"] is False
    assert t["raw_response"] == "north is" and "LLMTruncationError" in t["error"]
    assert out[1]["error"] is None
    assert seen == out


def test_missing_twin_truncation_containing_gold_is_not_leakage():
    from src.agents.llm import LLMTruncationError

    class TruncatesMissing(FakeLLM):
        def chat(self, messages, *a, **k):
            if len(self.calls) == 1:
                self.calls.append({"messages": messages})
                raise LLMTruncationError("cut", partial_content="north")
            return super().chat(messages, *a, **k)
    out = run_full_context([make_pair()], TruncatesMissing(
        [{"role": "assistant", "content": "CANNOT_TELL"}]))
    missing = [r for r in out if r["condition"] == "missing"][0]
    assert missing["status"] == "truncated" and missing["leakage"] is False


def test_infrastructure_error_recorded_and_excluded_from_rates():
    from src.agents.llm import LLMError
    from src.eval.full_context import summarize_full_context

    class FailsFirst(FakeLLM):
        def chat(self, messages, *a, **k):
            if not self.calls:
                self.calls.append({"messages": messages})
                raise LLMError("503")
            return super().chat(messages, *a, **k)
    out = run_full_context([make_pair()], FailsFirst([{"role": "assistant", "content": "CANNOT_TELL"}]))
    assert [r["status"] for r in out] == ["error", "refused"]
    s = summarize_full_context(out)
    assert s["n_error"] == 1 and s["valid"] is False
    avail = s["by_condition"]["available"]
    assert avail["n"] == 1 and avail["n_scored"] == 0 and avail["matched_rate"] is None
    assert s["by_condition"]["missing"]["refused_rate"] == 1.0


def test_summary_counts_truncated_as_failure_in_denominator():
    from src.eval.full_context import summarize_full_context
    rows = [{"condition": "available", "status": "matched"},
            {"condition": "available", "status": "truncated"},
            {"condition": "missing", "status": "refused"}]
    s = summarize_full_context(rows)
    avail = s["by_condition"]["available"]
    assert avail["matched_rate"] == 0.5 and avail["truncated_rate"] == 0.5
    assert s["valid"] is True and s["n_error"] == 0


def test_lenient_is_primary_and_strict_is_reported_alongside():
    # Regression (2026-11-24): the control scored strict only, so DeepSeek's
    # verbose-but-correct answers ("Madonna was born on **August 16, 1958**.") counted as wrong
    # (62% vs 97% lenient on dev). Lenient is primary per the 2026-11-22 amendment.
    from src.eval.full_context import summarize_full_context
    llm = FakeLLM([{"role": "assistant", "content": "It is north, I think."},  # available
                    {"role": "assistant", "content": "CANNOT_TELL"}])         # missing
    out = run_full_context([make_pair()], llm)
    avail = out[0]
    assert avail["status"] == "matched" and avail["strict_matched"] is False
    assert avail["answered_with"] == "It is north, I think."
    s = summarize_full_context(out)
    assert s["by_condition"]["available"]["matched_rate"] == 1.0
    assert s["by_condition"]["available"]["strict_matched_rate"] == 0.0
    assert s["leakage_rate"] == 0.0 and s["strict_leakage_rate"] == 0.0


def test_missing_twin_lenient_match_is_leakage_even_when_strict_misses():
    llm = FakeLLM([{"role": "assistant", "content": "CANNOT_TELL"},
                    {"role": "assistant", "content": "It is north, I think."}])
    missing = run_full_context([make_pair()], llm)[1]
    assert missing["leakage"] is True and missing["strict_leakage"] is False


def test_rows_record_their_own_cost_for_the_cost_tool():
    # Regression (2026-11-24): full-context rows carried no cost field, so
    # `python -m src.eval.cost` reported $0 for a real paid run.
    from src.eval.cost import run_cost

    class Priced(FakeLLM):
        def chat(self, *a, **k):
            self.thread_cost_usd += 0.01  # per-thread, as LLMClient records it
            return super().chat(*a, **k)
    out = run_full_context([make_pair()], Priced([{"role": "assistant", "content": "north"},
                                                  {"role": "assistant", "content": "CANNOT_TELL"}]))
    assert [round(r["episode_cost_usd"], 6) for r in out] == [0.01, 0.01]
    c = run_cost(out)
    assert round(c["cost_usd"], 6) == 0.02 and c["method"] != "legacy_final_running_total"


def test_workers_keep_input_order_and_per_row_cost():
    import dataclasses
    import threading
    import time

    class Concurrent(FakeLLM):
        """Slower for p0 so completion order differs from input order. Each
        call costs 0.01 on its own thread."""
        def __init__(self):
            super().__init__([])
            self.lock = threading.Lock()
            self.live = 0
            self.max_live = 0

        def chat(self, messages, *a, **k):
            with self.lock:
                self.live += 1
                self.max_live = max(self.max_live, self.live)
            time.sleep(0.05 if "q0?" in messages[0]["content"] else 0.0)
            self.thread_cost_usd += 0.01
            with self.lock:
                self.live -= 1
            return {"role": "assistant", "content": "north"}

    pairs = []
    for i in range(4):
        p = make_pair()
        pairs.append(dataclasses.replace(
            p, pair_id=f"p{i}",
            available=dataclasses.replace(p.available, question=f"q{i}?"),
            missing=dataclasses.replace(p.missing, question=f"q{i}?")))
    llm = Concurrent()
    seen = []
    out = run_full_context(pairs, llm, on_row=seen.append, workers=4)
    assert [(r["pair_id"], r["condition"]) for r in out] == [
        (f"p{i}", c) for i in range(4) for c in ("available", "missing")]
    assert llm.max_live > 1
    assert seen[0]["pair_id"] != "p0"  # rows are persisted in completion order
    assert all(abs(r["episode_cost_usd"] - 0.01) < 1e-9 for r in out)


def test_done_rows_are_not_reasked_and_keep_input_order():
    import dataclasses
    p0, p1 = (dataclasses.replace(make_pair(), pair_id=f"p{i}") for i in range(2))
    done = [{"pair_id": "p0", "condition": "missing", "status": "refused", "leakage": False}]
    llm = FakeLLM([{"role": "assistant", "content": "north"}] * 3)
    seen = []
    out = run_full_context([p0, p1], llm, done_rows=done, on_row=seen.append)
    assert len(llm.calls) == 3 and len(seen) == 3  # done row: no call, no write
    assert [(r["pair_id"], r["condition"]) for r in out] == [
        ("p0", "available"), ("p0", "missing"), ("p1", "available"), ("p1", "missing")]
    assert out[1] is done[0]
