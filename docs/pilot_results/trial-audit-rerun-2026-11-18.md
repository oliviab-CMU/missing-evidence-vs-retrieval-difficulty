# Trial audit re-run — pipeline healthy, 11/36 frozen (30.6% yield)

**Date:** 2026-11-18
**Status:** success — end-to-end yield measured; one decision pending (gate-1 match strictness)
**Spend:** $1.28 (first attempt, broken gate-4) + $0.85 (fixed rerun) + $0.01 (tone-schema sanity check) ≈ **$2.14**

## What ran

`python -m src.run_experiment --audit --n 36` with all fixes in place
(grounded `#N` bridge queries, retrievability-ranked distractors, high-effort
Kimi judge, strict json_schema per gate, evidence-quote validator, temperature
omitted, `max_completion_tokens`). Judge calls: 88 attempts across the rerun.

## First attempt (audit_20261118-033128): 0/36 — gate-4 schema bug

The strict `GATE_SCHEMA` I added earlier forced `{derivable, answer,
evidence_quote}` on *every* judge call, but gate-4 checks `tone_match` — the
model could not emit the required field and gate-4 failed **108/108 attempts**,
burning every pair's distractor retries. Underlying pipeline health was
visible in the log: 17/36 passed gate-1, 14 of those passed gates 2–3.

**Fix (commit d58c9e6):** per-gate schemas — `TONE_SCHEMA`
(`tone_match`/`reason`) for GATE_4, `GATE_SCHEMA` for gates 1–2. Live-verified
before the rerun.

## Fixed rerun (audit_20261118-040003): 11/36 frozen, rate 0.306

| Gate | Unique failures /36 | Breakdown |
|---|---|---|
| gate-1 (available answerable) | 19 | 9 answer-mismatch-strict, 9 judge-says-underivable, 1 quote-lacks-answer |
| gate-2 (missing unanswerable) | 3 final | judge derived answers with valid in-pool quotes (legit rejects) |
| gate-3 (distractor retrievable) | 1 final | borderline BM25 rank |
| gate-4 (tone match) | 2 final | judge found genuine tone/style mismatches |

Judge spend $0.85 for 88 attempts (~$0.010/attempt). Verdicts stable across
retries; no empty outputs; every `derivable=true` carried a validator-passing
in-pool quote.

## The pending decision: gate-1 answer-match strictness

7 of the 9 gate-1 "mismatch" rejections are **verbosity, not wrong answers** —
the judge's cited evidence supports its answer, but strict matching rejects
paraphrase ("Covington, Georgia" vs gold "Covington"; "About 30,000 troops" vs
"30000"; "Approximately 99%" vs "Approximately 99 percent").

Offline projection (free — gates 2–4 verdicts for those pairs already exist in
the audit log):

| gate-1 matching | Yield | Candidates for 350 pairs | Est. judge cost |
|---|---|---|---|
| strict (current) | 30.6% (11/36) | ~1,150 | ~$27 |
| lenient (containment) | 44.4% (16/36) | ~790 | ~$19 |

The project's documented convention is "strict matching is primary; lenient is
descriptive" — but that convention governs **scoring the agent**, whereas
gate-1 validates **pool answerability**. A lenient gate-1 would still be
evidence-gated: the judge must cite a verbatim in-pool quote containing its
answer (the anti-parametric validator runs either way), and the frozen pairs'
gold answers are unchanged — agent scoring at experiment time remains strict.

## Adaptations

- **2026-11-18:** gate-4's response schema split from gates 1–2 (tone_match
  vs derivable). Reason: single-schema forcing made tone verdicts
  unemittable, 108/108 gate-4 failures.

## Artifacts

- `src/data/audit_20261118-040003/` — active version (11 dev pairs frozen,
  verdict log, rejected pairs, fingerprint)
- `src/data/audit_20261118-033128/` — kept for provenance (gate-4 bug run);
  `CURRENT_AUDIT` points at 040003
