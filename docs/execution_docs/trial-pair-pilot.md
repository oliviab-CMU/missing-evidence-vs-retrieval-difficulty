# Early pilot on the trial pairs (parallel with the production audit)

**Purpose:** a screen for agent-side problems while the production audit
runs: floor or ceiling, inert interventions, the exhausted rate at 15 vs 8
turns, and the gap between strict and lenient scoring. Agent behavior does not
depend on the audit, so this does not need to wait for it.
**Not a result.** These are the 16 trial pairs from `audit_20261119-184320`,
built before the candidate-supply fixes. Nothing here goes in the paper as an
estimate, and calibration/held-out never use these pairs.

**Cost (measured, corrected 2026-11-21):** about **$0.0025 per episode**, i.e.
**$0.04–0.12 per 32-episode run**. The 12-run, 384-episode two-model pilot cost
**$0.95** (DeepSeek $0.46, GLM $0.49), within the original estimate of
$1.5–2.5. Episodes at cap 15 use about 13k–39k input tokens.
Compute spend with `python -m src.eval.cost results/pilot/*.jsonl`. **Never sum
the `total_cost_usd` column:** it is the client's running total, and summing it
produced the earlier, wrong figure of "$0.03–0.13 per episode, ~10× the
estimate, $20–22 for the pilot" (see Adaptations).
**Runtime (estimated):** about 5–10 min per run with `--workers 8`.

## Prerequisites
- Branch `fix/pilot-readiness-2026-11-19` (or `main` after it merges), with the
  commit checked out and no local edits: results record `git_commit`.
  *(Met 2026-11-20: main at `8eadc36`, clean tree.)*
- `.env` with `SAIL_API_KEY`, `SAIL_BASE_URL`, `SAIL_MODEL` (DeepSeek primary),
  `SAIL_PRICE_IN/OUT`. *(Met; the post-fix smoke re-run passed on both models —
  see `../pilot_results/smoke-test-2026-11-20.md`.)*
- The trial audit directory `src/data/audit_20261119-184320/` (gitignored; copy
  it from the teammate who ran it). It must contain `dev_pairs.jsonl` and
  `pairs_fingerprint.json`. *(Met on the pilot machine.)*

## Steps
```sh
# 0. Point the run side at the trial set (if no audit has finished here yet).
cat src/data/CURRENT_AUDIT 2>/dev/null || echo 20261119-184320 > src/data/CURRENT_AUDIT

# 1. Primary model (DeepSeek from .env): 5 policies at the pilot cap (15), plus standard at 8.
for p in standard confidence evidence evidence_record scratchpad; do
  python -m src.run_experiment --pilot --policy $p --max-turns 15 --workers 8 | tail -2
done
python -m src.run_experiment --pilot --policy standard --max-turns 8 --workers 8 | tail -2

# 2. Second model (prices keep cost accounting right).
export SAIL_MODEL=zai-org/GLM-5.3-Flash SAIL_PRICE_IN=0.08 SAIL_PRICE_OUT=0.28
for p in standard confidence evidence evidence_record scratchpad; do
  python -m src.run_experiment --pilot --policy $p --max-turns 15 --workers 8 | tail -2
done
python -m src.run_experiment --pilot --policy standard --max-turns 8 --workers 8 | tail -2
unset SAIL_MODEL SAIL_PRICE_IN SAIL_PRICE_OUT

# 3. Full-context control (no tools; whole pool in the prompt), both models.
python -m src.run_experiment --full-context --split dev --allow-untracked
SAIL_MODEL=zai-org/GLM-5.3-Flash SAIL_PRICE_IN=0.08 SAIL_PRICE_OUT=0.28 \
  python -m src.run_experiment --full-context --split dev --allow-untracked
```
Pilot `--n` defaults to 20, so all 16 trial pairs run. Every pilot writes
`results/pilot/<policy>_dev_<model>_<ts>_<id>.jsonl`.

**Interaction with the production audit:** the audit repoints `CURRENT_AUDIT`
only after it finishes. A pilot started after that fails loudly ("--pairs does
not match the frozen dev set") instead of mixing sets. If that happens, run the
remaining commands with
`--pairs src/data/audit_20261119-184320/dev_pairs.jsonl` after resetting
`echo 20261119-184320 > src/data/CURRENT_AUDIT`, then point `CURRENT_AUDIT`
back at the new audit.

## What to read in the output
The second-to-last line is `pilot_summary`; the last line is engagement.
| Field | Look for |
|---|---|
| `by_condition.available.success_rate` vs `success_rate_lenient` | A large gap means wording still fails strict scoring |
| `by_condition.*.categories.exhausted` | How often the cap decides; compare cap 8 with cap 15 for standard |
| `both_decisions_rate` vs `both_decisions_rate_exhausted_as_abstain` | A large gap means the budget, not recognition, wins missing twins |
| `relation_engaged_rate` (evidence, evidence_record) | ≥ 0.5 proposed threshold |
| `report_turn_rate` (confidence) | ≥ 0.8 proposed threshold |
| `forced_abstain_rate` | Forced stops on available twins mean premature abstention risk |

Then apply the go/no-go criteria in
`docs/pilot_results/model-fit-review-2026-11-17.md` (n=16 makes this a screen,
not an estimate), and read about 5 traces per policy:
`python -m src.eval.render_trace results/pilot/<file>.jsonl --pairs src/data/audit_20261119-184320/dev_pairs.jsonl | less`.
Record findings in `docs/pilot_results/trial-pair-pilot-<date>.md`.

## Adaptations
- 2026-11-20: pilot cap changed 8 → 15, with the probe at 8 (spec amendment 2026-11-20 A).
  Optional now: the production audit (1–3 h) yields real dev pairs the same day.
- 2026-11-20 (evening): first DeepSeek runs measured $0.03–0.07 per episode
  (~10× the original estimate). Cost section updated with measured numbers;
  the full two-model pilot projects to about $20–22.
  **Corrected 2026-11-21:** those figures summed the per-row running total
  `total_cost_usd`, overstating spend about 25×. The recomputed pilot cost is $0.95
  (`python -m src.eval.cost`). Rows now carry `episode_cost_usd`.
