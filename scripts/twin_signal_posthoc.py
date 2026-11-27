"""Post-hoc checks on the B32 twin-signal analysis (checkpoint A review, offline, $0).

    python scripts/twin_signal_posthoc.py \
        --dir results/analysis/twin_signal_20261127 \
        --dev-pairs src/data/audit_20261122-035722/dev_pairs.jsonl \
        --heldout-pairs src/data/audit_20261122-035722/heldout_pairs.jsonl \
        --out results/analysis/twin_signal_20261127/posthoc_checkpoint_a.json

POST-HOC: these checks were designed after the B32 results were seen. They
refit nothing new. Each cell's twin model is refitted on its dev file
deterministically and must equal the saved `model_missing.json`; the held-out
run is then re-scored with that frozen model and the τ saved in
`abstain_policy.json`. Run files come from each cell's `provenance.json` and
their sha256 must match.

Per cell:
1. Turn-cap baseline for Q4: abstain at the first pre-commit turn >= k, with
   k in {2..12, never} chosen on dev by the same objective as τ
   (joint, then available, then fewer turns; ties go to the less aggressive
   choice). Paired comparisons: turn cap vs logged, learned rule vs turn cap.
2. Q1 on hard vs easy pairs: held-out learned AUC for missing vs available at
   turns 2-4, split by the frozen pair set's `hard` flag (pair bootstrap CIs).
3. Rescued/lost by the learned rule, split by hardness.
4. Available-twin failure categories, and the subset a "commit now" action
   could address at most (forced_abstention, exhausted, truncated).
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.eval import twin_signal as ts  # noqa: E402
from src.eval.analysis import load_pair_files, load_run  # noqa: E402
from src.eval.stats import paired_comparison  # noqa: E402

CELLS = ("deepseek_evidence", "deepseek_confidence", "glmflash_evidence",
         "glmflash_confidence", "gemma_standard")
KS = tuple(range(2, 13))
AUC_TURNS = (2, 3, 4)
COMMIT_FIXABLE = ("forced_abstention", "exhausted", "truncated")
STAMP = {**ts.STAMP, "posthoc": True,
         "designed_after": "B32 results were seen (checkpoint A review, 2026-11-27)"}


def set_turn_scores(rows: list[dict]) -> None:
    """The turn-cap rule as a score: a row fires at threshold k/100 iff turn >= k."""
    for r in rows:
        r["score_turn"] = r["turn"] / 100


def turn_cap_select(eps: dict, ks=KS) -> tuple[int | None, list[dict]]:
    """Choose k on dev with the τ objective; ties go to None, then the larger k."""
    table = []
    for k in (None, *ks):
        res = ts.replay_abstain(eps, None if k is None else k / 100, "score_turn")
        table.append(ts._policy_summary(eps, res, k))

    def rank(k):
        return max(ks) + 1 if k is None else k

    best = max(table, key=lambda e: (e["joint_success"], e["available_success"] or 0.0,
                                     -e["mean_turns"], rank(e["tau"])))
    for e in table:
        e["k"] = e.pop("tau")
    return best["k"], table


def subgroup_auc(rows: list[dict], turn: int, hard: dict, flag: bool) -> dict:
    sel = [r for r in rows if r["turn"] == turn and hard[r["pair_id"]] is flag]
    n_pos = sum(r["missing"] for r in sel)
    out = {"turn": turn, "hard": flag, "n_episodes": len(sel), "n_missing": n_pos,
           "n_available": len(sel) - n_pos}
    if 0 < n_pos < len(sel):
        out["learned_auc"] = ts.pair_bootstrap(
            sel, lambda s: ts.auc([r["score_missing"] for r in s], [r["missing"] for r in s]))
    return out


def _comparison(a, b) -> dict:
    return dataclasses.asdict(paired_comparison(a, b))


def _rate(joint) -> float:
    return sum(ok for _, ok in joint) / len(joint)


def _load_checked(side: dict, pairs: list):
    path = Path(side["path"])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != side["file_sha256"]:
        raise SystemExit(f"refused: {path} sha256 differs from provenance.json")
    return load_run(path, pairs)


def check_cell(cell_dir: Path, dev_pairs: list, ho_pairs: list) -> dict:
    prov = json.loads((cell_dir / "provenance.json").read_text())
    dev_run = _load_checked(prov["train"], dev_pairs)
    ho_run = _load_checked(prov["eval"], ho_pairs)
    dev_rows, dev_eps = ts.episode_table(dev_run, dev_pairs)
    ho_rows, ho_eps = ts.episode_table(ho_run, ho_pairs)

    model = ts.train_cell(dev_rows, "missing")
    saved = json.loads((cell_dir / "model_missing.json").read_text())
    if model["lambda"] != saved["lambda"] or any(
            abs(model["coef"][k] - saved["coef"][k]) > 1e-9 for k in saved["coef"]):
        raise SystemExit(f"refused: {cell_dir.name} refit differs from model_missing.json")
    for r, s in zip(ho_rows, ts.score(model, ho_rows)):
        r["score_missing"] = float(s)
    tau = json.loads((cell_dir / "abstain_policy.json").read_text())["tau"]

    set_turn_scores(dev_rows)
    set_turn_scores(ho_rows)
    k, dev_table = turn_cap_select(dev_eps)

    logged = ts.replay_abstain(ho_eps, None)
    learned = ts.replay_abstain(ho_eps, tau)
    turncap = ts.replay_abstain(ho_eps, None if k is None else k / 100, "score_turn")
    j_logged, j_learned, j_turn = (ts.joint_by_pair(x) for x in (logged, learned, turncap))

    hard = {p.pair_id: bool(p.hard) for p in ho_pairs}
    by_hardness = {}
    for name, flag in (("hard", True), ("easy", False)):
        keys = [key for key in ho_eps if hard[key[0]] is flag]
        by_hardness[name] = {
            "n_pairs": len({key[0] for key in keys}),
            "rescued": sum(1 for key in keys if learned[key]["fired"] and ho_eps[key]["missing"]
                           and not logged[key]["success"]),
            "lost": sum(1 for key in keys if learned[key]["fired"] and not ho_eps[key]["missing"]
                        and logged[key]["success"]),
        }
    avail_fail = Counter(e["category"] for e in ho_eps.values()
                         if not e["missing"] and not e["success"])
    return {
        "tau_learned": tau,
        "turn_cap": {"k": k, "dev_table": dev_table},
        "heldout_joint": {"logged": _rate(j_logged), "learned": _rate(j_learned),
                          "turn_cap": _rate(j_turn)},
        "turn_cap_vs_logged": _comparison(j_turn, j_logged),
        "learned_vs_turn_cap": _comparison(j_learned, j_turn),
        "q1_by_hardness": [subgroup_auc(ho_rows, t, hard, flag)
                           for t in AUC_TURNS for flag in (True, False)],
        "learned_rule_by_hardness": by_hardness,
        "available_failures": dict(avail_fail),
        "commit_now_addressable": sum(avail_fail[c] for c in COMMIT_FIXABLE),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", required=True)
    ap.add_argument("--dev-pairs", required=True)
    ap.add_argument("--heldout-pairs", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"refused: {out} exists")
    dev_pairs = load_pair_files([args.dev_pairs])
    ho_pairs = load_pair_files([args.heldout_pairs])
    doc = {"cells": {c: check_cell(Path(args.dir) / c, dev_pairs, ho_pairs) for c in CELLS},
           "ks": list(KS), "commit_fixable_categories": list(COMMIT_FIXABLE), **STAMP}
    out.write_text(json.dumps(doc, indent=2, default=float) + "\n", encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
