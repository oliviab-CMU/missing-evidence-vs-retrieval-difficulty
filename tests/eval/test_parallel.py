import threading
import time

import pytest

from src.eval.parallel import call_cost, map_in_order


def test_results_in_input_order_even_when_completion_differs():
    done = []

    def fn(x):
        time.sleep(0.02 * (3 - x))
        return x * 10
    out = map_in_order([0, 1, 2, 3], fn, workers=4, on_result=done.append)
    assert out == [0, 10, 20, 30]
    assert done[0] == 30  # fastest finished first
    assert sorted(done) == out


def test_on_result_never_runs_concurrently():
    live, peak = [0], [0]
    lock = threading.Lock()

    def on_result(_):
        with lock:
            live[0] += 1
            peak[0] = max(peak[0], live[0])
        time.sleep(0.005)
        with lock:
            live[0] -= 1
    map_in_order(range(12), lambda x: x, workers=6, on_result=on_result)
    assert peak[0] == 1


def test_exception_propagates_after_completed_results_were_delivered():
    done = []

    def fn(x):
        if x == 2:
            raise KeyboardInterrupt
        return x
    with pytest.raises(KeyboardInterrupt):
        map_in_order([0, 1, 2], fn, workers=1, on_result=done.append)
    assert done == [0, 1]


def test_rejects_non_positive_workers():
    with pytest.raises(ValueError):
        map_in_order([1], lambda x: x, workers=0)


def test_call_cost_prefers_thread_local_spend():
    class C:
        thread_cost_usd = 0.5
        total_cost_usd = 9.0

    class Legacy:
        total_cost_usd = 2.0
    assert call_cost(C()) == 0.5
    assert call_cost(Legacy()) == 2.0
    assert call_cost(object()) == 0.0
