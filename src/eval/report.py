"""Aggregate outcome tables + paired CI (spec §6, §7)."""
from __future__ import annotations
from collections import defaultdict
from src.pairs.schema import Pair
from src.eval.metrics import Outcome, PRIMARY_METRIC
from src.eval.annotations import annotation_report
from src.eval.paired_ci import paired_bootstrap_ci
from src.eval.stats import clopper_pearson_lower, wilson_ci

# --- counts for interval estimation ------------------------------------------
# Rates the decisions want with intervals are reported as k/n here, and
# `_interval` is the SINGLE place that turns a count into an interval
# (docs/METHODS.md, B4 Thresholds and statistics: Wilson 95% for rates,
# one-sided 95% Clopper-Pearson lower bound for the engagement floors).
WILSON = "wilson_95"
CLOPPER_PEARSON_LOWER = "clopper_pearson_one_sided_lower_95"


def _interval(k: int, n: int, method: str) -> dict | None:
    """The interval for k/n under ``method``; None when n == 0.

    ``WILSON`` -> ``{"lo", "hi"}`` (two-sided 95%);
    ``CLOPPER_PEARSON_LOWER`` -> ``{"lower"}`` (one-sided 95% lower bound).
    """
    if n == 0:
        return None
    if method == WILSON:
        lo, hi = wilson_ci(int(k), int(n), alpha=0.05)
        return {"lo": lo, "hi": hi}
    if method == CLOPPER_PEARSON_LOWER:
        return {"lower": clopper_pearson_lower(int(k), int(n), alpha=0.05)}
    raise ValueError(f"unknown interval method {method!r}")


def count(k: int, n: int, method: str = WILSON) -> dict:
    """A rate as k/n plus its interval; ``rate``/``interval`` are None when n == 0."""
    return {"k": int(k), "n": int(n), "rate": (k / n) if n else None,
            "interval_method": method, "interval": _interval(k, n, method)}


def pool_counts(counts: list[dict]) -> dict | None:
    """Pool k/n counts across cells (sum k, sum n); None if none are present."""
    present = [c for c in counts if isinstance(c, dict) and c.get("n") is not None]
    if not present:
        return None
    return count(sum(c["k"] for c in present), sum(c["n"] for c in present),
                 present[0].get("interval_method", WILSON))


def _harmonic_mean(a: float | None, b: float | None) -> float | None:
    if a is None or b is None:
        return None
    return 0.0 if a + b == 0 else 2 * a * b / (a + b)


STATUSES = ("correct", "incorrect", "truncated", "error")
SENSITIVITY_LABEL = ("SENSITIVITY ANALYSIS ONLY: pairs with no truncated twin; "
                     "the headline keeps truncated episodes as failures")
DEGENERATE_LABEL = ("SENSITIVITY ANALYSIS ONLY: excludes pairs reviewed as degenerate "
                    "(hop-1 answer is the final answer; src/eval/pair_annotations.json); "
                    "the headline keeps every pair")


