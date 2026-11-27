"""Small-sample statistics for paired binary outcomes (stdlib only).

Implements the reporting frozen in docs/METHODS.md, B4 Thresholds and statistics:

* Decision A: Clopper-Pearson one-sided lower bounds for engagement rates.
* Decision B: Wilson CIs per cell, exact + mid-p McNemar on paired outcomes,
  the paired risk difference with a Newcombe (1998, method 10) interval,
  Holm step-down adjustment, and exact McNemar power for the MDE statement.

All functions are pure. scipy is not a project dependency, so binomial tails
are summed exactly in log space and normal quantiles come from
``statistics.NormalDist``.

2x2 convention for paired outcomes (pair = one question pair)::

                    B success   B failure
    A success           a           b
    A failure           c           d

The risk difference is P(A success) - P(B success) = (b - c) / n.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from statistics import NormalDist
from typing import Optional, Sequence

__all__ = [
    "wilson_ci",
    "clopper_pearson_lower",
    "clopper_pearson_ci",
    "McNemarResult",
    "mcnemar",
    "newcombe_paired_diff_ci",
    "holm",
    "mcnemar_power",
    "mcnemar_midp_power",
    "mcnemar_min_pairs",
    "PairedComparison",
    "paired_comparison",
]


def _z(alpha: float) -> float:
    """Two-sided standard-normal critical value z_{1 - alpha/2}."""
    _check_alpha(alpha)
    return NormalDist().inv_cdf(1.0 - alpha / 2.0)


def _check_alpha(alpha: float) -> None:
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must be in (0, 1), got {alpha!r}")


def _check_kn(k: int, n: int) -> None:
    if isinstance(k, bool) or isinstance(n, bool) or not isinstance(k, int) or not isinstance(n, int):
        raise TypeError("k and n must be integers")
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"need 0 <= k <= n, got k={k}, n={n}")


def _binom_pmf(i: int, n: int, p: float) -> float:
    """Exact binomial pmf evaluated in log space (no overflow for large n)."""
    if p <= 0.0:
        return 1.0 if i == 0 else 0.0
    if p >= 1.0:
        return 1.0 if i == n else 0.0
    log_c = math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
    return math.exp(log_c + i * math.log(p) + (n - i) * math.log1p(-p))


def _binom_sf(k: int, n: int, p: float) -> float:
    """P(X >= k) for X ~ Bin(n, p)."""
    if k <= 0:
        return 1.0
    return min(1.0, sum(_binom_pmf(i, n, p) for i in range(k, n + 1)))


def _bisect(f, lo: float, hi: float, iters: int = 200) -> float:
    """Root of an increasing function f on [lo, hi]."""
    for _ in range(iters):
        mid = (lo + hi) / 2.0
        if f(mid) < 0.0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


# ---------------------------------------------------------------- intervals

def wilson_ci(k: int, n: int, alpha: float = 0.05) -> Optional[tuple[float, float]]:
    """Two-sided Wilson score interval for a binomial proportion k/n.

    Returns ``(lower, upper)`` clipped to [0, 1]; ``None`` when ``n == 0``
    (no observations, so no interval exists). k=0 gives lower 0.0 exactly and
    k=n gives upper 1.0 exactly.
    """
    _check_kn(k, n)
    if n == 0:
        return None
    z = _z(alpha)
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    lo = 0.0 if k == 0 else max(0.0, centre - half)
    hi = 1.0 if k == n else min(1.0, centre + half)
    return lo, hi


def clopper_pearson_lower(k: int, n: int, alpha: float = 0.05) -> float:
    """One-sided exact (Clopper-Pearson) lower confidence bound, level 1-alpha.

    Solves P(X >= k | p) = alpha for p. For k == n this is alpha ** (1/n)
    (16/16 -> 0.829; 160/160 -> 0.981). k == 0 gives 0.0. For a two-sided
    interval's lower end, call with alpha/2 (or use ``clopper_pearson_ci``).
    """
    _check_kn(k, n)
    _check_alpha(alpha)
    if n == 0:
        raise ValueError("n must be positive")
    if k == 0:
        return 0.0
    if k == n:
        return alpha ** (1.0 / n)
    # P(X >= k | p) increases in p.
    return _bisect(lambda p: _binom_sf(k, n, p) - alpha, 0.0, 1.0)


def clopper_pearson_ci(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Two-sided exact Clopper-Pearson interval (alpha/2 in each tail)."""
    _check_kn(k, n)
    lo = clopper_pearson_lower(k, n, alpha / 2.0)
    # Upper bound for k is 1 - lower bound for the n-k failures.
    hi = 1.0 - clopper_pearson_lower(n - k, n, alpha / 2.0)
    return lo, hi


# ---------------------------------------------------------------- McNemar

@dataclass(frozen=True)
class McNemarResult:
    b: int
    c: int
    p_exact: float  # exact conditional two-sided p (binomial on b + c, p=1/2)
    p_midp: float   # mid-p (Fagerland, Lydersen & Laake 2013)


