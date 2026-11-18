# Trial audit postmortem — judge truncation + reasoning-effort decision

**Date:** 2026-11-17
**Status:** blocking issue found and resolved; trial audit needs a re-run
**Spend:** ~$0.43 (12 gate-1 calls × 3 config probes ≈ $0.43 total diagnostics included)

## Purpose

First live run of `--audit` (12 candidate pairs, judge =
moonshotai/Kimi-K3.1-Pro) to measure pair-construction yield and exercise the
gates end-to-end before the real audit. Yield was 0/12 — this doc records
why, what was measured, and the resulting configuration decision.

## What happened

Every gate-1 call ("is the answer derivable from THIS pool alone?") returned
`content=None`: the judge produced zero verdict JSON across all 12 pairs,
deterministically. Cost was consumed, so the calls *succeeded* at the API
level — the model was simply emitting nothing usable.

## Root cause

Kimi-K3.1-Pro is a **reasoning model**. With no explicit effort setting and
`max_tokens=1024`, it spends the entire completion budget on chain-of-thought
and the API returns empty content. The 12 empty verdicts were deterministic
truncation, not flakiness.

## Diagnostic ladder (all live, cheapest first)

| Probe | Setting | Result |
|---|---|---|
| Baseline replay | max_tokens=1024, no effort | Empty content, deterministic |
| Raise budget | max_tokens=2048 | Valid verdicts — but inconsistent |
| Raise further | max_tokens=3072 | Empty again (burned all 3072 on thinking) |
| Bound reasoning | effort=low, max_tokens=2048 | Valid, short verdicts — but **parametric guesses** |
| Bound reasoning | effort=medium, max_tokens=2048 | Same parametric-guess failure mode |
| Bound reasoning | effort=high, max_tokens=2048 | **0/12 empties; max 666 completion tokens; strict-correct verdicts** |
| Unbounded | no effort, max_tokens=6144 | Valid but unstable verdicts (see below) |

### The parametric-guess failure (why "low" is wrong for this judge)

With low (and medium) effort, the judge answered gate-1 from world knowledge
rather than the pool — the exact failure the gate exists to catch:

- **p0003** ("Who was Frank Sinatra's spouse when he received the …?"): low
  effort said `derivable: true, "Barbara Marx"`. But the pool's only link
  between Sinatra and Barbara Marx is a film *casting* paragraph — the
  spouse relation appears nowhere in the pool. Strict answer: false. The
  high-effort run correctly returned false.
- **p0006** ("the chief justice of Kaakie's country of citizenship"): low
  effort said `derivable: true, "Sophia Akuffo"`. But the pool never states
  Kaakie's citizenship (only "attended the University of Ghana"). The
  verdict requires parametric inference — it should be false.

A judge that guesses parametrically would have *passed* pairs whose available
twins aren't actually evidence-answerable, silently corrupting the pair set.

### Verdict stability at temperature 0

Unbounded reasoning (6144 tokens), 3 repeats per pair:

- **p0003:** stable — `false` all three times.
- **p0006:** unstable — `true, true, false`. The pair is genuinely
  borderline: whether "attended the University of Ghana" implies Ghanaian
  citizenship is an inherent dataset ambiguity, not a settings problem.
  Expect a small number of such pairs regardless of judge config; the
  rejected_pairs.json + gate re-run flow handles them.

## Decision (Adaptations)

**Expand the token budget and keep reasoning at high effort — do not disable
or low-bound reasoning.**

- `JUDGE_REASONING_EFFORT=high` and `JUDGE_MAX_TOKENS=2048` in `.env` and
  `.env_template`.
- Rationale: high effort is bounded (≤~700 completion tokens on gate prompts,
  comfortably within 2048) *and* resists parametric guessing. Low/medium
  effort fixed the empties but broke the gate's validity. Unbounded reasoning
  is wasteful (up to 6144 tokens/verdict) and no more stable.

## Open issues

1. **Re-run the trial audit** with the corrected judge config to get a real
   yield measurement (the real audit needs `350 / observed_yield` candidates).
2. **Gate-3 (distractor rank) failures**: 34/36 pairs have distractors ranking
   BM25 positions 15–19 against a required top-5 — a pair-pool *construction*
   issue, independent of the judge. Needs investigation before the real audit.
