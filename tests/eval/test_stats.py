"""Tests for src/eval/stats.py.

Reference values and their provenance:

* Decision doc = docs/METHODS.md, B4 Thresholds and statistics (2026-11-22). Its
  numbers are themselves computed, not quoted from a paper; we reproduce them.
* StatsDirect "Paired Proportions" help page (Armitage & Berry 1994 sputum
  example, 20/12/2/16): Newcombe score interval 0.056156 to 0.329207.
  https://statsdirect.co.uk/help/proportions/paired.htm
* PSI AIMS CAMIS "Confidence intervals for Paired Proportions in SAS"
  (cross-over example, 20/15/6/5): MOVER-Wilson (Newcombe) 0.002602 to 0.369943.
  https://psiaims.github.io/CAMIS/SAS/ci_for_paired_prop.html
  Both pages implement Newcombe's (1998) method 10 with the corrected phi.
  Newcombe's own Table II was not machine-readable, so it is NOT used here.
* Clopper-Pearson 5/10 = (0.187086, 0.812914): the standard exact interval
  printed by R's binom.test(5, 10); also checked here by the defining tail
  equations, which is an independent check.
* McNemar p-values: closed-form rational values (hand arithmetic over 2^n).
"""
from __future__ import annotations

import math

import pytest

from src.eval.stats import (
    McNemarResult,
    clopper_pearson_ci,
    clopper_pearson_lower,
    holm,
    mcnemar,
    mcnemar_midp_power,
    mcnemar_min_pairs,
    mcnemar_power,
    newcombe_paired_diff_ci,
    paired_comparison,
    wilson_ci,
)


# ------------------------------------------------------------------ Wilson

@pytest.mark.parametrize("n,half", [(16, 0.220), (32, 0.164), (160, 0.077), (200, 0.069)])
def test_wilson_half_width_matches_decision_doc(n, half):
    lo, hi = wilson_ci(n // 2, n)
    assert (hi - lo) / 2 == pytest.approx(half, abs=5e-4)
    assert (lo + hi) / 2 == pytest.approx(0.5)


def test_wilson_n_zero_returns_none():
    assert wilson_ci(0, 0) is None


def test_wilson_boundaries_exact():
    z = 1.959963984540054
    lo, hi = wilson_ci(0, 10)
    assert lo == 0.0
    assert hi == pytest.approx(z * z / (10 + z * z))  # closed form at k=0
    lo, hi = wilson_ci(10, 10)
    assert hi == 1.0
    assert lo == pytest.approx(10 / (10 + z * z))


def test_wilson_matches_score_test_inversion():
    # Independent check: endpoints solve |p_hat - p| = z sqrt(p(1-p)/n).
    k, n = 7, 23
    z = 1.959963984540054
    for p in wilson_ci(k, n):
        assert abs(k / n - p) == pytest.approx(z * math.sqrt(p * (1 - p) / n), rel=1e-9)


@pytest.mark.parametrize("k,n", [(-1, 5), (6, 5), (1, -1)])
def test_wilson_rejects_bad_counts(k, n):
    with pytest.raises(ValueError):
        wilson_ci(k, n)


# ------------------------------------------------------------------ Clopper-Pearson

def test_clopper_pearson_decision_doc_values():
    # Decision A: 16/16 -> one-sided 0.83 (two-sided 0.79); 160/160 -> 0.98.
    assert clopper_pearson_lower(16, 16) == pytest.approx(0.05 ** (1 / 16))
    assert round(clopper_pearson_lower(16, 16), 2) == 0.83
    assert round(clopper_pearson_ci(16, 16)[0], 2) == 0.79
    assert clopper_pearson_ci(16, 16)[1] == 1.0
    assert round(clopper_pearson_lower(160, 160), 2) == 0.98
    # 16/16 clears 0.8 one-sided (0.829) but not two-sided (0.794).
    assert clopper_pearson_ci(16, 16)[0] < 0.8 < clopper_pearson_lower(16, 16)


def test_clopper_pearson_known_interval_5_of_10():
    lo, hi = clopper_pearson_ci(5, 10)
    assert lo == pytest.approx(0.187086, abs=1e-6)
    assert hi == pytest.approx(0.812914, abs=1e-6)


def test_clopper_pearson_lower_solves_tail_equation():
    k, n, alpha = 13, 40, 0.05
    p = clopper_pearson_lower(k, n, alpha)
    tail = sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))
    assert tail == pytest.approx(alpha, abs=1e-10)


