"""Ordered, optionally concurrent map for per-call diagnostics (closed-book,
full-context). Each item is one independent model call, so items may run on a
thread pool; results come back in input order regardless of completion order.

``on_result(result)`` runs under a lock as each item finishes (completion
order), so callers can append rows to a file and update a progress counter
without interleaving. The LLM client is thread-safe (per-thread call stats,
locked totals), which is what ``--workers`` for episodes already relies on.
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor


def map_in_order(items, fn, *, workers: int = 1, on_result=None) -> list:
    if workers < 1:
        raise ValueError("workers must be positive")
    items = list(items)
    lock = threading.Lock()

    def run(item):
        result = fn(item)
        if on_result is not None:
            with lock:
                on_result(result)
        return result

    if workers == 1 or len(items) <= 1:
        return [run(item) for item in items]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        # map() yields in input order; an exception in fn propagates here
        # (KeyboardInterrupt/crash keeps rows already passed to on_result).
        return list(pool.map(run, items))


def call_cost(llm) -> float:
    """This thread's cumulative spend on ``llm`` (fallback: the shared running
    total, for test doubles). Diff it around one call to get that call's cost,
    including truncation retries and attempts that later raised, and stay
    correct when other threads share the client."""
    value = getattr(llm, "thread_cost_usd", None)
    if value is None:
        value = getattr(llm, "total_cost_usd", 0.0)
    return value or 0.0
