"""Offline re-scoring of episode result files under the current scoring rules.

    python -m src.eval.rescore results/pilot/*.jsonl --pairs <dev_pairs.jsonl>
    python -m src.eval.rescore results/pilot/*.jsonl --trial-gold-from-musique

No model calls. Each results file is one cell (policy x model x config); each is
re-classified with ``classify_episode`` and summarized with ``aggregate`` and
``engagement_summary``: lenient-primary and strict both-decisions rates, the
support axis, forced abstentions, truncation counts, engagement k/n per cell and
pooled (amendment 2026-11-22).

It also counts the episodes whose primary outcome would change if the lenient
match used ``require_gold_in_pred=True`` instead of the default bidirectional
direction. This is reported only; the scoring direction is not changed.

``--trial-gold-from-musique`` is for the 2026-11-20 trial-pair pilot only, whose
frozen pair file (``audit_20261119-184320``) is not available here. It rebuilds
each pair's gold answer from the MuSiQue cache by the construction rule
``build_candidates`` uses: ``pair_id = p{i:04d}`` is the i-th question of the
2-hop pool shuffled with ``random.Random(seed)``. The twins' gold is the
question's MuSiQue answer and aliases. Support telemetry is read from each row's
stored ``retrieval`` block, so it needs no pair file.
"""
from __future__ import annotations
import argparse
import json
import random
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

from src.eval.annotations import annotation_report, scoring_aliases
from src.eval.answer_check import answers_match, answers_match_lenient
from src.eval.metrics import classify_episode
from src.eval.report import aggregate, engagement_summary, pool_engagement


def _gold_pair(pair_id: str, answer: str, aliases: list[str], musique_id: str | None = None):
    twin = SimpleNamespace(answer=answer, answer_aliases=list(aliases))
    # musique_id lets the reviewed pair annotations (amendment 2026-11-23)
    # match; without it no annotation can apply.
    return SimpleNamespace(pair_id=pair_id, musique_id=musique_id, available=twin,
                           missing=twin)


def trial_gold_pairs(pair_ids, examples=None, seed: int = 0) -> dict:
    """Gold-only stand-ins for trial pairs ``p{i:04d}`` (see module docstring)."""
    if examples is None:
        from src.pairs.load_musique import load_examples, filter_2hop
        examples = filter_2hop(load_examples())
    pool = list(examples)
    random.Random(seed).shuffle(pool)
    out = {}
    for pid in pair_ids:
        ex = pool[int(pid.lstrip("p"))]
        out[pid] = _gold_pair(pid, ex.answer, ex.answer_aliases, getattr(ex, "id", None))
    return out


def load_rows(path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip()]


def direction_changes(rows: list[dict], pairs: dict) -> dict:
    """Episodes whose primary outcome flips between the bidirectional lenient
    match (used) and ``require_gold_in_pred=True`` (not used)."""
    changed = []
    answered = 0
    for row in rows:
        result = row["result"]
        if row["condition"] != "available" or result.get("action") != "answer":
            continue
        answered += 1
        pair = pairs[row["pair_id"]]
        twin = pair.available
        pred = result.get("answer") or ""
        aliases = scoring_aliases(pair, twin)
        strict = answers_match(pred, twin.answer, aliases)
        both_ways = strict or answers_match_lenient(pred, twin.answer, aliases)
        gold_in_pred = strict or answers_match_lenient(
            pred, twin.answer, aliases, require_gold_in_pred=True)
        if both_ways != gold_in_pred:
            changed.append({"pair_id": row["pair_id"], "prediction": pred,
                            "gold": twin.answer})
    return {"answered_available": answered, "changed": len(changed), "episodes": changed}


def rescore_file(path, pairs: dict) -> dict:
    rows = load_rows(path)
    config = rows[0].get("run_config") or {}
    outcomes = [classify_episode(pairs[r["pair_id"]], r["condition"], r["result"])
                for r in rows]
    cell_pairs = [pairs[pid] for pid in sorted({r["pair_id"] for r in rows})]
    return {"file": Path(path).name, "policy": rows[0].get("policy"),
            "model": rows[0].get("model"), "max_turns": config.get("max_turns"),
            "max_tokens": config.get("max_tokens"),
            "summary": aggregate(outcomes, cell_pairs),
            "engagement": engagement_summary([r["result"] for r in rows]),
            "lenient_direction": direction_changes(rows, pairs)}