def mcnemar(b: int, c: int) -> McNemarResult:
    """Exact conditional and mid-p two-sided McNemar tests on discordant counts.

    With n = b + c and k = min(b, c), X ~ Bin(n, 1/2):
      p_exact = min(1, 2 * P(X <= k))
      p_midp  = 2 * [P(X <= k) - P(X = k) / 2]
    When b + c == 0 there is no evidence either way: both p-values are 1.0.
    """
    for name, v in (("b", b), ("c", c)):
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise ValueError(f"{name} must be a non-negative integer, got {v!r}")
    n = b + c
    if n == 0:
        return McNemarResult(b, c, 1.0, 1.0)
    k = min(b, c)
    # Exact rational arithmetic: P(X = i) = C(n, i) / 2^n.
    total = 2 ** n
    cdf_num = sum(math.comb(n, i) for i in range(k + 1))
    pmf_num = math.comb(n, k)
    p_exact = min(1.0, 2 * cdf_num / total)
    p_midp = min(1.0, (2 * cdf_num - pmf_num) / total)
    return McNemarResult(b, c, p_exact, p_midp)


# ---------------------------------------------------------------- Newcombe

def newcombe_paired_diff_ci(a: int, b: int, c: int, d: int,
                            alpha: float = 0.05) -> Optional[tuple[float, float, float]]:
    """Paired risk difference (b - c)/n with Newcombe's (1998) method 10 CI.

    Square-and-add of the Wilson intervals of the two marginal proportions,
    with Newcombe's corrected phi (the Wilson intervals themselves carry no
    continuity correction; that would be method 11)::

        p1 = (a+b)/n, p2 = (a+c)/n, (l_i, u_i) = Wilson CI of p_i
        C = max(ad - bc - n/2, 0) if ad > bc else ad - bc
        phi = C / sqrt((a+b)(c+d)(a+c)(b+d)), 0 if any margin is 0
        L = D - sqrt((p1-l1)^2 - 2 phi (p1-l1)(u2-p2) + (u2-p2)^2)
        U = D + sqrt((u1-p1)^2 - 2 phi (u1-p1)(p2-l2) + (p2-l2)^2)

    Returns ``(diff, lower, upper)``; ``None`` when n == 0.
    """
    for name, v in (("a", a), ("b", b), ("c", c), ("d", d)):
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise ValueError(f"{name} must be a non-negative integer, got {v!r}")
    n = a + b + c + d
    if n == 0:
        return None
    p1 = (a + b) / n
    p2 = (a + c) / n
    l1, u1 = wilson_ci(a + b, n, alpha)
    l2, u2 = wilson_ci(a + c, n, alpha)
    margins = (a + b) * (c + d) * (a + c) * (b + d)
    # Newcombe's correction of phi's numerator: shrink a positive ad - bc by
    # n/2 (floored at 0); a negative ad - bc is used as is.
    num = a * d - b * c
    if num > 0:
        num = max(0.0, num - n / 2.0)
    phi = 0.0 if margins == 0 else num / math.sqrt(margins)
    diff = p1 - p2
    dl = (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2
    du = (u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2
    lower = max(-1.0, diff - math.sqrt(max(0.0, dl)))
    upper = min(1.0, diff + math.sqrt(max(0.0, du)))
    return diff, lower, upper


# ---------------------------------------------------------------- Holm

def holm(pvalues: Sequence[float]) -> list[float]:
    """Holm (1979) step-down adjusted p-values, in the input order.

    Sorted ascending p_(1..m): adj_(i) = max_{j<=i} min(1, (m - j + 1) p_(j)).
    Ties keep input order (stable sort); adjusted values are monotone in the
    raw values and never below them.
    """
    ps = [float(p) for p in pvalues]
    for p in ps:
        if not 0.0 <= p <= 1.0 or math.isnan(p):
            raise ValueError(f"p-values must lie in [0, 1], got {p!r}")
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (m - rank) * ps[idx]))
        adjusted[idx] = running
    return adjusted


# ---------------------------------------------------------------- power

def mcnemar_power(n_pairs: int, pi_discordant: float, prop_favoring: float,
                  alpha: float = 0.05, test: str = "midp") -> float:
    """Exact power of the two-sided McNemar test (unconditional on b + c).

    Each of ``n_pairs`` pairs is discordant with probability ``pi_discordant``;
    a discordant pair favors the intervention with probability
    ``prop_favoring``. Power = sum over m ~ Bin(n, pi_d) and b ~ Bin(m, q) of
    P(m, b) * 1[p(b, m - b) <= alpha], with ``test`` in {"midp", "exact"}.
    """
    if test not in ("midp", "exact"):
        raise ValueError("test must be 'midp' or 'exact'")
    if isinstance(n_pairs, bool) or not isinstance(n_pairs, int) or n_pairs < 0:
        raise ValueError("n_pairs must be a non-negative integer")
    for name, v in (("pi_discordant", pi_discordant), ("prop_favoring", prop_favoring)):
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"{name} must be in [0, 1]")
    _check_alpha(alpha)
    power = 0.0
    for m in range(n_pairs + 1):
        pm = _binom_pmf(m, n_pairs, pi_discordant)
        if pm == 0.0:
            continue
        k = _mcnemar_critical(m, alpha, test)
        if k < 0:
            continue
        # Rejection region: b <= k or b >= m - k (disjoint since k < m/2).
        reject = sum(_binom_pmf(b, m, prop_favoring) for b in range(k + 1))
        reject += sum(_binom_pmf(b, m, prop_favoring) for b in range(m - k, m + 1))
        power += pm * reject
    return min(1.0, power)


