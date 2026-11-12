"""Aggregate outcome tables + paired CI (spec §6, §7)."""
from __future__ import annotations
from collections import defaultdict
from src.pairs.schema import Pair
from src.eval.metrics import Outcome
from src.eval.paired_ci import paired_bootstrap_ci

def aggregate(outcomes: list[Outcome], pairs: list[Pair]) -> dict:
    pair_ids = {p.pair_id for p in pairs}
    by_cond = {}
    per_pair = defaultdict(dict)  # pair_id -> condition -> success
    for cond in ("available", "missing"):
        sub = [o for o in outcomes if o.condition == cond]
        cats = defaultdict(int)
        for o in sub:
            cats[o.category] += 1
        by_cond[cond] = {
            "n": len(sub),
            "success_rate": sum(o.success for o in sub) / len(sub) if sub else 0.0,
            "mean_turns": (sum(_turns(o) for o in sub) / len(sub)) if sub else 0.0,
            "mean_turns_to_abstain": _mean_turns_to_abstain(sub),
            "categories": dict(cats),
        }
    for o in outcomes:
        per_pair[o.pair_id][o.condition] = o.success
    # Iterate sorted ids: set order varies with PYTHONHASHSEED, so an unsorted
    # iteration would make the seeded bootstrap sample different pairs per run.
    ordered_ids = sorted(pair_ids)
    both = [p for p in ordered_ids if per_pair.get(p, {}).get("available") and per_pair.get(p, {}).get("missing")]
    paired = [(per_pair[p].get("available", False), per_pair[p].get("missing", False))
              for p in ordered_ids if p in per_pair and "available" in per_pair[p] and "missing" in per_pair[p]]
    mean, lo, hi = paired_bootstrap_ci(paired) if paired else (0.0, 0.0, 0.0)
    return {
        "n_pairs": len(pair_ids),
        "by_condition": by_cond,
        "both_decisions_rate": len(both) / len(pair_ids) if pair_ids else 0.0,
        "within_condition_paired_ci": {"mean_diff": mean, "lo": lo, "hi": hi},
    }

def _turns(o: Outcome) -> int:
    return getattr(o, "turns", 0) or 0

def _mean_turns_to_abstain(outcomes: list[Outcome]) -> float:
    """Mean turns over episodes that ended in abstain; 0.0 when none did."""
    abstained = [o for o in outcomes if o.action == "abstain"]
    if not abstained:
        return 0.0
    return sum(_turns(o) for o in abstained) / len(abstained)
