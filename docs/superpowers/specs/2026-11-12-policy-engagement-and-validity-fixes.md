> Historical specification. Mechanics and run procedures amended by [2026-11-13 ablation readiness](2026-11-13-ablation-readiness.md), which takes precedence where they differ.

# Policy Engagement & Statistical Validity Fixes — Design Spec

**Date:** 2026-11-12
**Status:** Approved (user approved approach via Q&A: tool-based confidence, progress-based evidence patience, separate JUDGE_\* prefix, scaffold-only pilot); implemented and merged into the 2026-11-09 framework spec
**Supersedes parts of:** `2026-11-09-experiment-framework-design.md` §6 (policy mechanics), §5 (audit judge) — as of 2026-11-12 that document's §5/§6 are amended to match this spec, so the two no longer disagree

## Problem

A methodological review (2026-11-10) found that as implemented, the experiment
cannot support its headline claim, for three reasons:

1. **Both interventions are inert.** The confidence policy parses confidence
   only from plain-text turns, which a tool-calling model almost never emits
   mid-episode — the policy collapses into "standard + one prompt line." The
   evidence-record policy force-abstains only after 2 turns with *no tool
   calls at all*, so an agent that keeps searching on a missing twin runs to
   the turn cap and scores `exhausted`. The diagnostically interesting agents
   are exactly the ones that keep searching.
2. **The primary statistic measures the wrong contrast.** `aggregate()` pairs
   (available success, missing success) *within a condition* — the
   available-vs-missing gap, identical in structure for all three policies.
   The hypothesis is a *between-policy* claim and needs per-pair cross-policy
   success differences on each condition.
3. **Judge/agent circularity.** The audit gates use the same `LLMClient` as
   the episode agent. A model that cannot distinguish missing evidence from
   difficult retrieval over-passes gate 2 — the exact blindness under study.

Secondary issues also fixed here: gate-1 verdicts are recomputed for every
distractor retry (waste); audit `--n` is sized by guesswork (no yield
measurement); pool-duplicate distractors are possible; `gold_leak` checks only
the distractor, not the rest of the missing pool; the confidence prompt leaks
the threshold number; no engagement telemetry exists to detect a silently
inert evidence policy; no calibration/pilot CLI exists; turns-to-abstain is
not summarized.

## Decision 1: confidence policy reports via a tool

A `report_confidence` tool is added for the confidence policy only. The system
prompt instructs the model to call it at least once per turn alongside task
tools.

- **Stopping rule:** the harness abstains only after `conf_patience` (default
  2) *consecutive* turns whose most recent `report_confidence` value is below
  the threshold. A single early low report no longer force-abstains.
