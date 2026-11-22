# Cost accounting fix — 2026-11-21

**Status:** fixed (branch `fix/episode-cost-field`); docs corrected
**Spend:** $0 (offline recomputation from the committed `results/pilot/*.jsonl`)

## Purpose
The trial-pair pilot was reported as costing $23.52, about 10× the estimate.
Recomputing from the committed episode files contradicted that: 14k–39k input
tokens per episode at $0.07–0.08 per million tokens is about $0.001–0.003 per
episode, not $0.03–0.13.

## Finding
Each results row stored `total_cost_usd`, which is the LLM client's **running
total** when the row was written. Summing that column counts every earlier
episode again in each later row. For a 32-episode run that overstates spend by
roughly the number of rows divided by two.

| 12 pilot runs, 384 episodes | Total |
|---|---|
| Sum of per-turn costs in the traces | $0.87 |
| Final running total per run (true spend, including truncation retries) | **$0.95** |
| Sum of the running-total column (what was reported) | $23.37 (+ smoke ≈ $23.52) |

Per-run reported figures (standard $2.08, confidence $2.18, evidence $0.91,
evidence_record $1.86) match the column sum exactly. True per-episode cost is
about $0.0025, in line with the original $1.5–2.5 pilot estimate.

## Fix
- `LLMClient` keeps per-thread cumulative usage. `_run_one_episode` records the
  before/after difference as `result["episode_usage"]` and as the row field
  `episode_cost_usd`. This is correct under `--workers`, because an episode runs
  on a single thread, and it includes truncation retries and failed calls.
- `total_cost_usd` stays for compatibility, documented in code as a running
  total that must never be summed.
- `python -m src.eval.cost <files>` reports run spend: the sum of
  `episode_cost_usd`, or for legacy files the final running total.
- `--pilot` prints `run_cost_usd`.
- Tests: `tests/eval/test_cost.py` and two tests in
  `tests/test_run_experiment_tracking.py` (parallel workers, per-thread
  isolation). Suite: 465 passed.

## Interpretation
Behavioral findings of the pilot are unaffected. Budget conclusions change:
- The full-context control was not budget-blocked.
- Calibration (~3,200 episodes) and held-out (~4,000 episodes) project to about
  $8 and $10 at $0.0025 per episode (estimated; GLM missing twins run longer).
- The $25 cap is not binding for the remaining plan; the audit judge (about
  $10–15, estimated) is the largest item.

## Corrected docs
`trial-pair-pilot-2026-11-20.md`, `session-summary-2026-11-20.md`,
`execution_docs/trial-pair-pilot.md`: corrected figures plus dated correction
notes that keep the original numbers on record.

## Adaptations
- 2026-11-21: run spend is computed with `src.eval.cost`, never by summing
  `total_cost_usd`.
