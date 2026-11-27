"""Cross-policy paired CI: per-pair success differences between two policies (spec Decision 5)."""
from src.eval.paired_ci import paired_bootstrap_ci
from src.eval.metrics import PRIMARY_METRIC
from src.eval.stats import paired_comparison

# Per-episode success flag for each metric. "lenient" is PRIMARY (amendment
# 2026-11-22: Outcome.success is the lenient flag); "strict" is the secondary
# reported everywhere; "exhausted_as_abstain" (turn-cap exhaustion on a
# missing twin counted as abstaining) is a descriptive sensitivity.
_METRIC_FIELDS = {"lenient": "success", "strict": "success_strict",
                  "exhausted_as_abstain": "success_exhausted_as_abstain"}


def _field(metric: str) -> str:
    if metric not in _METRIC_FIELDS:
        raise ValueError("unknown success metric")
    return _METRIC_FIELDS[metric]


def cross_policy_ci(a: list, b: list, condition: str, n_boot: int = 10000,
                    seed: int = 0, metric: str = PRIMARY_METRIC) -> dict:
    """`a` and `b` are Outcome lists for the two policies (any conditions mixed);
    returns the paired CI of per-pair success differences (a - b) on `condition`.

    ``metric`` selects the per-episode success flag (see ``_METRIC_FIELDS``).
    """
    field = _field(metric)
    for outcomes in (a, b):
        keys = [(o.pair_id, o.condition) for o in outcomes]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate pair/condition outcomes")
    da = {o.pair_id: getattr(o, field, False) for o in a if o.condition == condition}
    db = {o.pair_id: getattr(o, field, False) for o in b if o.condition == condition}
    common = sorted(set(da) & set(db))
    dropped = len(set(da) ^ set(db))
    paired = [(da[p], db[p]) for p in common]
    if not paired:
        return {"condition": condition, "n_pairs": 0, "dropped_pairs": dropped,
                "mean_diff": 0.0, "lo": 0.0, "hi": 0.0}
    # paired_bootstrap_ci takes [(success_a, success_b)] and diffs internally (a - b)
    mean, lo, hi = paired_bootstrap_ci(paired, n_boot=n_boot, seed=seed)
    return {"condition": condition, "n_pairs": len(common),
            "dropped_pairs": dropped, "mean_diff": mean, "lo": lo, "hi": hi}


def joint_policy_ci(a, b, n_boot=10000, seed=0, metric: str = PRIMARY_METRIC):
    """Bootstrap the difference in BOTH-twin success, resampling question pairs."""
    field = _field(metric)

    def joint(outcomes):
        grouped = {}
        for o in outcomes:
            conditions = grouped.setdefault(o.pair_id, {})
            if o.condition in conditions:
                raise ValueError("duplicate pair/condition outcomes")
            conditions[o.condition] = getattr(o, field, False)
        return {pid: all(c.values()) for pid, c in grouped.items()
                if set(c) == {"available", "missing"}}
    da, db = joint(a), joint(b)
    ids = sorted(da.keys() & db.keys())
    stats = paired_bootstrap_ci([(da[p], db[p]) for p in ids], n_boot=n_boot, seed=seed) if ids else (None, None, None)
    return {"metric": ("both_decisions_rate" if metric == PRIMARY_METRIC
                       else f"both_decisions_rate_{metric}"),
            "n_pairs": len(ids),
            "dropped_pairs": len(da.keys() ^ db.keys()),
            "mean_diff": stats[0], "lo": stats[1], "hi": stats[2]}


# --- paired inference (docs/METHODS.md, B4 Thresholds and statistics, Decision B) ---

def _per_pair(outcomes, field: str, condition: str | None) -> dict:
    """pair_id -> success flag; ``condition=None`` gives the joint (both twins) flag."""
    grouped = {}
    for o in outcomes:
        conditions = grouped.setdefault(o.pair_id, {})
        if o.condition in conditions:
            raise ValueError("duplicate pair/condition outcomes")
        conditions[o.condition] = bool(getattr(o, field, False))
    if condition is None:
        return {pid: c["available"] and c["missing"] for pid, c in grouped.items()
                if set(c) == {"available", "missing"}}
    return {pid: c[condition] for pid, c in grouped.items() if condition in c}


