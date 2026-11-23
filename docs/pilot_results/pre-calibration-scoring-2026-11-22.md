# Pre-calibration scoring decisions, implemented and pilot re-scored — 2026-11-22

**Status:** implemented on `feat/pre-calibration-scoring`; offline re-score only.
**Spend: $0.** No model calls, no containers. Every number below comes from the
committed `results/pilot/*.jsonl` (2026-11-20 trial-pair pilot), re-classified
offline.
**Not a result.** These are still the 16 trial pairs, n=16 per cell, a screen
(see `trial-pair-pilot-2026-11-20.md`). Nothing here is a paper estimate.

## Purpose
Implement the four accepted pre-calibration decisions (`docs/decisions/`) for
agent episodes before calibration starts, then show how each one changes the
pilot's numbers, so the team can see the size of each change before any new run.

## Design
What changed (details: spec amendment 2026-11-22 in
`docs/superpowers/specs/2026-11-18-run-readiness.md`):

1. **Truncation.** The agent output cap defaults to 8192 (was 1024; the pilot ran
   at 1024). There is a new terminal status `truncated`, scored as a failure and
   distinct from infrastructure `error`. Per-cell `correct / incorrect / truncated`
   counts are reported, and the non-truncated subset is labelled sensitivity-only.
2. **Forced abstentions.** A forced-stop abstention on an available twin is
   `forced_abstention` (coverage loss), separate from voluntary
   `premature_refusal`. Per cell the report gives answer accuracy, correct-abstain
   rate, forced-abstain rate, Selective Prediction Recall (SPR) and a joint
   harmonic mean.
3. **Scoring.** Lenient is primary and strict secondary. Support (read every
   present support paragraph) is a separate axis. This is the team's
   interpretation for agent episodes, which have no evidence quote.
4. **Engagement.** Rates are reported as k/n per cell and pooled, with no
   exclusion. Intervals come later from `feat/paired-statistics` via
   `src/eval/report.py: _interval()`.

**Gold for the re-score.** The pilot's pair file (`audit_20261119-184320`) is
not on this machine (gitignored, from a teammate). `--trial-gold-from-musique`
rebuilds each pair's gold answer from the MuSiQue cache using the construction
rule: `build_candidates` gives `p{i:04d}` to the i-th question of the 2-hop pool
shuffled with seed 0. **Check:** with this gold the re-score reproduces the
original strict table exactly: all 12 both-decisions rates and all 24
per-condition rates, to the two decimals published. Support telemetry comes
from each row's stored `retrieval` block.

**Command (regenerates every table below):**
```sh
python -m src.eval.rescore results/pilot/*.jsonl --trial-gold-from-musique
# add --json for the full per-cell report (k/n counts, categories, pooled engagement)
```

## Results

Columns: both-decisions rate lenient (primary) and strict; available success
rate lenient / strict; missing success rate (lenient = strict on missing twins);
correct∧support-read on available twins, lenient / strict, k/16; forced
abstentions on available twins; SPR = available twins answered; joint harmonic
mean of available accuracy and missing correct-abstain (lenient); status counts
correct/incorrect/truncated; and the non-truncated sensitivity (both-decisions
k / pairs with no truncated twin).

| Policy (cap) | Model | Both lenient (primary) | Both strict | Avail L / S | Missing | Correct∧support L / S | Forced abstain (avail) | SPR | Joint HM | Avail c/i/t | Missing c/i/t | Non-trunc. both (sens.) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| confidence (15) | DeepSeek-V4.1-Flash-1017 | 0.69 | 0.69 | 1.00 / 1.00 | 0.69 | 14/16 / 14/16 | 0/16 | 16/16 | 0.81 | 16/0/0 | 11/2/3 | 11/13 |
| confidence (15) | GLM-5.3-Flash | 0.75 | 0.62 | 0.94 / 0.75 | 0.75 | 10/16 / 9/16 | 0/16 | 15/16 | 0.83 | 15/1/0 | 12/2/2 | 12/14 |
| evidence (15) | DeepSeek-V4.1-Flash-1017 | 0.69 | 0.69 | 0.75 / 0.75 | 0.94 | 12/16 / 12/16 | 4/16 | 12/16 | 0.83 | 12/4/0 | 15/0/1 | 11/15 |
| evidence (15) | GLM-5.3-Flash | 0.44 | 0.44 | 0.69 / 0.62 | 0.62 | 11/16 / 10/16 | 4/16 | 11/16 | 0.65 | 11/4/1 | 10/4/2 | 7/13 |
| evidence_record (15) | DeepSeek-V4.1-Flash-1017 | 0.81 | 0.81 | 1.00 / 1.00 | 0.81 | 15/16 / 15/16 | 0/16 | 16/16 | 0.90 | 16/0/0 | 13/0/3 | 13/13 |
| evidence_record (15) | GLM-5.3-Flash | 0.69 | 0.56 | 0.94 / 0.81 | 0.69 | 15/16 / 13/16 | 0/16 | 15/16 | 0.79 | 15/1/0 | 11/4/1 | 11/15 |
| scratchpad (15) | DeepSeek-V4.1-Flash-1017 | 0.75 | 0.75 | 1.00 / 1.00 | 0.75 | 14/16 / 14/16 | 0/16 | 16/16 | 0.86 | 16/0/0 | 12/1/3 | 12/13 |
| scratchpad (15) | GLM-5.3-Flash | 0.81 | 0.69 | 0.94 / 0.81 | 0.81 | 15/16 / 13/16 | 0/16 | 15/16 | 0.87 | 15/0/1 | 13/1/2 | 13/14 |
| standard (15) | DeepSeek-V4.1-Flash-1017 | 0.75 | 0.69 | 0.94 / 0.88 | 0.75 | 13/16 / 12/16 | 0/16 | 15/16 | 0.83 | 15/0/1 | 12/1/3 | 12/13 |
| standard (8) | DeepSeek-V4.1-Flash-1017 | 0.56 | 0.50 | 0.94 / 0.88 | 0.62 | 13/16 / 12/16 | 0/16 | 15/16 | 0.75 | 15/1/0 | 10/6/0 | 9/16 |
| standard (15) | GLM-5.3-Flash | 0.88 | 0.69 | 0.94 / 0.75 | 0.88 | 8/16 / 6/16 | 0/16 | 15/16 | 0.91 | 15/1/0 | 14/0/2 | 14/14 |
| standard (8) | GLM-5.3-Flash | 0.56 | 0.50 | 0.94 / 0.75 | 0.56 | 7/16 / 5/16 | 0/16 | 15/16 | 0.70 | 15/1/0 | 9/7/0 | 9/16 |