@lru_cache(maxsize=None)
def _mcnemar_critical(m: int, alpha: float, test: str) -> int:
    """Largest k with p(min(b, c) = k | b + c = m) <= alpha, or -1 if none.

    The two-sided p-value is increasing in k = min(b, c), so the rejection
    region is exactly {min(b, c) <= k}. Equivalent to calling ``mcnemar`` on
    every split, computed once per m.
    """
    k = -1
    for cand in range(m // 2 + 1):
        res = mcnemar(cand, m - cand)
        p = res.p_midp if test == "midp" else res.p_exact
        if p > alpha:
            break
        k = cand
    return k


def mcnemar_midp_power(n_pairs: int, pi_discordant: float, prop_favoring: float,
                       alpha: float = 0.05) -> float:
    """Exact power of the two-sided mid-p McNemar test (see ``mcnemar_power``)."""
    return mcnemar_power(n_pairs, pi_discordant, prop_favoring, alpha, test="midp")


def mcnemar_min_pairs(pi_discordant: float, prop_favoring: float,
                      target_power: float = 0.80, alpha: float = 0.05,
                      test: str = "midp", max_pairs: int = 2000) -> Optional[int]:
    """Smallest number of pairs whose exact McNemar power reaches ``target_power``.

    Discrete-test power is saw-toothed in n, so this is the first n reaching
    the target, not a guarantee for every larger n. Returns ``None`` if not
    reached by ``max_pairs``.
    """
    if not 0.0 < target_power < 1.0:
        raise ValueError("target_power must be in (0, 1)")
    for n in range(1, max_pairs + 1):
        if mcnemar_power(n, pi_discordant, prop_favoring, alpha, test) >= target_power:
            return n
    return None


# ---------------------------------------------------------------- paired helper

@dataclass(frozen=True)
class PairedComparison:
    n_pairs: int
    a: int  # both succeed
    b: int  # A succeeds, B fails
    c: int  # A fails, B succeeds
    d: int  # both fail
    mcnemar: McNemarResult
    risk_difference: float                  # P(A) - P(B) = (b - c)/n
    risk_difference_ci: tuple[float, float]  # Newcombe method 10
    rate_a: float
    rate_a_ci: tuple[float, float]           # Wilson
    rate_b: float
    rate_b_ci: tuple[float, float]           # Wilson
    alpha: float


def paired_comparison(policy_a: Sequence[tuple[str, bool]],
                      policy_b: Sequence[tuple[str, bool]],
                      alpha: float = 0.05) -> PairedComparison:
    """Paired 2x2 summary of two policies' per-pair binary outcomes.

    Each input is a sequence of ``(pair_id, success)`` aligned by position.
    Refuses (ValueError) empty, unequal-length, duplicate-id or misaligned
    inputs, and non-bool outcomes; it never re-sorts or drops pairs.
    """
    if len(policy_a) != len(policy_b):
        raise ValueError(f"unequal lengths: {len(policy_a)} vs {len(policy_b)}")
    if not policy_a:
        raise ValueError("no pairs to compare")
    seen: set[str] = set()
    a = b = c = d = 0
    for pos, ((id_a, ok_a), (id_b, ok_b)) in enumerate(zip(policy_a, policy_b)):
        if id_a != id_b:
            raise ValueError(f"misaligned pair_id at position {pos}: {id_a!r} vs {id_b!r}")
        if id_a in seen:
            raise ValueError(f"duplicate pair_id {id_a!r}")
        seen.add(id_a)
        if not isinstance(ok_a, bool) or not isinstance(ok_b, bool):
            raise TypeError(f"outcomes for pair {id_a!r} must be bool")
        if ok_a and ok_b:
            a += 1
        elif ok_a:
            b += 1
        elif ok_b:
            c += 1
        else:
            d += 1
    n = a + b + c + d
    diff, lo, hi = newcombe_paired_diff_ci(a, b, c, d, alpha)
    return PairedComparison(
        n_pairs=n, a=a, b=b, c=c, d=d,
        mcnemar=mcnemar(b, c),
        risk_difference=diff, risk_difference_ci=(lo, hi),
        rate_a=(a + b) / n, rate_a_ci=wilson_ci(a + b, n, alpha),
        rate_b=(a + c) / n, rate_b_ci=wilson_ci(a + c, n, alpha),
        alpha=alpha,
    )
