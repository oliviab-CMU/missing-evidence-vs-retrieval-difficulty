# Judge validity census — Kimi K3.1-Pro fit as validity arbiter

**Date:** 2026-11-19
**Status:** go for production run (with yield-recovery fixes applied)
**Spend:** $0 — full offline census over `src/data/audit_20261119-184320/` artifacts; no judge or agent API calls

## Method

Independent re-derivation of judge verdicts by reading the pools directly —
a **census of the reject set**, not a sample: every gate-1 verdict on all 36
candidates, all gate-2 leak rejects, all 9 offline `gold_leak` rejects, both
final gate-4 rejects, plus an independent leak scan of all 16 frozen
missing-pools.

## Findings

| Gate / outcome | n | Agreement | Errors |
|---|---|---|---|
| G1 derivable=true (passed) | 24 | 24/24 | 0 false-accepts |
| G1 derivable=false (rejected) | 8 | 8/8 | genuine underivability |
| G1 answer-mismatch (rejected) | 4 | 2/4 | 2 judge-wrong, 2 matcher-wrong |
| G2 leak reject | 3 | 3/3 | all genuine |
| G2 pass | 33 | 33/33 | 16/16 frozen pools independently leak-free |
| G3 offline `gold_leak` | 9 | 5/9 | 4 over-fires (generic/alias golds) |
| G4 final reject | 2 | 2/2 | genuine format mismatch |

**Gate-1 decision agreement: 32/36 (89%). Zero observed false-accepts. Every
observed error is fail-closed** (yield loss, never validity loss). Gold
answers were correct in all 4 mismatch cases — no MuSiQue gold-wrong
instances in this run.

**Corrections to the 11-19 rerun doc's account:**

- The generic-gold over-fires ("Year", "month") came from the **offline
  `gold_leak` scan (gate-3), not gate-2** — the rerun doc mis-attributed
  them.
- Of the "4 genuine answer mismatches," **2 were judge errors** (p0002
  "Spain", p0035 "Constantí" — judge stopped at hop 1) and **2 were matcher
  errors** (p0013 "99 percent" vs gold "Approximately 99 percent"; p0019 "Qu
  Neng" vs gold "Ming general Qu Neng" — substantively correct, rejected on
  qualifier prefixes).

Known failure modes, measured: gate-2 generic-gold over-fire did **not**
fire at the judge level (all 8 `judge_answer_leak` events were specific
proper nouns). Truncation confirmed as the cause of the one parse failure
(p0023: `completion_tokens == max_tokens`, output cut mid-JSON). `gold_leak`
was the largest offline rejector: 9 pairs, 5 genuine, 4 over-fires ≈
~8 pp of yield lost. Judge instability: one true/true/false flip on p0003
across a 3-repeat stability check — manifests as yield jitter, not validity
corruption (all gates fail-closed).

## Verdict

**The judge is fit as an arbiter of validity.** All observed error is
fail-closed; the frozen set is conservative and trustworthy; the 44.4% yield
is a lower bound. Weakness is yield, not correctness — ~20% of candidates
lost to matcher/scan over-firing.

## Fixes applied in response (commit `4287248`, merged)

1. Gate-1 accepts substantively-correct short answers when the validated
   in-pool quote contains gold verbatim (answer⊆gold AND quote⊇gold).
2. `gold_leak`: curated stoplist for generic single-word golds; alias-only
   hits non-fatal when the alias reveals nothing (hop-1's own entity).
3. Truncation (`finish_reason=length`) retried once; double truncation
   fails as `llm_truncated`, distinguishable from genuine false verdicts.

Offline replay against the 184320 log: recovers p0013, p0019 (gate-1) and
p0020, p0022, p0026, p0034 (gold_leak); zero genuine leaks or mismatches
lost. Projected post-fix yield **~55–58% (estimate from n=36)**.

## Remaining recommendations (not yet run)

- **Second-judge cross-check:** re-judge the 16 frozen + 20 rejected pairs
  with GLM-5.3 (documented fallback, different model family; the codebase
  already forbids judge/agent sharing a model). Est. ~$0.40–0.50 (~108
  calls).
- **Production spot-check:** a stratified manual census of ~40–60 production
  verdicts (rule of three: confirms ≤5% false-accept at 95% confidence if
  zero found). No API cost.

## Supply-side skew diagnosis (same date)

Separate funnel analysis of the frozen-set composition concerns:

- **entity_matched 3/16 skew is upstream supply, not gates** — entity-matched
  candidates freeze at 75% vs external 37.5%, but `EntityIndex` is built
  over only the sampled n (4/36 primaries existed at n=36; ~86% coverage
  projected at n=400 with a full-corpus index, estimate).
- **Hard-retrieval thinness (3/16, any support rank ≥5) is both availability
  (~22–31% of data) and selection** — hard pairs freeze at 27% vs 52% easy,
  concentrated at gate-2 with *genuine* rejections; addressed by stratified
  oversampling, not gate relaxation.

Fixes for both are on branch `fix/candidate-supply-skews` (see git log).