def paired_test(a, b, condition: str | None = None, metric: str = PRIMARY_METRIC,
                alpha: float = 0.05) -> dict:
    """Exact paired inference for policy A vs B, aligned by pair_id.

    ``condition=None`` is the joint both-decisions outcome. Refuses (ValueError)
    when the two policies do not cover the same pairs: nothing is dropped.
    Leads with mid-p McNemar; reports the exact p, the paired risk difference
    (A - B) with its Newcombe (method 10) CI and per-arm Wilson CIs.
    """
    field = _field(metric)
    da, db = _per_pair(a, field, condition), _per_pair(b, field, condition)
    if set(da) != set(db):
        raise ValueError("paired test requires identical pair coverage")
    ids = sorted(da)
    if not ids:
        raise ValueError("no pairs to compare")
    r = paired_comparison([(p, da[p]) for p in ids], [(p, db[p]) for p in ids], alpha=alpha)
    return {"outcome": condition or "both_decisions", "metric": metric,
            "n_pairs": r.n_pairs,
            "mcnemar_midp_p": r.mcnemar.p_midp,
            "mcnemar_exact_p": r.mcnemar.p_exact,
            "risk_difference": r.risk_difference,
            "risk_difference_ci": list(r.risk_difference_ci),
            "risk_difference_ci_method": "newcombe_method_10_95",
            "table": {"a_success_b_success": r.a, "a_success_b_failure": r.b,
                      "a_failure_b_success": r.c, "a_failure_b_failure": r.d},
            "arm_a": {"k": r.a + r.b, "n": r.n_pairs, "rate": r.rate_a,
                      "wilson_95": list(r.rate_a_ci)},
            "arm_b": {"k": r.a + r.c, "n": r.n_pairs, "rate": r.rate_b,
                      "wilson_95": list(r.rate_b_ci)}}


def paired_inference(a, b, alpha: float = 0.05) -> dict:
    """Paired tests under the lenient primary and the strict secondary, for the
    joint both-decisions outcome and each condition."""
    return {metric: {"both_decisions": paired_test(a, b, None, metric, alpha),
                     "available": paired_test(a, b, "available", metric, alpha),
                     "missing": paired_test(a, b, "missing", metric, alpha)}
            for metric in (PRIMARY_METRIC, "strict")}


DEGENERATE_LABEL = ("SENSITIVITY ANALYSIS ONLY: excludes pairs reviewed as degenerate "
                    "(hop-1 answer is the final answer; src/eval/pair_annotations.json); "
                    "the primary `paired` block keeps every pair")


def degenerate_sensitivity(a, b, degenerate_ids, alpha: float = 0.05) -> dict:
    """Paired joint both-decisions test with the reviewed degenerate pairs
    removed (spec amendment 2026-11-23). Lenient primary, strict beside it.
    The primary ``paired`` inference and ``src.eval.contrasts`` are unaffected.
    """
    excluded = set(degenerate_ids)
    a_kept = [o for o in a if o.pair_id not in excluded]
    b_kept = [o for o in b if o.pair_id not in excluded]
    present = {o.pair_id for o in a} | {o.pair_id for o in b}
    n_pairs = len({o.pair_id for o in a_kept})
    tests = ({metric: paired_test(a_kept, b_kept, None, metric, alpha)
              for metric in (PRIMARY_METRIC, "strict")} if n_pairs else None)
    return {"label": DEGENERATE_LABEL, "metric": PRIMARY_METRIC,
            "n_pairs": n_pairs,
            "excluded_pair_ids": sorted(excluded & present),
            "both_decisions": tests[PRIMARY_METRIC] if tests else None,
            "both_decisions_strict": tests["strict"] if tests else None}
