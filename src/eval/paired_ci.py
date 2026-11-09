"""Paired bootstrap CI over per-pair (available success, missing success)."""
from __future__ import annotations
import random


def paired_bootstrap_ci(pairs: list[tuple[bool, bool]], n_boot: int = 10000,
                        alpha: float = 0.05, seed: int = 0) -> tuple[float, float, float]:
    n = len(pairs)
    diffs = [a - b for a, b in pairs]
    mean = sum(diffs) / n
    rng = random.Random(seed)
    boots = []
    for _ in range(n_boot):
        sample = [diffs[rng.randrange(n)] for _ in range(n)]
        boots.append(sum(sample) / n)
    boots.sort()
    lo = boots[int((alpha / 2) * n_boot)]
    hi = boots[min(n_boot - 1, int((1 - alpha / 2) * n_boot))]
    return mean, lo, hi
