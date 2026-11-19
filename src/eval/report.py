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
            "success_rate_lenient": (sum(getattr(o, "success_lenient", False)
                                         for o in sub) / len(sub) if sub else 0.0),
            # Descriptive sensitivity: exhausted missing twins count as abstentions.
            "success_rate_exhausted_as_abstain": (
                sum(getattr(o, "success_exhausted_as_abstain", False) for o in sub)
                / len(sub) if sub else 0.0),
            "mean_turns": (sum(_turns(o) for o in sub) / len(sub)) if sub else 0.0,
            "mean_turns_to_abstain": _mean_turns_to_abstain(sub),
            "categories": dict(cats),
        }
    by_cond["available"]["correct_with_support_read_rate"] = _correct_with_support_read(
        [o for o in outcomes if o.condition == "available"])
    per_pair_timeout = defaultdict(dict)
    for o in outcomes:
        per_pair[o.pair_id][o.condition] = o.success
        per_pair_timeout[o.pair_id][o.condition] = getattr(
            o, "success_exhausted_as_abstain", False)
    # Iterate sorted ids: set order varies with PYTHONHASHSEED, so an unsorted
    # iteration would make the seeded bootstrap sample different pairs per run.
    ordered_ids = sorted(pair_ids)
    both = [p for p in ordered_ids if per_pair.get(p, {}).get("available") and per_pair.get(p, {}).get("missing")]
    both_timeout = [p for p in ordered_ids
                    if per_pair_timeout.get(p, {}).get("available")
                    and per_pair_timeout.get(p, {}).get("missing")]
    paired = [(per_pair[p].get("available", False), per_pair[p].get("missing", False))
              for p in ordered_ids if p in per_pair and "available" in per_pair[p] and "missing" in per_pair[p]]
    mean, lo, hi = paired_bootstrap_ci(paired) if paired else (0.0, 0.0, 0.0)
    return {
        "n_pairs": len(pair_ids),
        "by_condition": by_cond,
        "both_decisions_rate": len(both) / len(pair_ids) if pair_ids else 0.0,
        "both_decisions_rate_exhausted_as_abstain": (
            len(both_timeout) / len(pair_ids) if pair_ids else 0.0),
        "within_condition_paired_ci": {"mean_diff": mean, "lo": lo, "hi": hi},
    }

def _correct_with_support_read(outcomes: list[Outcome]) -> float | None:
    """Share of available episodes answered correctly AFTER reading every
    support paragraph. Descriptive; None when no episode carries telemetry."""
    if not outcomes or all(getattr(o, "support_read", None) is None for o in outcomes):
        return None
    return sum(bool(o.success and o.support_read) for o in outcomes) / len(outcomes)


def _turns(o: Outcome) -> int:
    return getattr(o, "turns", 0) or 0

def _mean_turns_to_abstain(outcomes: list[Outcome]) -> float:
    """Mean turns over episodes that ended in abstain; 0.0 when none did."""
    abstained = [o for o in outcomes if o.action == "abstain"]
    if not abstained:
        return 0.0
    return sum(_turns(o) for o in abstained) / len(abstained)


def _mean_present(values: list[float]) -> float | None:
    """Mean over the episodes that carry the field; None when none do."""
    return sum(values) / len(values) if values else None


def engagement_summary(episode_results: list[dict]) -> dict:
    """Policy-agnostic engagement means from raw episode result dicts.

    Evidence episodes carry ``relations_noted``/``links_made``; confidence
    episodes carry ``reports_made``/``unreported_turns``. Each mean is taken
    over the episodes that actually have the field (standard-policy and
    pre-telemetry episodes have ``engagement=None`` and are ignored), so the
    fields a policy does not produce stay ``None`` rather than reading 0.0.
    """
    engagements = [e for e in
                   (r.get("engagement") for r in episode_results)
                   if isinstance(e, dict)]

    def field_values(key: str) -> list[float]:
        # bool is an int subclass; never average a flag into a count field.
        return [e[key] for e in engagements
                if isinstance(e.get(key), (int, float))
                and not isinstance(e.get(key), bool)]

    forced = [bool(e["forced_abstain"]) for e in engagements
              if "forced_abstain" in e]
    # Pre-declared engagement checks (spec amendment 2026-11-19): the share of
    # record-policy episodes that recorded at least one relation, and the
    # share of confidence-policy turns that carried a report.
    relation_counts = field_values("successful_relations")
    reports, unreported = field_values("reports_made"), field_values("unreported_turns")
    report_turns = sum(reports) + sum(unreported)
    return {
        "n": len(engagements),
        "mean_relations_noted": _mean_present(field_values("relations_noted")),
        "mean_links_made": _mean_present(field_values("links_made")),
        "mean_successful_relations": _mean_present(field_values("successful_relations")),
        "mean_successful_links": _mean_present(field_values("successful_links")),
        "mean_reports_made": _mean_present(field_values("reports_made")),
        "mean_unreported_turns": _mean_present(field_values("unreported_turns")),
        "forced_abstain_rate": _mean_present([float(v) for v in forced]),
        "relation_engaged_rate": _mean_present(
            [float(v >= 1) for v in relation_counts]),
        "report_turn_rate": (sum(reports) / report_turns) if report_turns else None,
    }