def test_clopper_pearson_edges():
    assert clopper_pearson_lower(0, 10) == 0.0
    assert clopper_pearson_ci(0, 10)[1] == pytest.approx(1 - 0.025 ** (1 / 10))
    with pytest.raises(ValueError):
        clopper_pearson_lower(0, 0)


# ------------------------------------------------------------------ McNemar

def test_mcnemar_exact_and_midp_closed_form():
    # b=1, c=7: n=8, P(X<=1)=9/256, P(X=1)=8/256.
    r = mcnemar(1, 7)
    assert r.p_exact == pytest.approx(18 / 256)
    assert r.p_midp == pytest.approx(10 / 256)
    # Symmetric in b, c.
    assert mcnemar(7, 1).p_exact == r.p_exact and mcnemar(7, 1).p_midp == r.p_midp


def test_mcnemar_midp_below_exact_and_balanced_is_one():
    r = mcnemar(6, 16)
    assert r.p_midp < r.p_exact
    assert mcnemar(5, 5) == McNemarResult(5, 5, 1.0, 1.0)


def test_mcnemar_no_discordant_pairs():
    assert mcnemar(0, 0) == McNemarResult(0, 0, 1.0, 1.0)


def test_mcnemar_all_one_direction():
    r = mcnemar(0, 10)
    assert r.p_exact == pytest.approx(2 / 1024)
    assert r.p_midp == pytest.approx(1 / 1024)


def test_mcnemar_rejects_negative():
    with pytest.raises(ValueError):
        mcnemar(-1, 3)


# ------------------------------------------------------------------ Newcombe

def test_newcombe_statsdirect_reference():
    diff, lo, hi = newcombe_paired_diff_ci(20, 12, 2, 16)
    assert diff == pytest.approx(0.2)
    assert lo == pytest.approx(0.056156, abs=1e-6)
    assert hi == pytest.approx(0.329207, abs=1e-6)


def test_newcombe_camis_reference():
    diff, lo, hi = newcombe_paired_diff_ci(20, 15, 6, 5)
    assert diff == pytest.approx(9 / 46)
    assert lo == pytest.approx(0.002602, abs=1e-6)
    assert hi == pytest.approx(0.369943, abs=1e-6)


def test_newcombe_phi_zero_is_square_and_add():
    # Independent check: a margin of zero forces phi=0, so the limits reduce
    # to plain square-and-add of the two Wilson intervals.
    a, b, c, d = 5, 4, 0, 0  # c+d = 0 -> phi = 0
    n = 9
    l1, u1 = wilson_ci(a + b, n)
    l2, u2 = wilson_ci(a + c, n)
    p1, p2 = (a + b) / n, (a + c) / n
    diff, lo, hi = newcombe_paired_diff_ci(a, b, c, d)
    assert lo == pytest.approx(p1 - p2 - math.hypot(p1 - l1, u2 - p2))
    assert hi == pytest.approx(p1 - p2 + math.hypot(u1 - p1, p2 - l2))


def test_newcombe_sign_and_bounds():
    diff, lo, hi = newcombe_paired_diff_ci(20, 2, 12, 16)  # mirror of StatsDirect
    assert diff == pytest.approx(-0.2)
    assert lo == pytest.approx(-0.329207, abs=1e-6)
    assert hi == pytest.approx(-0.056156, abs=1e-6)
    diff, lo, hi = newcombe_paired_diff_ci(0, 10, 0, 0)
    assert diff == 1.0 and hi == 1.0 and -1.0 <= lo < 1.0
    assert newcombe_paired_diff_ci(0, 0, 0, 0) is None


# ------------------------------------------------------------------ Holm

def test_holm_textbook_example_preserves_order():
    adj = holm([0.01, 0.04, 0.03, 0.005])
    assert adj == pytest.approx([0.03, 0.06, 0.06, 0.02])


def test_holm_monotone_capped_and_not_below_raw():
    raw = [0.2, 0.001, 0.5, 0.04, 0.04, 0.9, 0.012, 0.3]
    adj = holm(raw)
    assert all(x >= r for x, r in zip(adj, raw))
    assert max(adj) <= 1.0
    order = sorted(range(len(raw)), key=lambda i: raw[i])
    sorted_adj = [adj[i] for i in order]
    assert sorted_adj == sorted(sorted_adj)
    assert holm([]) == []
    assert holm([0.03]) == [0.03]


def test_holm_rejects_out_of_range():
    with pytest.raises(ValueError):
        holm([0.1, 1.2])


# ------------------------------------------------------------------ power

