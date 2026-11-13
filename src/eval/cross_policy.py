"""Cross-policy paired CI: per-pair success differences between two policies (spec Decision 5)."""
from src.eval.paired_ci import paired_bootstrap_ci


def outcome_from_record(pair, condition, result):
    from src.eval.metrics import classify_episode
    return classify_episode(pair, condition, result)


def cross_policy_ci(a: list, b: list, condition: str, n_boot: int = 10000,
                    seed: int = 0, metric: str = "strict") -> dict:
    """`a` and `b` are Outcome lists for the two policies (any conditions mixed);
    returns the paired CI of per-pair success differences (a - b) on `condition`.

    ``metric`` selects the per-episode success flag: ``"strict"`` (primary) uses
    ``Outcome.success``; ``"lenient"`` (descriptive) uses
    ``Outcome.success_lenient``.
    """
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
