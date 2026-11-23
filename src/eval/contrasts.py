"""Holm adjustment across saved policy-vs-baseline comparisons (offline).

    python -m src.run_experiment --compare ... --out results/compare/<a>_vs_<b>.json
    python -m src.eval.contrasts results/compare/*.json [--baseline standard]
        [--family single|per-contrast] [--out results/contrasts/holm_<ts>.json]

Each input is a saved ``--compare`` output. The primary p-value of a contrast is
the mid-p McNemar test on the joint both-decisions outcome under the lenient
primary rule (``paired.lenient.both_decisions.mcnemar_midp_p``). Holm
(``src.eval.stats.holm``) is applied within each family. The strict p-values
get their own, separately labelled Holm adjustment (secondary).

``--family single`` (default) puts every input in one family and refuses inputs
that differ in model, ``pairs_sha256`` or ``code_sha256``, use a different
baseline, or repeat a policy. To report contrasts that cannot share a family
(e.g. two models), run once per model, or pass ``--family per-contrast`` to make
each contrast explicitly its own family (no adjustment, m = 1).

Output: ``results/contrasts/holm_<timestamp>.json`` by default; an existing
``--out`` is refused.
"""
from __future__ import annotations
import argparse
import json
from datetime import datetime
from pathlib import Path

from src.eval.stats import holm

PRIMARY = "lenient"
SECONDARY = "strict"
OUTCOME = "both_decisions"


class ContrastError(ValueError):
    pass


def load_contrast(path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if "paired" not in data or "provenance" not in data:
        raise ContrastError(f"{path}: not a --compare output with paired inference "
                            "(re-run --compare on this branch)")
    a, b = data["provenance"]["a"], data["provenance"]["b"]
    primary = data["paired"][PRIMARY][OUTCOME]
    secondary = data["paired"][SECONDARY][OUTCOME]
    return {"file": str(path), "policy_a": a.get("policy"), "policy_b": b.get("policy"),
            "model": a.get("model"), "pairs_sha256": a.get("pairs_sha256"),
            "code_sha256": a.get("code_sha256"),
            "legacy_descriptive": bool(data.get("legacy_descriptive")),
            "n_pairs": primary["n_pairs"],
            "primary": _test(primary), "secondary": _test(secondary)}


def _test(block: dict) -> dict:
    return {"mcnemar_midp_p": block["mcnemar_midp_p"],
            "mcnemar_exact_p": block["mcnemar_exact_p"],
            "risk_difference": block["risk_difference"],
            "risk_difference_ci": block["risk_difference_ci"],
            "table": block["table"]}


def _check_family(contrasts: list[dict], baseline: str) -> dict:
    for c in contrasts:
        if c["legacy_descriptive"]:
            raise ContrastError(f"{c['file']}: legacy (descriptive) comparison cannot "
                                "enter a Holm family")
        if c["policy_b"] != baseline:
            raise ContrastError(f"{c['file']}: B arm is {c['policy_b']!r}, not the "
                                f"baseline {baseline!r}")
        if c["policy_a"] == baseline:
            raise ContrastError(f"{c['file']}: A arm is the baseline itself")
    for key in ("model", "pairs_sha256", "code_sha256"):
        values = {c[key] for c in contrasts}
        if None in values:
            raise ContrastError(f"a contrast lacks {key}; cannot verify the family")
        if len(values) > 1:
            raise ContrastError(
                f"contrasts differ in {key} ({sorted(map(str, values))}); they cannot "
                "share a Holm family. Run once per value, or pass --family per-contrast")
    policies = [c["policy_a"] for c in contrasts]
    if len(set(policies)) != len(policies):
        raise ContrastError(f"policy repeated within the family: {policies}")
    first = contrasts[0]
    return {key: first[key] for key in ("model", "pairs_sha256", "code_sha256")}


def _adjust(contrasts: list[dict]) -> None:
    for which in ("primary", "secondary"):
        adjusted = holm([c[which]["mcnemar_midp_p"] for c in contrasts])
        for c, p in zip(contrasts, adjusted):
            c[which]["mcnemar_midp_p_holm"] = p


def holm_contrasts(paths, baseline: str = "standard", family: str = "single") -> dict:
    if family not in ("single", "per-contrast"):
        raise ContrastError("family must be 'single' or 'per-contrast'")
    contrasts = [load_contrast(p) for p in paths]
    if not contrasts:
        raise ContrastError("no contrasts given")
    groups = [contrasts] if family == "single" else [[c] for c in contrasts]
    families = []
    for group in groups:
        if family == "single":
            shared = _check_family(group, baseline)
        else:
            shared = {k: group[0][k] for k in ("model", "pairs_sha256", "code_sha256")}
        _adjust(group)
        families.append({"shared": shared, "m": len(group), "contrasts": group})
    return {"family_mode": family, "baseline": baseline, "outcome": OUTCOME,
            "primary": f"{PRIMARY} mid-p McNemar, Holm-adjusted within family",
            "secondary": f"{SECONDARY} mid-p McNemar, separately Holm-adjusted",
            "families": families}


def markdown(report: dict) -> str:
    lines = ["| Family | Contrast | n | RD (lenient) [Newcombe 95%] | mid-p | Holm | "
             "exact p | strict mid-p | strict Holm |",
             "|---|---|---|---|---|---|---|---|---|"]
    for i, fam in enumerate(report["families"], start=1):
        for c in fam["contrasts"]:
            p, s = c["primary"], c["secondary"]
            lo, hi = p["risk_difference_ci"]
            lines.append(
                f"| {i} ({fam['shared']['model']}) | {c['policy_a']} vs {c['policy_b']} | "
                f"{c['n_pairs']} | {p['risk_difference']:+.3f} [{lo:+.3f}, {hi:+.3f}] | "
                f"{p['mcnemar_midp_p']:.4f} | {p['mcnemar_midp_p_holm']:.4f} | "
                f"{p['mcnemar_exact_p']:.4f} | {s['mcnemar_midp_p']:.4f} | "
                f"{s['mcnemar_midp_p_holm']:.4f} |")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("compare_outputs", nargs="+")
    ap.add_argument("--baseline", default="standard")
    ap.add_argument("--family", choices=["single", "per-contrast"], default="single")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    out = Path(args.out or f"results/contrasts/holm_"
                           f"{datetime.now().strftime('%Y%m%d-%H%M%S')}.json")
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    try:
        report = holm_contrasts(args.compare_outputs, args.baseline, args.family)
    except ContrastError as e:
        raise SystemExit(f"contrasts: {e}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "x", encoding="utf-8") as f:
        f.write(json.dumps(report, indent=2) + "\n")
    print(markdown(report))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
