"""Cross-policy paired CI: per-pair success differences between two policies (spec Decision 5)."""
from src.eval.paired_ci import paired_bootstrap_ci


def cross_policy_ci(a: list, b: list, condition: str, n_boot: int = 10000,
                    seed: int = 0, metric: str = "strict") -> dict:
    """`a` and `b` are Outcome lists for the two policies (any conditions mixed);
    returns the paired CI of per-pair success differences (a - b) on `condition`.

    ``metric`` selects the per-episode success flag: ``"strict"`` (primary) uses
    ``Outcome.success``; ``"lenient"`` (descriptive) uses
    ``Outcome.success_lenient``.
    """
    if metric not in {"strict", "lenient"}:
        raise ValueError("unknown success metric")
    for outcomes in (a, b):
        keys = [(o.pair_id, o.condition) for o in outcomes]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate pair/condition outcomes")
    field = "success" if metric == "strict" else "success_lenient"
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


def joint_policy_ci(a, b, n_boot=10000, seed=0):
    """Bootstrap the difference in BOTH-twin success, resampling question pairs."""
    def joint(outcomes):
        grouped = {}
        for o in outcomes:
            conditions = grouped.setdefault(o.pair_id, {})
            if o.condition in conditions:
                raise ValueError("duplicate pair/condition outcomes")
            conditions[o.condition] = o.success
        return {pid: all(c.values()) for pid, c in grouped.items()
                if set(c) == {"available", "missing"}}
    da, db = joint(a), joint(b)
    ids = sorted(da.keys() & db.keys())
    stats = paired_bootstrap_ci([(da[p], db[p]) for p in ids], n_boot=n_boot, seed=seed) if ids else (None, None, None)
    return {"metric": "both_decisions_rate", "n_pairs": len(ids),
            "dropped_pairs": len(da.keys() ^ db.keys()),
            "mean_diff": stats[0], "lo": stats[1], "hi": stats[2]}