- **Threshold:** a required constructor argument on `Harness`
  (`confidence_threshold`, default 0.3), so calibration can vary it; the
  prompt no longer states the number ("The harness may stop you if your
  confidence stays low").
- Plain-text confidence parsing is **removed**; `confidence_parse_failures`
  becomes `confidence_unreported_turns` (turns with no `report_confidence`
  call), which is logged per episode and aggregated in the summary.

## Decision 2: evidence-record patience is progress-based

`EvidenceRecord.should_abstain` changes to: abstain iff unresolved relations
remain AND `turn - last_progress_turn >= patience`, where progress = a new
linked passage or a new noted relation. Searching without finding no longer
resets the clock.

- `patience` becomes a required constructor argument on `Harness`
  (`evidence_patience`, default 2), logged in run config/variant tags.
- `last_activity_turn` is kept and logged in snapshots (the old activity clock
  is recoverable from traces), but no longer drives stopping.
- Prompt updated: "The harness will abstain on your behalf if required
  relations stay unresolved while you stop finding new evidence."

## Decision 3: separate judge model

New env prefix `JUDGE_BASE_URL` / `JUDGE_API_KEY` / `JUDGE_MODEL` (and optional
`JUDGE_PRICE_IN`/`JUDGE_PRICE_OUT`). `run_experiment.py --audit` builds the
judge from `JUDGE_*`; if any is unset it falls back to the agent's
`--model-config` config and prints a warning naming the circularity risk.
`.env_template` documents the new keys. Judge and agent clients keep separate
token/cost ledgers; audit cost is reported in the fingerprint.

## Decision 4: judge answers are verified, not just trusted

Gates 1 and 2 ask the judge for `{"derivable": bool, "answer": string|null}`.
The harness now cross-checks the judge's answer against gold + aliases:

- **Gate 1 (available):** `derivable=true` with a non-gold-matching answer →
  verdict fails with reason `judge_answer_mismatch`.
- **Gate 2 (missing):** if the judge's answer matches gold → definitive
  leakage → verdict fails with reason `judge_answer_leak`, regardless of
  `derivable`.

## Decision 5: cross-policy paired CI as the primary statistic

New `src/eval/cross_policy.py`: given per-policy outcome lists keyed by
(pair_id, condition), compute per-pair success differences between two
policies per condition, and the paired bootstrap CI over those diffs. Wired
into a new CLI entry `run_experiment.py --compare` that loads two results
JSONL files (`--compare-a`, `--compare-b`) and prints/writes the CI table.
The within-condition paired CI is retained (descriptive), clearly labeled
`within_condition_paired_ci` in the summary; the cross-policy CI is added as
`cross_policy`. `aggregate()` also gains `mean_turns_to_abstain`
per condition (mean turns over episodes ending in abstain only).

## Decision 6: audit efficiency + construction fixes

- **Gate-1 caching:** gate 1 tests the available twin, which never changes
  across distractor retries for the same pair. `audit_and_freeze` caches the
  gate-1 verdict per `pair_id` and reuses it.
- **Yield measurement:** `--audit` prints and stores in the fingerprint
  `{"yield": passed/candidates, "n_candidates": N}` so `--n` can be sized as
  `350 / observed_yield`.
- **Duplicate distractor guard:** `generate_candidates` skips candidates whose
  (title, text) already appears in the target pool.
- **Whole-pool leak check:** `gold_leak` scans the entire missing-twin pool
  (minus the gold-supporting paragraphs of *other* hops), not just the
  distractor. Precisely: flag if a gold answer/alias (len ≥ 2 normalized)
  appears in any pool paragraph other than the removed bridge slot's original
  supporting paragraph — the distractor slot itself is already checked;
  the remaining check is the *rest* of the pool. For 2-hop, supporting
  paragraphs are the hop-1 paragraph and the bridge; the hop-1 paragraph is
  legitimately allowed to contain the intermediate answer (not the final
  gold). Gold in a non-supporting paragraph of the missing pool = leak.

## Decision 7: engagement telemetry

Per-episode result dict gains `engagement` for evidence policy:
`{"relations_noted": int, "links_made": int, "forced_abstain": bool,
"progress_stall_turn": int|None}` and for confidence policy:
`{"reports_made": int, "unreported_turns": int, "forced_abstain": bool}`.
`aggregate()` adds `policy_engagement` summary fields. The pilot CLI (below)
prints these so a silently inert policy is visible before the data decision.

## Decision 8: calibration/pilot scaffolding (no credit spend in this work)

`run_experiment.py --pilot` runs episodes like the main path but with small
`--n` and a results path under `results/pilot/`, and `--calibrate` sweeps
`confidence_threshold` over a grid on dev pairs, printing per-threshold
(success-rate available, abstention missing, engagement) so the threshold can
be picked. Both are scaffolded, fully tested with FakeLLM, and documented —
execution on real credits is deferred to the user (standing repo constraint).

## Non-goals

- No changes to pair construction order, twin schema, or freezing flow beyond
  the fixes above.
- No AURC/risk-coverage curves, time-to-abstain *curves* (point estimate only).
- No real API calls, container starts, or credit spend in this work.
- 3-hop questions remain out of scope.

## Testing

Mirror test file per module change; all existing tests keep passing except
where semantics deliberately changed (confidence text parsing, activity-based
patience) — those tests are updated to the new contracts in the same task as
the change. New tests for: cross-policy CI, judge answer verification,
gate-1 caching, duplicate distractor skip, whole-pool leak, engagement
fields, pilot/calibrate CLIs (FakeLLM-driven), turns-to-abstain summary.

## Workflow constraints

- All work on the `config` branch, committed at logical points.
- Subagents used for implementation and independent review passes, including
  a final general review.
