# Offline learned-policy analysis: design spec

**Date:** 2026-11-27 · **Owner:** Claude (implementation), Olivia + Juliana (decisions)
**Status:** approved in conversation 2026-11-27; pending implementation plan
**Deadline:** report Dec 4, 2026; poster Dec 1/3
**Spend:** $0 — no live model calls, no judge calls, everything offline
**Command reference:** [RUNBOOK.md B8](../../RUNBOOK.md#b8-offline-learned-policy-analysis-offline-0) ·
**Work plan:** [RESULTS.md step 14](../../RESULTS.md) (rows 14a–14d)

## 1. Purpose

Add an RL-flavored, learned-policy angle to the project before the Dec 4
deadline, using only the ~7,000+ episodes already logged, without any live
reruns and without touching any code the run fingerprint covers. Two components
share one feature pipeline:

- **(A) Learned stopping gate** — a per-turn model replacing the hand-set
  patience-6 / confidence-0.5 gates.
- **(B) Episode-level policy selector** — a contextual-bandit model choosing
  the best arm (standard/evidence/confidence) per episode from a short prefix.

Both are framed as **offline / batch RL over logged trajectories** and reported
as **exploratory, post-hoc — never hypothesis evidence**, matching the
discipline of the calibration sections in RESULTS.md.

## 2. Hard constraints (non-negotiable)

1. **No code changes under the run fingerprint** (`src/agents/`, `src/env/`).
   `code_sha256` stays `5e4d4255bc31`; existing and future live runs are
   unaffected. All new code lives in `src/eval/` and `scripts/` (safe per the
   merge rule; docs and `src/eval` changes are safe at any time).
2. **No live runs.** Train and evaluate on logged artifacts only.
3. **No re-judging.** Outcomes come from the existing scorer (same lenient/
   strict matching as `src/eval`).
4. **Train on dev, evaluate once on held-out.** Dev logs: the four calibration
   sweeps, dev full-context controls, standard-on-dev runs (gemma, GLM-5.3).
   Held-out logs: the existing held-out arms for the three in-scope models.
   Never train on held-out data.
5. **No expensive reruns before Dec 4** (team decision, recorded in memory).
6. **Models in scope (11-27):** DeepSeek-V4.1-Flash, GLM-5.3-Flash,
   gemma-4-31B-it. **GLM-5.3 is excluded** — set aside 11-27 after the
   Sail-503 episode.

## 3. Feature pipeline (shared)

New module `src/eval/trajectory_features.py`, read-only over `results/*.jsonl`.

**Per-turn state features** (component A): turn index; searches so far / this
turn; distinct queries issued; result diversity (distinct passage titles
returned); `record_snapshot` stats (evidence entries, successful
relations/links, gaps flagged); confidence reported this turn (mean/min over
tool calls); tokens in/out; whether the last turn read a support passage;
`read_grace` / `reminded` flags.

**Episode-prefix features** (component B, first k turns; k ∈ {3, 4} chosen by
CV): the per-turn features aggregated over the prefix, plus pair-level
covariates from the existing analysis tooling. The selector sees only
trajectory information — never the twin label (`condition`) or the gold answer.

**Leakage guard (enforced by tests):** every feature for turn *t* is computable
from turns ≤ *t* of that episode alone. Test cases assert that building
features for turn *t* never reads beyond turn *t*.

**Labels:** existing scorer outcomes (joint correct / abstain / error
categories, lenient and strict). Labels attach to episodes, not to features,
and are never inputs.

## 4. Component A — learned stopping gate

- **Model:** logistic regression and gradient-boosted trees (scikit-learn;
  no deep learning). 5-fold CV grouped by pair (no pair spans folds) on dev
  selects the model family and hyperparameters.
- **Decision target:** at each turn, predict whether answering now beats
  continuing-to-search / abstaining, using the trajectory state. Label rule:
  a turn is a positive answer-now example if the agent answered at or before
  that turn and the episode scored correct; a turn is negative if the episode
  ended wrong-answer, turn-cap, or truncation. The gate is a decision-quality
  rule, not a full counterfactual policy.
- **Held-out evaluation:** apply the learned gate to the logged held-out
  trajectories — at each turn the gate says answer-now or continue; the
  episode resolves by following the log until the gate first fires (or
  abstain-at-cap if it never does). Report joint lenient/strict score per
  model against the same arms' observed scores.
- **Off-policy limitation (own paragraph in the results doc):** the held-out
  logs were produced under the existing gates, so the learned gate is being
  replayed over trajectories a different policy would not have generated.
  The numbers are decision-quality under the logged regime, not a guaranteed
  live-run counterfactual.

## 5. Component B — episode-level policy selector

- **Model:** same families as A; CV on dev selects k (prefix length) and the
  model.
- **Decision target:** from the first-k-turns prefix, predict which arm
  (standard / evidence / confidence) maximizes the joint outcome on this pair.
- **Held-out evaluation (off-policy):** compare, per pair, the selector's
  chosen arm's observed outcome against (i) each fixed arm's observed outcome
  and (ii) the best fixed arm per model (the existing B28 result). Report
  per-model lift and paired tests where the pairing is valid (same pair, same
  arms, logged outcomes).
- **Same off-policy caveat** as A, stated once for both components.

## 6. Outputs

- Code: `src/eval/trajectory_features.py`, `src/eval/learned_gate.py`,
  `src/eval/policy_selector.py`, plus `scripts/` helpers; tests in
  `tests/eval/`.
- Artifacts: `results/analysis/learned_gate_<date>/` (features, CV tables,
  held-out replay scores, selector lift, figures).
- Docs: RESULTS.md **B31** entry (exploratory, $0, adaptation notes);
  poster/report figures from section C.

## 7. Section C — consolidated cross-model analysis

Independent of A and B but sharing the feature pipeline: pooled cross-model
hard-pair covariates (p0039, p0339, …), confidence-policy reliability curves,
feature→outcome regressions, poster figures. Feeds the report and poster
regardless of how A and B turn out.

## 8. Testing

- Offline unit tests with fakes (no network, no live calls), following the
  existing `tests/` conventions.
- Leakage-guard tests (per-turn cutoff).
- Determinism: fixed seeds; identical inputs give identical outputs.
- Regression: the existing suite must pass unchanged (`python -m pytest tests/ -q`).

## 9. What this is not

- Not fine-tuning or live RL training — that is future work after Dec 4
  (hundreds of rollouts, GPU budget, fingerprint discipline would all be
  needed).
- Not hypothesis evidence for the pre-registered endpoints (E1.x–E5.x); it is
  an exploratory add-on reported after them.
