# Offline trajectory-signal analysis: design spec (v2)

**Date:** 2026-11-27 (v2, same day; v1 is in git history at commit 497f9f0)
**Owner:** Claude (implementation), Olivia + Juliana (decisions)
**Status:** v2 drafted 2026-11-27 after review of v1; **replaces v1 once Olivia
signs off**. Nothing from v1 or v2 is implemented yet.
**Deadline:** report Dec 4, 2026; poster Dec 1/3
**Spend:** $0. No model, judge or container calls. **No live phase.**
**Command reference:** [RUNBOOK.md B8](../../RUNBOOK.md#b8-offline-trajectory-signal-analysis-offline-0) ·
**Work plan:** [RESULTS.md step 14](../../RESULTS.md) (rows 14a–14f) ·
**Implementation plan:** [plans/2026-11-27-learned-policy-analysis.md](../plans/2026-11-27-learned-policy-analysis.md)

## 0. What changed from v1, and why

v1 proposed a learned stopping gate (A), an episode-level policy selector (B),
a cross-model analysis (C), and a live phase (`--policy learned`, a
cross-fingerprint compare mode, and a `standard_v2` prompt). Every change below
was checked against the code, the logged runs, or the docs.

| v1 | v2 | Reason |
|---|---|---|
| Gate label: positive iff `success and action == "answer"`, copied onto every turn of the episode | Two labels, both used as **targets for discrimination, not stop decisions**: twin condition (missing vs available) and episode success | Correct abstentions on missing twins were labelled negative, so the gate learned that recognising missing evidence is not a reason to stop. Copying the episode label to every turn makes turn 1 of a correct episode a "stop now" example; the model learns "this episode is going well", not "stop now". The gate also had no way to say *which* way to stop (answer or abstain), which is the project's research question. |
| Held-out replay reported a joint lenient/strict score | Dropped. Held-out evaluation is per-turn discrimination (AUC) on the logged trajectories | When the gate fires before the logged stop there is no logged answer for that turn, so the outcome cannot be scored offline. v1's own `replay()` returned only `episodes` and `mean_stop_turn`. |
| One gate trained on all dev logs pooled: four calibration sweeps (all grid values), dev full-context controls, gemma and GLM-5.3 standard dev | One model per **(model, arm) cell**, trained only on that cell's dev file at the selected gate value | Pooling models, arms and gate settings conflicts with AGENTS.md rule 7. B30 found gate behaviour does not transfer across models. Full-context controls have no search trajectory. GLM-5.3 is set aside. |
| (B) Policy selector over standard / evidence / confidence | Dropped | No in-scope model has all three arms on dev: DeepSeek and GLM-5.3-Flash have only evidence and confidence sweeps; gemma has only standard (checked in `results/` and `results/pilot/`). v1's own check would refuse. Prefix features also reveal the arm (`record_*` is non-zero only under evidence; confidence is logged only under confidence), and choosing an arm after k turns of one arm is not implementable. |
| Logistic regression vs gradient-boosted trees via scikit-learn ("already installed, 1.9.0") | L2 logistic regression in numpy | scikit-learn is not installed (`.venv` import fails; not in `requirements.txt`). numpy 2.5.5 is present as a dependency of `datasets`. About 200 dev episodes per cell suits a linear model, and its coefficients are reportable. |
| Live phase: `--policy learned` (~$4–6), cross-fingerprint compare mode, `standard_v2` (~$2 + optional $4–6) | **Deferred until after Dec 4** (§7) | The deployed gate would carry the label flaw above. The `standard_v2` prompt was derived from B28 traces, which are held-out, so a held-out confirmation would reuse its design data. DeepSeek and GLM-5.3-Flash have no standard dev run to compare against. v1 also contradicted its own constraint 5 ("no expensive reruns before Dec 4"). |
| Framed as "offline / batch RL", "contextual bandit" | "Supervised analysis of logged trajectories" | Nothing is learned by interaction and no policy is deployed. The selector's evaluation saw every arm's outcome, so it was not a bandit setting either. Graders will check the framing. |

**What is kept from v1:** the per-turn feature module and its leakage guard
(with two feature fixes, §3), section C, dev-train / held-out-evaluate, the
exploratory labelling, and $0 spend.

## 1. Questions

The research question is whether agents can tell missing evidence from
difficult retrieval. A stopping rule helps only if the trajectory tells it
which way to stop. So before building any learned gate, we measure whether
that information is there.

- **Q1 (twin signal, primary).** Before the agent commits, does its trajectory
  distinguish the missing twin from the available twin of the same question,
  and from which turn?
- **Q2 (learned vs hand-set signal).** Within each cell, does a logistic
  combination of trajectory features separate the twins better than the
  cell's own hand-set signal? The baselines are: confidence arm, the latest
  reported confidence; evidence arm, turns since the last evidence-record
  progress; standard arm (no gate), reads so far (a naive baseline).
- **Q3 (outcome forecast, secondary).** The same setup with the label
  "episode succeeds (lenient)".
- **Q4 (learned abstain-stopping policy).** Does an abstain-early rule
  learned on dev improve joint success on held-out over the logged arm? The
  rule abstains at the first pre-commit turn where P(missing) ≥ τ. Unlike
  v1's gate, this policy is **scored exactly** by replaying the logs (§4b).
- **Diagnostic table.** Mean held-out P(missing) at the last pre-commit turn,
  by final outcome category. For example: do premature or forced abstentions
  on available twins already look missing-like before the agent stops?

**Reading rule (stated before any result is seen).** In a cell, "early twin
signal" means the held-out Q1 AUC has a 95% CI lower bound above 0.6 at
turn 3.
- If a cell shows early signal, a learned three-way gate (answer / abstain /
  continue) is worth building after Dec 4, with on-policy evaluation (§7).
- If AUC stays near 0.5 until the commit turn, no stopping rule built from
  these features can separate the two decisions in that cell. The bottleneck
  is the search behaviour, not the stopping rule. That is a reportable
  negative result.
- **Q4 has no significance claim.** It reports the paired held-out difference
  in joint success (Newcombe CI, mid-p McNemar) as exploratory. If dev picks
  "never fire", the learned rule adds nothing in that cell, and that is the
  result.

## 2. Hard constraints (non-negotiable)

1. **Offline only, $0.** No model, judge or container calls. No changes under
   `src/agents/`, `src/env/` or `src/run_experiment.py`; `code_sha256` stays
   `5e4d4255bc31`. New code lives in `src/eval/`, tests in `tests/eval/`.
2. **Five cells, never pooled.** Train on the cell's dev file only and
   evaluate once on the same cell's held-out file:

   | Cell | Dev (train) | Held-out (evaluate) |
   |---|---|---|
   | DeepSeek × evidence p6 | `results/pilot/calibration_deepseek-…_evidence_…_6.jsonl` | `results/evidence_heldout_deepseek-…_evpatience6_*.jsonl` |
   | DeepSeek × confidence 0.5 | `results/pilot/calibration_deepseek-…_confidence_…_0.5.jsonl` | `results/confidence_heldout_deepseek-…_thresh0.5_*.jsonl` |
   | GLM-5.3-Flash × evidence p6 | `results/pilot/calibration_zai-org-glm-5-3-flash_evidence_…_6.jsonl` | `results/evidence_heldout_zai-org-glm-5-3-flash_evpatience6_*.jsonl` |
   | GLM-5.3-Flash × confidence 0.5 | `results/pilot/calibration_zai-org-glm-5-3-flash_confidence_…_0.5.jsonl` | `results/confidence_heldout_zai-org-glm-5-3-flash_thresh0.5_*.jsonl` |
   | gemma-4-31B-it × standard | `results/standard_dev_google-gemma-4-31b-it_*.jsonl` | `results/standard_heldout_google-gemma-4-31b-it_*.jsonl` |

   The dev values match the held-out arms: p6 and 0.5 were the
   `.selection.json` choices for both models. All ten files load through
   `src.eval.analysis.load_run` (checked 2026-11-27: 200 dev and 500 held-out
   episodes each, no infrastructure errors).

   **Out of scope:**
   - GLM-5.3 (set aside 11-27).
   - Full-context controls (no search trajectory).
   - Non-selected calibration grid values (different gate settings).
   - Evidence_record arms, standard arms of DeepSeek and GLM-5.3-Flash, and
     gemma evidence/confidence. None of these has a dev counterpart.
3. **Leakage guard.**
   - Never a feature: `condition`, the gold answer, the agent's answer,
     `retrieval.*` support-read telemetry, the outcome category, `pair_id`.
   - Features for turn *t* come from `trace[:t]` only.
   - Q1–Q3 use **pre-commit rows only**: every trace entry except the last.
     The final entry holds the terminal call (or the turn before a forced
     stop), so the agent's decision and its commit-turn confidence never
     enter a feature.
   - Episodes with a single trace entry contribute no rows; their count is
     reported per cell.
4. **Provenance check, refused on mismatch.**
   - Train and eval runs must share `model`, `policy`, `evidence_patience`,
     `confidence_threshold`, `max_turns` and `code_sha256`.
   - Train `split` must be `dev` and eval `split` must be `heldout`.
   - The two runs' pair IDs must be disjoint.
5. **Held-out is evaluated once.**
   - Regularisation is chosen on dev by grouped CV before any held-out row is
     scored.
   - Output directories that already exist are refused.
   - Every output JSON carries `"exploratory": true` and
     `"scope": "post-hoc, never hypothesis evidence"`.
6. **Pairs are the sampling unit.**
   - CV folds group by `pair_id`, so both twins are always in the same fold.
   - Confidence intervals come from a pair-cluster bootstrap.
   - The pair-level concordance (§4) compares the two twins of the same
     question directly.
7. **Determinism and dependencies.** Seeds are fixed (fold assignment and
   bootstrap use `numpy.random.default_rng(0)`; 2,000 bootstrap reps). No new
   packages: numpy and the standard library only.

## 3. Features (shared module)

`src/eval/trajectory_features.py`, read-only over trace entries as
`src/agents/harness.py` writes them. Keys were checked against a real run:
`tool_events[].call.function.{name,arguments}`; search results as
`[[idx, title, text], …]`; `confidence`; `read_grace`; `reminded`;
`tokens_in` and `tokens_out`; and `record_snapshot`, which holds
`{relations, linked_passages, unresolved, last_progress_turn, …}`.

Per-turn features (cumulative unless noted):
- turn index;
- searches so far / this turn; distinct queries; distinct result titles;
- reads so far; read-grace this turn; reminded this turn;
- record relations / links / unresolved;
- **turns since record progress** (replaces v1's raw
  `record_last_progress_turn`, which is `None` outside evidence runs and
  absolute rather than relative);
- **last confidence** (new; the confidence gate acts on recent reports),
  mean confidence, min confidence;
- context tokens (the latest call's `tokens_in`); tokens out so far.

Columns that are constant within a cell's dev rows are dropped at training
time and listed in the output. Examples: confidence columns in evidence and
standard cells (confidence is only logged under the confidence policy), and
record columns outside evidence cells.

## 4. Model and evaluation (one cell at a time)

- **Rows:** one per (episode, pre-commit turn). In training, each episode's
  rows are weighted 1/(its row count) so long episodes do not dominate.
- **Model:** features are standardised with dev means and SDs. The model is an
  L2-penalised logistic regression fitted by Newton/IRLS (intercept not
  penalised). λ ∈ {0.01, 0.1, 1, 10} is chosen by 5-fold pair-grouped CV on
  dev, using mean episode-weighted AUC. The final model is refitted on all dev
  rows. Standardised coefficients are reported.
- **Baseline signal:** the cell's hand-set feature (§1). Its direction is set
  on dev (negated if its dev AUC < 0.5) and frozen before held-out scoring.
- **Held-out, per turn t ∈ {1,…,6} and at "last pre-commit turn":**
  - n episodes (with n missing and n available);
  - learned AUC, baseline AUC and ΔAUC;
  - 95% percentile CIs from a pair-cluster bootstrap. Reps where a class is
    absent are skipped and counted.
- **Pair concordance at t:** among pairs whose two twins are both still
  pre-commit at turn t, P(score_missing > score_available), with ties counted
  as ½. Pair bootstrap CI. This is the matched-pair version of Q1.
- **Survivorship (stated with every table):** the episodes still searching at
  turn t are a selected, harder subset, so AUCs at different t describe
  different populations. Per-turn n is always shown. "Last pre-commit turn"
  is the one population-complete view.
- **Q3:** the same pipeline with label = lenient success from
  `src.eval.metrics.classify_episode`. Strict success is reported alongside.
- **Diagnostic table:** for each outcome category (from `classify_episode`)
  and condition, the n and mean held-out P(missing) at the last pre-commit
  turn.

## 4b. Q4: abstain-stopping policy, exact offline replay

**Why this is exact.**
- The policy can only *abstain early*. An abstention at turn t has a known
  outcome without any model call: success on a missing twin, failure on an
  available twin.
- Firing only truncates a trajectory, so turns 1…t are exactly the logged
  ones.
- If the policy never fires, the logged outcome stands.
- The evaluated object is the composite **logged arm (its own gate still
  active) + learned early abstention**.
- This is not true of "stop and answer", whose answer at turn t was never
  logged. That is why v1's gate could not be scored.

**Method.**
- Policy: abstain at the first pre-commit turn where the Q1 model's
  P(missing) ≥ τ.
- τ is chosen from {0.5, 0.6, 0.7, 0.8, 0.9, 0.95, never} on dev, using
  **out-of-fold** scores (pair-grouped CV, so a pair is never scored by a
  model trained on it). The objective is the project's calibration objective,
  `joint_success_then_available_success_then_fewer_turns` (lenient). Ties go
  to the less aggressive choice.
- Held-out: the model refitted on all dev rows, with the frozen τ, is applied
  once.

**Report per cell:**
- policy vs logged joint success, using the existing
  `stats.paired_comparison` (risk difference with Newcombe CI, mid-p
  McNemar);
- episodes fired;
- missing twins **rescued**: they failed in the log and are now correct
  abstentions;
- available twins **lost**: they succeeded in the log and are now abstained;
- mean turns saved.

**Framing.** This is offline policy learning for an optimal-stopping problem
over logged trajectories. It is the offline step toward RL on the controller
(§7), not RL itself.

## 5. Section C: consolidated cross-model analysis (kept from v1)

- **E5.1 / E5.2 across the in-scope held-out matrix** with the existing
  `src.eval.analysis` (all three models, all logged arms, plus closed-book
  files where they are clean).
- **Confidence reliability:** confidence arms only. For each episode, take
  the last reported confidence, *including* the commit turn. That is allowed
  here because this is a description, not a predictor. Bin into 5 equal-width
  bins and report lenient success rate and n per bin, per model and
  condition.

## 6. Outputs

- **Code:** `src/eval/trajectory_features.py`, `src/eval/twin_signal.py`;
  tests in `tests/eval/test_trajectory_features.py`,
  `tests/eval/test_twin_signal.py`, `tests/eval/_trace_helpers.py`.
- **Artifacts:** `results/analysis/twin_signal_<date>/<cell>/` holds
  `model.json` (coefficients, λ, CV table, dropped columns),
  `heldout_by_turn.json`, `concordance.json`, `categories.json`,
  `q3_by_turn.json` and `abstain_policy.json`. `results/analysis/twin_signal_<date>/reliability.json`
  and `consolidated/` hold section C.
- **Docs:** a RESULTS.md **B32** entry (exploratory, $0, with Adaptations) and
  poster/report figures (AUC-by-turn per cell; coefficient table).
  B31 logs this v2 revision.

## 7. Deferred until after Dec 4 (not in this plan)

Each item lists what it would need before it is worth doing.

- **Learned stopping gate deployed live (`--policy learned`).** Needs Q1
  showing early signal (§1 reading rule), a three-way label (answer / abstain
  / continue), and on-policy evaluation, i.e. new live runs. It would produce
  a new fingerprint and need a reviewed cross-fingerprint comparison path.
- **Prompt intervention `standard_v2`.** Needs a prompt designed from dev
  traces only, a matching standard dev baseline under the same fingerprint,
  and dev-only testing first.
- **Per-episode policy selection.** Needs all arms logged on the same dev
  pairs per model, and a selection point before any arm-specific turn.
- **RL on the stopping controller (frozen LLM).** Learn a controller with
  actions {continue, ask the model to commit now, abstain now} from live
  dev rollouts with exploration, then test it once on held-out. Sail credits
  cover it: about $0.15–0.55 per dev run and $1.4 per held-out run (measured
  from the existing runs). The real costs are a harness change (new
  fingerprint) and same-fingerprint baseline reruns. Prerequisite: Q4
  shows the learned stopping signal is useful. Needs a team decision and
  budget.
- **RL fine-tuning of model weights.** Sail is an inference API, so it needs
  separate GPU budget. This is the "future work" line in the report.

## 8. Testing

- Offline unit tests on synthetic traces (no network, no live calls),
  following `tests/` conventions.
- **Leakage-guard tests:**
  - `latest_turn_features(trace[:t]) == turn_features(trace)[t-1]`;
  - pre-commit rows never include the last entry;
  - no forbidden key appears in any feature row.
- **Math tests:**
  - AUC against hand-computed values, including ties;
  - logistic regression recovers a separable signal;
  - CV folds never split a pair;
  - the bootstrap is deterministic under a fixed seed.
- **Q4 replay tests:**
  - firing at the first turn ≥ τ;
  - never-fire equals the logged outcome;
  - joint success needs both twins;
  - τ selection, including "never";
  - cross-fit scores are out-of-fold and deterministic.
- **Refusal tests:** provenance mismatches, an existing output, a
  single-class label.
- **Regression:** `python -m pytest tests/ -q` passes with zero changes to
  existing tests.
