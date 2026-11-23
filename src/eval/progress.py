"""Live progress counter for long model-calling loops (display only).

Prints ``label: done/total (pct) | elapsed | ~ETA | $cost | tallies`` to
stderr. On a terminal the line is redrawn in place; when stderr is redirected
to a file (nohup, ``2> log``) it prints a new line every ``log_every`` items so
logs stay short. It never touches results, prompts or scoring.
"""
from __future__ import annotations

import sys
import threading
import time
from collections import Counter
from typing import Callable, TextIO


def _fmt_duration(seconds: float) -> str:
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m{s:02d}s"


class ProgressCounter:
    def __init__(self, total: int, label: str, *, stream: TextIO | None = None,
                 cost_fn: Callable[[], float] | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 log_every: int | None = None, tty: bool | None = None):
        self.total = total
        self.label = label
        self.stream = stream if stream is not None else sys.stderr
        self.cost_fn = cost_fn
        self.clock = clock
        self.started = clock()
        self.done = 0
        self.tallies: Counter = Counter()
        self.tty = (tty if tty is not None
                    else bool(getattr(self.stream, "isatty", lambda: False)()))
        self.log_every = log_every or max(1, total // 20)
        self._lock = threading.Lock()

    def line(self) -> str:
        elapsed = self.clock() - self.started
        pct = 100.0 * self.done / self.total if self.total else 100.0
        parts = [f"{self.label}: {self.done}/{self.total} ({pct:.0f}%)",
                 f"{_fmt_duration(elapsed)} elapsed"]
        if 0 < self.done < self.total:
            parts.append(f"~{_fmt_duration(elapsed / self.done * (self.total - self.done))} left")
        if self.cost_fn is not None:
            try:
                parts.append(f"${self.cost_fn():.3f}")
            except Exception:  # display only: never break a run over a cost read
                pass
        if self.tallies:
            parts.append(" ".join(f"{k}={v}" for k, v in sorted(self.tallies.items())))
        return " | ".join(parts)

    def update(self, n: int = 1, **tallies: int) -> None:
        with self._lock:
            self.done += n
            for key, value in tallies.items():
                if value:
                    self.tallies[key] += value
            finished = self.done >= self.total
            if self.tty:
                end = "\n" if finished else ""
                self.stream.write("\r\x1b[2K" + self.line() + end)
            elif finished or self.done % self.log_every == 0 or self.done == 1:
                self.stream.write(self.line() + "\n")
            self.stream.flush()

    def close(self) -> None:
        """End an in-place line early (e.g. an aborted run)."""
        with self._lock:
            if self.tty and self.done < self.total:
                self.stream.write("\n")
                self.stream.flush()