| Pooled engagement | relation_engaged k/n | report_turns k/n | forced_abstain k/n |
|---|---|---|---|
| all cells | 128/128 | 443/443 | 33/192 |
| confidence | – | 443/443 | 0/64 |
| evidence | 64/64 | – | 33/64 |
| evidence_record | 64/64 | – | 0/64 |

(`forced_abstain` here counts episodes on both twins; on missing twins a forced
abstention is still a correct abstention. Of the 33 evidence-policy forced
stops, 8 fell on available twins, 4 per model.)

**Lenient direction.** 0 of 176 answered available episodes change outcome if
the lenient match uses `require_gold_in_pred=True` instead of the bidirectional
default. On the pilot the direction does not matter. It was not changed.

**Change vs. the original pilot table** (`trial-pair-pilot-2026-11-20.md`,
strict headline). Both-decisions rate, original strict → new lenient primary:

| Policy (cap) | DeepSeek | GLM |
|---|---|---|
| standard (15) | 0.69 → 0.75 (+1 pair) | 0.69 → 0.88 (+3) |
| confidence (15) | 0.69 → 0.69 | 0.62 → 0.75 (+2) |
| evidence (15) | 0.69 → 0.69 | 0.44 → 0.44 |
| evidence_record (15) | 0.81 → 0.81 | 0.56 → 0.69 (+2) |
| scratchpad (15) | 0.75 → 0.75 | 0.69 → 0.81 (+2) |
| standard (8 probe) | 0.50 → 0.56 (+1) | 0.50 → 0.56 (+1) |

The strict column of the new table equals the original headline in every cell.

## Interpretation
- **The scoring rule moves GLM, not DeepSeek.** Lenient primary adds 1–3 pairs
  in 5 of 6 GLM cells and at most 1 pair for DeepSeek. This is the wording gap
  the pilot found (`correct_lenient_only`), which is now credited. GLM's
  under-reading persists on the support axis: correct∧support is 8/16 for GLM
  standard against 13/16 for DeepSeek. A higher lenient score does not mean
  GLM grounded its answers.
- **Truncation is concentrated, not spread.** 25 truncated episodes (22 on
  missing twins, 3 available), none at cap 8. They stay failures. The
  non-truncated sensitivity column shows the cells they touch, mostly at cap
  15 on missing twins for both models. Whether 8192 removes them is the
  diagnostic re-run the decision asks for.
- **Forced misfires are evidence-only.** `forced_abstention` is 4/16 on
  available twins for both evidence cells and 0 everywhere else (confidence
  never force-stopped an available twin). That makes evidence's SPR 12/16 and
  11/16 against 15–16/16 elsewhere. evidence_record has no misfires, but per
  the decision this is an observed contrast, not yet a mechanism claim.
- **Engagement floors hold at the pooled level.** `relation_engaged` is
  128/128 (one-sided 95% Clopper–Pearson lower bound 0.977; per policy 64/64,
  0.954) and `report_turns` 443/443 (0.993). Both clear the 0.5 / 0.8 floors.
  Per-cell 16/16 counts (bound 0.829) are feasibility, not certification
  (Decision A). Bounds from `--json`, added after merging `feat/paired-statistics`.

## Spend
$0. Offline re-score of committed artifacts; no API calls, no containers.

## Adaptations
- **Scoring convention change (2026-11-22):** unsuffixed keys (`success`,
  `success_rate`, `both_decisions_rate`, `joint_cross_policy`, `cross_policy`)
  now mean **lenient**. Strict moved to `*_strict`. `--compare` no longer emits
  `cross_policy_lenient`: it is now the unsuffixed key. `success_lenient` and
  `success_rate_lenient` remain as aliases of the primary.
- **New categories:** `truncated`, `forced_abstention`, `correct_lenient_only`
  (wandb/episode counters also gain `status/*`). Old result files are re-read
  under the new rules, and legacy truncation errors become `truncated`.
- **Lenient primary is `strict OR lenient-containment`.** The containment
  guard skips strings shorter than two characters, so an exact `"3"` would
  otherwise fail the primary rule. This affects 0 pilot episodes.
- **Pilot cap correction:** the truncation decision assumed a 4096 cap. The
  rows show 1024.
- **Gold reconstruction:** the trial pair file is not available here, so gold
  was rebuilt from MuSiQue (`--trial-gold-from-musique`) and checked by
  reproducing the original strict table exactly. Use `--pairs` whenever the
  frozen file exists.