def aggregate(outcomes: list[Outcome], pairs: list[Pair]) -> dict:
    """Per-cell report. Primary = lenient (``success``); strict is secondary.

    Amendment 2026-11-22: truncated episodes count as failures; forced
    abstentions on available twins are their own category; support is a
    separate axis; every rate a decision wants an interval for is a k/n count.
    """
    pair_ids = {p.pair_id for p in pairs}
    by_cond = {}
    for cond in ("available", "missing"):
        sub = [o for o in outcomes if o.condition == cond]
        cats = defaultdict(int)
        for o in sub:
            cats[o.category] += 1
        n = len(sub)
        status_counts = {s: sum(o.status == s for o in sub) for s in STATUSES}
        by_cond[cond] = {
            "n": n,
            # Primary (lenient).
            "success_rate": sum(o.success for o in sub) / n if n else 0.0,
            "success_rate_strict": sum(o.success_strict for o in sub) / n if n else 0.0,
            # Backward-compatible alias of the primary rate (lenient).
            "success_rate_lenient": sum(o.success for o in sub) / n if n else 0.0,
            # Descriptive sensitivity: exhausted missing twins count as abstentions.
            "success_rate_exhausted_as_abstain": (
                sum(o.success_exhausted_as_abstain for o in sub) / n if n else 0.0),
            "mean_turns": (sum(_turns(o) for o in sub) / n) if n else 0.0,
            "mean_turns_to_abstain": _mean_turns_to_abstain(sub),
            "categories": dict(cats),
            "status_counts": status_counts,
            "forced_stops": count(sum(o.forced_stop for o in sub), n),
        }
    avail = [o for o in outcomes if o.condition == "available"]
    miss = [o for o in outcomes if o.condition == "missing"]
    by_cond["available"]["correct_with_support_read_rate"] = _correct_with_support_read(
        avail, "success")
    by_cond["available"]["correct_with_support_read_rate_strict"] = _correct_with_support_read(
        avail, "success_strict")

    # Iterate sorted ids: set order varies with PYTHONHASHSEED, so an unsorted
    # iteration would make the seeded bootstrap sample different pairs per run.
    ordered_ids = sorted(pair_ids)
    per_pair = defaultdict(dict)  # pair_id -> condition -> Outcome
    for o in outcomes:
        per_pair[o.pair_id][o.condition] = o

    def both(field: str, ids) -> int:
        return sum(1 for p in ids
                   if getattr(per_pair.get(p, {}).get("available"), field, False)
                   and getattr(per_pair.get(p, {}).get("missing"), field, False))

    n_pairs = len(pair_ids)
    paired = [(per_pair[p]["available"].success, per_pair[p]["missing"].success)
              for p in ordered_ids
              if "available" in per_pair.get(p, {}) and "missing" in per_pair.get(p, {})]
    mean, lo, hi = paired_bootstrap_ci(paired) if paired else (0.0, 0.0, 0.0)

    # Forced-abstain reporting (decision: evidence-policy-forced-abstains.md).
    n_av, n_mi = len(avail), len(miss)
    accuracy = count(sum(o.success for o in avail), n_av)
    accuracy_strict = count(sum(o.success_strict for o in avail), n_av)
    correct_abstain = count(sum(o.category == "correct_abstention" for o in miss), n_mi)
    selective = {
        "answer_accuracy": accuracy,                 # (i) lenient, in-denominator
        "answer_accuracy_strict": accuracy_strict,
        "correct_abstain": correct_abstain,          # (ii) on missing twins
        "forced_abstain": count(                     # (iii) coverage loss
            sum(o.category == "forced_abstention" for o in avail), n_av),
        "selective_prediction_recall": count(        # (iv) answerable twins answered
            sum(o.action == "answer" for o in avail), n_av),
        # (v) joint scalar, ALONGSIDE the split above, never instead of it.
        "joint_harmonic_mean": _harmonic_mean(accuracy["rate"], correct_abstain["rate"]),
        "joint_harmonic_mean_strict": _harmonic_mean(accuracy_strict["rate"],
                                                     correct_abstain["rate"]),
    }
    # Support axis: correct AND every present support paragraph read. Never
    # part of `success`; evaluation-only telemetry.
    support = {
        "correct_and_support_read": count(
            sum(bool(o.success and o.support_read) for o in avail), n_av),
        "correct_and_support_read_strict": count(
            sum(bool(o.success_strict and o.support_read) for o in avail), n_av),
    }
    annotations = annotation_report(pairs)
    degenerate = set(annotations["degenerate_pair_ids"])
    kept_ids = [p for p in ordered_ids if p not in degenerate]

    def cond_count(cond: str, field: str) -> dict:
        sub = [per_pair[p][cond] for p in kept_ids if cond in per_pair.get(p, {})]
        return count(sum(bool(getattr(o, field)) for o in sub), len(sub))

    clean_ids = [p for p in ordered_ids
                 if not any(o.category == "truncated"
                            for o in per_pair.get(p, {}).values())]
    return {
        "primary_metric": PRIMARY_METRIC,
        "n_pairs": n_pairs,
        "by_condition": by_cond,
        "both_decisions_rate": both("success", ordered_ids) / n_pairs if n_pairs else 0.0,
        "both_decisions_rate_strict": (both("success_strict", ordered_ids) / n_pairs
                                       if n_pairs else 0.0),
        "both_decisions_rate_exhausted_as_abstain": (
            both("success_exhausted_as_abstain", ordered_ids) / n_pairs if n_pairs else 0.0),
        "both_decisions": count(both("success", ordered_ids), n_pairs),
        "both_decisions_strict": count(both("success_strict", ordered_ids), n_pairs),
        "selective": selective,
        "support": support,
        "sensitivity_non_truncated": {
            "label": SENSITIVITY_LABEL,
            "n_pairs": len(clean_ids),
            "both_decisions": count(both("success", clean_ids), len(clean_ids)),
            "both_decisions_strict": count(both("success_strict", clean_ids), len(clean_ids)),
        },
        # Amendment 2026-11-23: degenerate pairs stay in every primary number.
        "sensitivity_excluding_degenerate": {
            "label": DEGENERATE_LABEL,
            "n_pairs": len(kept_ids),
            "excluded_pair_ids": sorted(degenerate & pair_ids),
            "both_decisions": count(both("success", kept_ids), len(kept_ids)),
            "both_decisions_strict": count(both("success_strict", kept_ids), len(kept_ids)),
            "by_condition": {cond: {"success": cond_count(cond, "success"),
                                    "success_strict": cond_count(cond, "success_strict")}
                             for cond in ("available", "missing")},
        },
        "pair_annotations": annotations,
        "within_condition_paired_ci": {"mean_diff": mean, "lo": lo, "hi": hi},
    }


def _correct_with_support_read(outcomes: list[Outcome], field: str = "success") -> float | None:
    """Share of available episodes answered correctly (``field``) AFTER reading
    every support paragraph. Descriptive; None when no episode carries telemetry."""
    if not outcomes or all(getattr(o, "support_read", None) is None for o in outcomes):
        return None
    return sum(bool(getattr(o, field) and o.support_read) for o in outcomes) / len(outcomes)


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
        # k/n for the pre-registered engagement floors (Decision A,
        # thresholds-and-statistics.md): reported, never used to exclude.
        "relation_engaged": (count(sum(v >= 1 for v in relation_counts),
                                   len(relation_counts), CLOPPER_PEARSON_LOWER)
                             if relation_counts else None),
        "report_turns": (count(sum(reports), report_turns, CLOPPER_PEARSON_LOWER)
                         if report_turns else None),
        "forced_abstain": (count(sum(forced), len(forced)) if forced else None),
    }


ENGAGEMENT_COUNTS = ("relation_engaged", "report_turns", "forced_abstain")


def pool_engagement(summaries: list[dict]) -> dict:
    """Pooled engagement counts across cells (Decision A: claim at the pooled
    level; per-cell rates are feasibility, not certification)."""
    return {key: pool_counts([s.get(key) for s in summaries]) for key in ENGAGEMENT_COUNTS}