def _brute_force_power(n, pi_d, q, alpha, test):
    # Independent check: call mcnemar on every (m, b) cell.
    total = 0.0
    for m in range(n + 1):
        pm = math.comb(n, m) * pi_d**m * (1 - pi_d) ** (n - m)
        for b in range(m + 1):
            r = mcnemar(b, m - b)
            p = r.p_midp if test == "midp" else r.p_exact
            if p <= alpha:
                total += pm * math.comb(m, b) * q**b * (1 - q) ** (m - b)
    return total


@pytest.mark.parametrize("test", ["midp", "exact"])
def test_power_matches_brute_force(test):
    assert mcnemar_power(20, 0.4, 0.8, test=test) == pytest.approx(
        _brute_force_power(20, 0.4, 0.8, 0.05, test), rel=1e-12)


def test_power_decision_doc_values():
    # Decision B.6: pi_d=0.30, 85% favoring. mid-p 0.24 / 0.60; exact 0.12 / 0.49.
    assert mcnemar_midp_power(16, 0.30, 0.85) == pytest.approx(0.2350, abs=5e-4)
    assert mcnemar_midp_power(32, 0.30, 0.85) == pytest.approx(0.6009, abs=5e-4)
    assert mcnemar_power(16, 0.30, 0.85, test="exact") == pytest.approx(0.1228, abs=5e-4)
    assert mcnemar_power(32, 0.30, 0.85, test="exact") == pytest.approx(0.4905, abs=5e-4)
    assert round(mcnemar_midp_power(32, 0.30, 0.85), 2) == 0.60
    assert round(mcnemar_power(16, 0.30, 0.85, test="exact"), 2) == 0.12
    assert round(mcnemar_power(32, 0.30, 0.85, test="exact"), 2) == 0.49


def test_power_null_effect_is_at_most_alpha():
    assert mcnemar_midp_power(40, 0.5, 0.5) <= 0.05 + 0.01  # mid-p ~ nominal
    assert mcnemar_power(40, 0.5, 0.5, test="exact") <= 0.05


def test_min_pairs_65_percent_favoring():
    # Computed, not taken from the decision doc. The doc's "n~100 for 80%
    # power at ~65% favoring" is reproduced only when n counts DISCORDANT
    # pairs (pi_d = 1 -> 82; pi_d = 0.85 -> 101). At pi_d = 0.30 it is 287.
    assert mcnemar_min_pairs(1.0, 0.65) == 82
    assert mcnemar_min_pairs(0.30, 0.65) == 287
    assert mcnemar_midp_power(287, 0.30, 0.65) >= 0.80


def test_power_rejects_bad_test_name():
    with pytest.raises(ValueError):
        mcnemar_power(10, 0.3, 0.8, test="wald")


# ------------------------------------------------------------------ paired helper

def _rows(ids, outcomes):
    return list(zip(ids, outcomes))


def test_paired_comparison_counts_and_stats():
    ids = [f"q{i}" for i in range(10)]
    a_ok = [True, True, True, True, True, True, False, False, True, False]
    b_ok = [True, True, False, False, False, False, True, False, False, False]
    res = paired_comparison(_rows(ids, a_ok), _rows(ids, b_ok))
    assert (res.a, res.b, res.c, res.d, res.n_pairs) == (2, 5, 1, 2, 10)
    assert res.mcnemar == mcnemar(5, 1)
    diff, lo, hi = newcombe_paired_diff_ci(2, 5, 1, 2)
    assert res.risk_difference == pytest.approx(0.4) == pytest.approx(diff)
    assert res.risk_difference_ci == (lo, hi)
    assert res.rate_a == 0.7 and res.rate_a_ci == wilson_ci(7, 10)
    assert res.rate_b == 0.3 and res.rate_b_ci == wilson_ci(3, 10)


def test_paired_comparison_refuses_unequal_lengths():
    with pytest.raises(ValueError, match="unequal"):
        paired_comparison([("q1", True), ("q2", False)], [("q1", True)])


def test_paired_comparison_refuses_misaligned_ids():
    with pytest.raises(ValueError, match="misaligned"):
        paired_comparison([("q1", True), ("q2", False)], [("q2", False), ("q1", True)])


def test_paired_comparison_refuses_duplicates_empty_and_non_bool():
    with pytest.raises(ValueError, match="duplicate"):
        paired_comparison([("q1", True), ("q1", False)], [("q1", True), ("q1", False)])
    with pytest.raises(ValueError):
        paired_comparison([], [])
    with pytest.raises(TypeError):
        paired_comparison([("q1", 1)], [("q1", True)])
