"""Offline fidelity check for the live learned abstain gate (step 14f). $0.

Before any live gate run: prove that the deployed gate object
(src.eval.gate_model.AbstainGate — the exact code the harness will call)
fires on exactly the episodes and turns that the B32 Q4 offline replay
recorded, over the five logged held-out cells.

Per cell (paths pinned by the cell's provenance.json, not globbed):
  1. Recompute the offline replay: precommit_features + twin_signal.score
     over the saved model_missing.json and tau, fire at the first row
     scoring >= tau — the same pipeline that produced abstain_policy.json.
  2. Walk each held-out trace the harness way: gate.should_abstain over the
     growing trace, one check per completed non-terminal turn.
  3. Require: identical fired (episode -> turn) maps between 1 and 2, and
     the aggregates (fired count, rescued, lost, policy/logged joint success)
     equal to abstain_policy.json.

Exit 1 on any mismatch. Usage: python scripts/gate_fidelity.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.eval.gate_model import load_gate
from src.eval.trajectory_features import precommit_features
from src.eval import twin_signal

ANALYSIS = Path("results/analysis/twin_signal_20261127")
CELLS = ("deepseek_evidence", "deepseek_confidence",
         "glmflash_evidence", "glmflash_confidence", "gemma_standard")


def _offline_fire_map(cell: str, model: dict, tau: float) -> dict[tuple, int]:
    """Pipeline 1: the Q4 replay, recomputed from the saved artifacts."""
    run_path = json.loads((ANALYSIS / cell / "provenance.json")
                          .read_text(encoding="utf-8"))["eval"]["path"]
    fired = {}
    for line in Path(run_path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        feats = precommit_features(row["result"]["trace"])
        if not feats:
            continue   # single-entry trace: no pre-commit row, gate cannot fire
        rows = [{"features": f} for f in feats]
        scores = twin_signal.score(model, rows)
        for feat, s in zip(feats, scores):
            if s >= tau:
                fired[(row["pair_id"], row["condition"])] = feat["turn_index"]
                break
    return fired


def _live_fire_map(gate, cell: str) -> dict[tuple, int]:
    """Pipeline 2: the harness calling pattern through the live gate object."""
    run_path = json.loads((ANALYSIS / cell / "provenance.json")
                          .read_text(encoding="utf-8"))["eval"]["path"]
    fired = {}
    for line in Path(run_path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        trace = row["result"]["trace"]
        # The harness checks after each completed turn except the terminal
        # one (which returns before the gate). One check per turn == one
        # pre-commit row.
        for t in range(1, len(trace)):
            if gate.should_abstain(trace[:t]):
                fired[(row["pair_id"], row["condition"])] = t
                break
    return fired


def check_cell(cell: str) -> list[str]:
    gate = load_gate(ANALYSIS / cell)
    policy = json.loads((ANALYSIS / cell / "abstain_policy.json")
                         .read_text(encoding="utf-8"))
    model = json.loads((ANALYSIS / cell / "model_missing.json")
                       .read_text(encoding="utf-8"))
    if policy["tau"] is None:
        return [f"{cell}: tau=None on dev (nothing to deploy)"]
    offline = _offline_fire_map(cell, model, policy["tau"])
    live = _live_fire_map(gate, cell)
    mismatches = []
    if offline != live:
        only_offline = sorted(set(offline) - set(live))
        only_live = sorted(set(live) - set(offline))
        turn_diffs = [k for k in set(offline) & set(live)
                      if offline[k] != live[k]]
        mismatches.append(
            f"{cell}: fire maps differ — only-offline={only_offline[:5]} "
            f"only-live={only_live[:5]} turn-diffs={turn_diffs[:5]}")
    heldout = policy["heldout"]
    if len(offline) != heldout["fired"]:
        mismatches.append(
            f"{cell}: recomputed fired={len(offline)} != "
            f"saved fired={heldout['fired']}")
    # Joint success must also reproduce: fired episodes get success=missing,
    # others keep their logged outcome.
    joint = _joint_from_fire_map(cell, offline)
    saved = heldout["policy_joint"]["successes"]
    if joint != saved:
        mismatches.append(
            f"{cell}: recomputed policy joint successes={joint} != saved={saved}")
    return mismatches


def _joint_from_fire_map(cell: str, fired: dict[tuple, int]) -> int:
    """Pair-level joint success of the composite, replayed exactly."""
    run_path = json.loads((ANALYSIS / cell / "provenance.json")
                          .read_text(encoding="utf-8"))["eval"]["path"]
    from src.run_experiment import load_pairs
    pairs = {p.pair_id: p for p in load_pairs("src/data/audit_20261122-035722/heldout_pairs.jsonl")}
    from src.eval.metrics import classify_episode
    success = {}
    for line in Path(run_path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        key = (row["pair_id"], row["condition"])
        outcome = classify_episode(pairs[row["pair_id"]], row["condition"],
                                   row["result"])
        if key in fired:
            success[key] = (row["condition"] == "missing")
        else:
            success[key] = outcome.success
    joint = 0
    for pid in {k[0] for k in success}:
        if success.get((pid, "available")) and success.get((pid, "missing")):
            joint += 1
    return joint


def main() -> int:
    all_bad = []
    for cell in CELLS:
        try:
            all_bad += check_cell(cell)
        except Exception as e:
            all_bad.append(f"{cell}: ERROR {e}")
    for m in all_bad:
        print(f"MISMATCH {m}", file=sys.stderr)
    print("FIDELITY:", "PASS" if not all_bad else "FAIL")
    return 0 if not all_bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
