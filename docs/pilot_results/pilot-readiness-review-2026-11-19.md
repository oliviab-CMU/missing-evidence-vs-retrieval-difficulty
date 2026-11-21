# Pilot-readiness review — 2026-11-19

**Status:** code changes merged to branch `fix/pilot-readiness-2026-11-19`; three
team decisions pending (below)
**Spend:** $0 — offline review of code and the docs in this folder; no model calls

## Purpose
Before the production audit and the first policy pilot, assess what has been
measured and what could invalidate the headline contrast.

## What has been measured (and what has not)
- Construction/audit: trial yield 16/36 (44%), projected about 55–58% after the
  yield fixes (estimate). The judge census found no false accepts, and every error
  it found only costs yield (`judge-validity-census-2026-11-19.md`).
- Memorization: closed-book 17% DeepSeek / 7% GLM (`retrieval-off-probe`).
- **Agent performance: essentially unmeasured.** Two smoke episodes, both on the
  available twin, both failures (DeepSeek reached the cap; GLM was forced to
  abstain). Both ran before `MAX_SEARCH_K=5` and the removal of the title list,
  which make the task harder.

## Findings
1. **Budget confound.** Forced-stop policies turn stalls into abstentions; standard
   reaches the cap and scores `exhausted` (a failure). A strict missing-twin gain
   can come from the budget alone. Nothing in the analysis measured this.
2. **Scoring vs wording.** Strict exact-match scoring, and the agent prompt had no
   minimal-answer instruction. The judge needed one (7/9 trial gate-1 mismatches
   were wording). Expected effect: available-twin accuracy understated (assumed
   magnitude about 20%, by analogy with the judge; unmeasured for agents).
3. **Turn cap inconsistent.** Pilot decision 8 (`model-fit-review`), but the CLI
   default and the runbook pilot commands used 15.
4. **Inertness.** Evidence forced stopping requires at least one unresolved noted
   relation. An agent that never notes one (DeepSeek smoke: 0 of 18 calls) is
   standard plus unused tools. No pre-declared engagement threshold existed.
5. **Stale runbook.** It named Qwen3.6-35B-A3B, which cannot run synchronously on
   Sail. The second model is GLM-5.3-Flash (`model-selection-2026-11-17.md`).
6. **Precision (estimate):** with about 30% discordant pairs, the paired CI
   half-width is about ±7 pp at 250 held-out pairs and about ±13 pp for the
   roughly 62 held-out hard-quota pairs. The hard stratum is descriptive. The
   quota oversamples hard pairs, so report results per stratum.
7. **Frozen data is gitignored.** Share the production audit directory out of
   band and check `pairs_sha256` on every machine before running.

## Changes made (with regression tests)
- Minimal-answer instruction in `SYSTEM_STANDARD` (all policies):
  `tests/agents/test_harness.py`.
- `success_exhausted_as_abstain` on `Outcome`; the aggregate rates and
  `--compare` rows `joint_cross_policy_exhausted_as_abstain` /
  `cross_policy_exhausted_as_abstain`:
  `tests/eval/test_metrics.py`, `test_cross_policy.py`, `test_report.py`,
  `tests/test_run_experiment_tracking.py`.
- `engagement_summary` reports `relation_engaged_rate` and `report_turn_rate`.
- `--pilot` prints the full aggregate (per-condition rates, categories,
  sensitivity), not just the within-condition CI.
- Runbook: model names, `--max-turns` on pilot/calibration/held-out, early
  trial-pair pilot (`execution_docs/trial-pair-pilot.md`).
- Spec: amendment 2026-11-19 in `2026-11-18-run-readiness.md`.

Suite: 435 passed on top of `main` at `aecd371`.

## Pending team decisions
1. Engagement thresholds (proposed: relations ≥ 0.5, confidence reports ≥ 0.8).
   *(2026-11-20 evening: post-fix smoke re-run met both on both models —
   relations 2–3 per episode, confidence report rate 1.00. Empirically
   supported; still needs team sign-off to freeze.)*
2. Turn cap for calibration/held-out, frozen after the pilot. *(2026-11-20: pilot
   cap set to 15 with a probe at 8, from smoke-test evidence; amendment A.)*
3. Primary scoring rule (strict unchanged unless the pilot's strict/lenient gap
   stays large; decide before held-out).

## Adaptations
- 2026-11-19: created. The exhausted-as-abstain metric is a secondary,
  descriptive sensitivity. The primary endpoint (strict joint contrast,
  `docs/plans/ablation-plan.md`) is unchanged.
