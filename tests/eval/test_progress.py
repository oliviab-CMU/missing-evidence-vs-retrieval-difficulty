import io

from src.eval.closed_book import run_closed_book
from src.eval.full_context import run_full_context
from src.eval.progress import ProgressCounter
from tests.eval.test_metrics import pair as make_pair
from tests.fakes import FakeLLM


class _Clock:
    def __init__(self):
        self.t = 0.0
    def __call__(self):
        return self.t


def _reply(text):
    return {"role": "assistant", "content": text}


def test_line_shows_count_percent_eta_cost_and_tallies():
    clock = _Clock()
    out = io.StringIO()
    pc = ProgressCounter(4, "run", stream=out, clock=clock, cost_fn=lambda: 0.0123,
                         tty=False)
    clock.t = 30
    pc.update(errors=1, truncated=0)
    line = pc.line()
    assert "run: 1/4 (25%)" in line
    assert "0m30s elapsed" in line and "~1m30s left" in line
    assert "$0.012" in line
    # Zero-valued tallies are not shown; nonzero ones are.
    assert "errors=1" in line and "truncated" not in line


def test_tty_redraws_in_place_and_ends_with_newline():
    out = io.StringIO()
    pc = ProgressCounter(2, "x", stream=out, clock=_Clock(), tty=True)
    pc.update()
    assert out.getvalue().startswith("\r") and not out.getvalue().endswith("\n")
    pc.update()
    assert out.getvalue().endswith("\n") and "x: 2/2 (100%)" in out.getvalue()


def test_non_tty_logs_sparse_lines():
    out = io.StringIO()
    pc = ProgressCounter(100, "x", stream=out, clock=_Clock(), tty=False)
    for _ in range(100):
        pc.update()
    lines = out.getvalue().splitlines()
    # first item, every 5%, and the final line: not one line per item
    assert len(lines) == 21
    assert lines[-1].startswith("x: 100/100 (100%)")


def test_cost_read_failure_never_breaks_a_run():
    def boom():
        raise RuntimeError("no cost")
    pc = ProgressCounter(1, "x", stream=io.StringIO(), cost_fn=boom, tty=False)
    pc.update()
    assert pc.done == 1


def test_close_terminates_an_unfinished_tty_line():
    out = io.StringIO()
    pc = ProgressCounter(3, "x", stream=out, clock=_Clock(), tty=True)
    pc.update()
    pc.close()
    assert out.getvalue().endswith("\n")


def test_full_context_counts_both_twins_and_tallies_leakage():
    pc = ProgressCounter(2, "fc", stream=io.StringIO(), tty=False)
    out = run_full_context([make_pair()], FakeLLM([_reply("north"), _reply("north")]),
                           progress=pc)
    assert pc.done == 2 == len(out)
    assert pc.tallies == {"available_matched": 1, "missing_leak": 1}


def test_full_context_results_unchanged_by_progress():
    a = run_full_context([make_pair()], FakeLLM([_reply("north"), _reply("CANNOT_TELL")]))
    b = run_full_context([make_pair()], FakeLLM([_reply("north"), _reply("CANNOT_TELL")]),
                         progress=ProgressCounter(2, "fc", stream=io.StringIO(), tty=False))
    assert a == b


def test_closed_book_counts_pairs_and_errors():
    pc = ProgressCounter(3, "cb", stream=io.StringIO(), tty=False)
    # Third call raises (FakeLLM runs out of scripted replies): recorded as error.
    rows = run_closed_book([make_pair(), make_pair(), make_pair()],
                           FakeLLM([_reply("North"), _reply("UNKNOWN")]), progress=pc)
    assert pc.done == 3 == len(rows)
    assert pc.tallies == {"strict": 1, "unknown": 1, "error": 1}