def rescore(paths, pairs: dict) -> dict:
    cells = [rescore_file(p, pairs) for p in sorted(paths)]
    by_policy = defaultdict(list)
    for cell in cells:
        by_policy[cell["policy"]].append(cell["engagement"])
    used = [pairs[pid] for pid in sorted({r["pair_id"] for p in paths for r in load_rows(p)})]
    return {"cells": cells,
            "pair_annotations": annotation_report(used),
            "pooled_engagement": {
                "all_cells": pool_engagement([c["engagement"] for c in cells]),
                "by_policy": {k: pool_engagement(v) for k, v in sorted(by_policy.items())}},
            "lenient_direction_total": {
                "answered_available": sum(c["lenient_direction"]["answered_available"]
                                          for c in cells),
                "changed": sum(c["lenient_direction"]["changed"] for c in cells)}}


def _r(x) -> str:
    return "–" if x is None else f"{x:.2f}"


def _kn(c) -> str:
    return "–" if not c else f"{c['k']}/{c['n']}"


def markdown(report: dict) -> str:
    head = ("| Policy (cap) | Model | Both lenient (primary) | Both strict | "
            "Avail L / S | Missing | Correct∧support L / S | Forced abstain (avail) | "
            "SPR | Joint HM | Avail c/i/t | Missing c/i/t | Non-trunc. both (sens.) |")
    lines = [head, "|" + "|".join("---" for _ in range(head.count("|") - 1)) + "|"]
    for cell in report["cells"]:
        s = cell["summary"]
        av, mi = s["by_condition"]["available"], s["by_condition"]["missing"]
        sel, sup = s["selective"], s["support"]
        st = lambda b: "/".join(str(b["status_counts"][k]) for k in ("correct", "incorrect", "truncated"))
        model = (cell["model"] or "").split("/")[-1]
        lines.append(
            f"| {cell['policy']} ({cell['max_turns']}) | {model} | "
            f"{_r(s['both_decisions_rate'])} | {_r(s['both_decisions_rate_strict'])} | "
            f"{_r(av['success_rate'])} / {_r(av['success_rate_strict'])} | "
            f"{_r(mi['success_rate'])} | "
            f"{_kn(sup['correct_and_support_read'])} / {_kn(sup['correct_and_support_read_strict'])} | "
            f"{_kn(sel['forced_abstain'])} | {_kn(sel['selective_prediction_recall'])} | "
            f"{_r(sel['joint_harmonic_mean'])} | {st(av)} | {st(mi)} | "
            f"{_kn(s['sensitivity_non_truncated']['both_decisions'])} |")
    eng = report["pooled_engagement"]
    lines += ["", "| Pooled engagement | relation_engaged k/n | report_turns k/n | forced_abstain k/n |",
              "|---|---|---|---|"]
    for name, block in [("all cells", eng["all_cells"])] + list(eng["by_policy"].items()):
        lines.append(f"| {name} | {_kn(block['relation_engaged'])} | "
                     f"{_kn(block['report_turns'])} | {_kn(block['forced_abstain'])} |")
    d = report["lenient_direction_total"]
    ann = report["pair_annotations"]
    lines += ["", f"Pair annotations (sha256 {ann['sha256'][:12]}): alias-contaminated "
                  f"{ann['alias_contaminated_pair_ids'] or 'none'}; degenerate "
                  f"{ann['degenerate_pair_ids'] or 'none'}; gold mismatches "
                  f"{len(ann['gold_mismatches'])}."]
    lines += ["", f"Lenient direction: {d['changed']} of {d['answered_available']} answered "
                  f"available episodes change outcome under require_gold_in_pred=True."]
    for cell in report["cells"]:
        for e in cell["lenient_direction"]["episodes"]:
            lines.append(f"- {cell['policy']} ({cell['max_turns']}) "
                         f"{(cell['model'] or '').split('/')[-1]} {e['pair_id']}: "
                         f"pred={e['prediction']!r} gold={e['gold']!r}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results", nargs="+")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--pairs", help="frozen pairs JSONL the results were run on")
    src.add_argument("--trial-gold-from-musique", action="store_true",
                     help="2026-11-20 trial pilot only: rebuild gold from MuSiQue (seed 0)")
    ap.add_argument("--json", action="store_true", help="print the full JSON report")
    args = ap.parse_args(argv)
    if args.pairs:
        from src.pairs.schema import from_jsonl
        pairs = {}
        for line in Path(args.pairs).read_text(encoding="utf-8").splitlines():
            if line.strip():
                p = from_jsonl(line)
                pairs[p.pair_id] = p
    else:
        ids = {r["pair_id"] for path in args.results for r in load_rows(path)}
        pairs = trial_gold_pairs(sorted(ids))
    report = rescore(args.results, pairs)
    print(json.dumps(report, indent=2, default=str) if args.json else markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
