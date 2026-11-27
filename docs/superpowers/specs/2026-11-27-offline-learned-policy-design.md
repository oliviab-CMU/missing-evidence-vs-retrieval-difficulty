# Offline learned-policy analysis: design spec

**Date:** 2026-11-27 · **Owner:** Claude (implementation), Olivia + Juliana (decisions)
**Status:** approved in conversation 2026-11-27; pending implementation plan
**Deadline:** report Dec 4, 2026; poster Dec 1/3
**Spend:** offline phase $0 (no model or judge calls). Live phase (added
2026-11-27, §10–§11): projected **$10–14**, **hard stop $25**. Team sign-off
required before the first live command.
**Command reference:** [RUNBOOK.md B8](../../RUNBOOK.md#b8-offline-learned-policy-analysis-offline-0) ·
**Work plan:** [RESULTS.md step 14](../../RESULTS.md) (rows 14a–14g)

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

1. **No code changes under the run fingerprint** (`src/agents/`, `src/env/`)
   — **for the offline phase** (§3–§8). `code_sha256` stays `5e4d4255bc31`.
   The freeze that ran from calibration through Stage B has ended (Stage B
   finished 2026-11-26), so the **live phase (§10–§11) may change agent code**;
   it produces a **new fingerprint**. `--compare` refuses cross-fingerprint
   comparisons, which keeps all pre-existing results untouchable; §10.3 adds
   an explicitly-flagged exploratory comparison path in `src/eval`.
   The five existing policies are never modified — `--policy learned` is
   new code, not a changed policy.
2. **No live runs in the offline phase.** Train and evaluate on logged
   artifacts only. The live phase (§10–§11) is separate, budgeted, and gated
   on team sign-off.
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

## 6b. Live phase outputs (added 2026-11-27)

- Code: `--policy learned` in the harness (new policy; the existing five are
  untouched), loading the trained gate from a model file whose SHA is recorded
  in the run metadata.
- Artifacts: `results/learned_heldout_<model>_<date>.jsonl` runs (tracked,
  wandb required, same as every main run) and
  `results/analysis/learned_gate_live_<date>/` for the comparisons.
- Docs: RESULTS.md **B32** entry.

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
  needed). The live phase trains nothing; it only *deploys* the offline-trained
  gate.
- Not hypothesis evidence for the pre-registered endpoints (E1.x–E5.x); it is
  an exploratory add-on reported after them.

## 10. Live phase — learned gate deployed as `--policy learned` (added 2026-11-27)

**Purpose:** turn the offline gate into the offline-to-online story: a policy
learned from dev logs, deployed live, tested on held-out pairs it never saw.

### 10.1 Harness change

- `--policy learned`: the agent runs the standard loop, but the stopping
  decision is the learned gate's — at each turn the harness extracts the same
  features as `src/eval/trajectory_features.py`, runs the trained model, and
  stops (forces answer or abstain) when the gate fires. The gate model file is
  loaded by path; its SHA256 is recorded in `run_config`.
- Feature extraction is **shared code** between offline evaluation and the
  live policy (one module, two callers) so the deployed gate is exactly the
  offline-evaluated gate.
- The existing five policies and their prompts are not modified. This is a new
  branch of the policy dispatch, so no existing behavior can change.
- This changes agent code → **new `code_sha256`**. Expected and recorded; all
  pre-existing runs keep their fingerprint and `--compare` still refuses them
  against the new ones by default.

### 10.2 Live runs

- **Arm:** `--policy learned` on the 250 held-out pairs × 3 in-scope models
  (DeepSeek, GLM-5.3-Flash, gemma), `--max-turns 15`, tracked, same judge and
  scoring as every main run.
- **No leakage:** the gate trains on dev logs only (constraint 4); the held-out
  pairs were never in training.
- **Budget:** projected $4–6 (three runs at the matrix's ~$1.4–2/run), inside
  the $10–14 live-phase total; hard stop $25.

### 10.3 Comparing across fingerprints

`--compare` refuses fingerprint mismatches by design. Add an explicit
exploratory mode to the comparison path in `src/eval`:
`--allow-cross-fingerprint` (or equivalent), which:
- emits the same paired statistics (lenient joint, mid-p McNemar, Wilson CIs);
- stamps every output file with both fingerprints and an
  `exploratory_cross_fingerprint: true` flag;
- is refused unless the user also passes an explicit acknowledgment flag.

The live learned-gate runs compare against the existing held-out standard /
evidence / confidence arms of the same model. All such comparisons are
exploratory, post-hoc — reported in B32, never mixed with the pre-registered
families.

## 11. Live phase — prompt-intervention v2 (added 2026-11-27)

**Purpose:** a second, independent "show change within the agent" result,
motivated by the diagnosed failure modes in the B28/B30 trace reviews:
stall-and-abstain on hard available twins (GLM evidence: 5 forced abstains,
two without reading either support) and persistence failures / turn-cap
exhaustion under the confidence policy (GLM: 6 turn-cap exhaustions).

### 11.1 Design

- A **revised standard-policy prompt** (new prompt variant, e.g.
  `--policy standard_v2`): targeted prompt additions only — (a) before
  abstaining, require at least one search touching each bridge entity and one
  support read, addressing stall-and-abstain; (b) encourage answer commitment
  when a candidate is supported, addressing persistence failure.
- **Dev-only test first:** dev pairs × 3 models, `--policy standard_v2`,
  ~$2 total. Compare dev-on-dev against the logged standard dev runs
  (same-fingerprint comparisons are impossible — new fingerprint — so this
  uses the §10.3 exploratory comparison path too).
- **Gate:** if dev shows no improvement, report that and stop; if it improves,
  an optional held-out confirmation (~$4–6) is a team decision on Dec 2–3.
- **Honesty:** the prompt edits are post-hoc, derived from traces the team
  already reviewed; exploratory framing, same as everything in step 14.

### 11.2 Budget

$2 (dev, 3 models) + optional $4–6 held-out confirmation. Combined with
§10.2: **$10–14 projected, hard stop $25**. Every live command requires the
wandb check and is tracked.
