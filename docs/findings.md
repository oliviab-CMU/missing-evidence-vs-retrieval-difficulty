# Findings so far (living digest; last updated 2026-11-24)

This page collects the results to date for the poster (Dec 1/3) and the report
(Dec 4). Every line links to the dated doc that holds the evidence.

**Update this page whenever a new results doc lands.** It summarizes those docs
and never replaces them. If this page and a source doc disagree, the source doc
wins.

**Where we are:**

- Frozen pair set: 350 pairs (100 dev, 250 held-out; 88 hard).
- The trial-pair pilot is done.
- Pre-calibration decisions are accepted and implemented (PRs #12–#15, merged
  2026-11-22).
- **No calibration or held-out results exist yet.**
- Nothing below is an estimate of the research hypothesis.

Caveat levels used below:

- **[screen]**: small diagnostic sample. Use to motivate or for go/no-go checks,
  never as an estimate.
- **[measured]**: full-population count on our artifacts.
- **[projected]**: reasoning or extrapolation.

All pilot docs live in [pilot_results/](pilot_results/).

## 1. Dataset construction (production audit, 2026-11-22)

Source: [production-audit-2026-11-22.md](pilot_results/production-audit-2026-11-22.md)

- **[measured]** **49.0% yield.** 902 of the 1,840 candidates processed passed
  all four gates. 350 were frozen; every one passed all gates with complete
  judge verdicts.
- **[measured]** **Retrieval-hard pairs are hard to construct.**
  - Hard candidates pass the gates at 33% versus 52% for easy ones. The census
    on the trial set found the same skew (27% vs 52%).
  - Filling the 87-pair hard quota needed 1,837 candidates. The 350-pair target
    alone was reached at candidate 729.
  - This is a substantive limitation: the pairs that most test "difficult
    retrieval" are the ones construction can least often validate.
- **[measured]** **Judge truncation selected against hard pairs.**
  - At the 1024-token judge cap, gate 1 truncated 20.3% of hard candidates and
    14.5% of easy ones. Truncation caused 263 of 938 rejections.
  - It only causes false rejections, so the frozen pairs are valid.
  - The hard stratum under-represents pairs that need long judge reasoning.
    **Decision: keep the set and report this as a limitation.**
- **[measured]** **Composition of the frozen set.**
  - Distractors: 89.7% entity-matched, 10.3% external fallback (36 pairs). The
    fallback stratum is too small for a source comparison (E2.2).
  - The distractor is the BM25 top-1 result for the bridge query in 80.6% of
    pairs.
  - All pairs are 2-hop. No question overlaps between dev and held-out.
- **[measured]** Audit judge spend was about $28.
- **[measured, n=30, one author-verified LLM-drafted rater]** **Manual audit
  passes on validity.** Source:
  [manual-audit-2026-11-23.md](pilot_results/manual-audit-2026-11-23.md).
  - 29/30 clean on Q1, Q2 and Q4 (Wilson 0.83–0.99): 8/8 hard, 21/22 easy.
    Q2 (missing evidence really gone) and Q4 (no giveaway) are 30/30.
  - The literal runbook rubric gives 24/30, because Q3 fails on all
    external-fallback replacements and on one homonym. These are
    manipulation-strength limitations, not invalid twins.
  - The gate rule was chosen after seeing the results; disclose this.
- **[measured]** **Construction defects found by whole-set scan.**
  - 2 of 350 pairs are degenerate: the hop-1 answer "ABC" *is* the gold
    answer. They are kept, with a sensitivity analysis excluding them.
  - 6 pairs have gold aliases naming the intermediate entity. Those aliases are
    ignored at scoring via a reviewed annotation file.

## 2. Pipeline and validity lessons (paper method and limitations material)

- **[measured]** **Reasoning judges fail in two ways under token limits.**
  - At 1024 tokens the judge spent the whole budget thinking and returned
    nothing.
  - At low or medium effort it answered from parametric memory instead of the
    passages.
  - Fix: high effort with a larger budget, a strict schema, and an
    evidence-quote validator.
  - Sources: [trial-audit-postmortem](pilot_results/trial-audit-postmortem-2026-11-17.md),
    [judge-hardening](pilot_results/judge-hardening-2026-11-17.md).
  - The production audit did not apply the larger budget; see section 1.
- **[measured]** **Distractor construction needed grounding.**
  - Unresolved `#N` placeholders affected 36/36 bridge queries.
  - Length-based distractor choice made gate 3 almost always fail. After the
    fix, first-choice passes went from 1/36 to 26/36.
  - Source: [gate3-root-cause](pilot_results/gate3-root-cause-2026-11-17.md).
- **[measured, n=36]** **The judge is fit as a validity arbiter.**
  - Gate-1 agreement was 32/36 (89%), with zero observed false accepts. Every
    error found costs yield, not validity.
  - Trial yield went 30.6% → 44.4% after a lenient, quote-gated gate 1.
  - Sources: [judge-validity-census](pilot_results/judge-validity-census-2026-11-19.md),
    [trial-audit-rerun-2026-11-19](pilot_results/trial-audit-rerun-2026-11-19.md).
- **[measured]** **Accounting bugs are easy to make.**
  - The pilot's reported spend ($23.52) summed a running-total column. The true
    cost was **$0.95**, about $0.0025 per episode.
  - Source: [cost-accounting-fix](pilot_results/cost-accounting-fix-2026-11-21.md).

## 3. Agent behavior (screens only, nothing here is a result)

- **[frozen set, 350 pairs, 2026-11-24]** **Memorization is substantial.**
  This supersedes the 30-question screen (17% / 7%, strict).
  - Closed-book lenient: DeepSeek 158/347 (45.5%), GLM 134/328 (40.9%);
    strict 28.5% / 11.6%. Either model: 54.0% of pairs.
  - Hard stratum is less memorized (GLM strict 3.6%).
  - GLM lenient is inflated by verbosity (median 16-word answers vs 3).
  - Source: [controls-findings](pilot_results/controls-findings-2026-11-24.md).
- **[frozen dev, 100 pairs, DeepSeek, 2026-11-24]** **Full-context ceiling is
  high; memorized answers did not override abstention.**
  - Lenient: available 97%, missing abstained 93%, joint 90%, no true leakage.
    The control had been scored strict-only (62% available) until #21.
  - Missing twins abstained on 42/43 pairs DeepSeek knows closed-book.
  - Source: [controls-findings](pilot_results/controls-findings-2026-11-24.md).
- **[screen, 1 pair]** **Before the fixes, policy instructions were partly
  inert.**
  - GLM reported confidence on 0.07 of turns and DeepSeek on 0.63. GLM looped
    on identical queries.
  - After fixes A–E, both reported on 1.00 of turns and noted 2–3 relations.
  - Source: [smoke-test](pilot_results/smoke-test-2026-11-20.md).
- **[screen, 16 trial pairs, 384 episodes]** **Pilot.** Source:
  [trial-pair-pilot](pilot_results/trial-pair-pilot-2026-11-20.md).

  Both-decisions rate (cap 15; a pair counts only if both twins are handled
  correctly):

  | Policy | DeepSeek | GLM |
  |---|---|---|
  | standard | 0.69 | 0.69 |
  | confidence | 0.69 | 0.62 |
  | evidence | 0.69 | 0.44 |
  | evidence_record | 0.81 | 0.56 |
  | scratchpad | 0.75 | 0.69 |
  | standard at cap 8 | 0.50 | 0.50 |

  - **Neither saturated nor at floor**, on the both-decisions rate.
    DeepSeek's *available-twin* rate is 1.00 for confidence,
    evidence_record and scratchpad, so per-condition ceilings are possible.
  - **The turn budget decides outcomes.** At cap 8, 5/16 (DeepSeek) and 7/16
    (GLM) episodes ran out of turns. Cap 15 was frozen.
  - **The evidence policy's forced stop misfires.** It cut off about 4/16
    answerable twins on both models. evidence_record (no forced stop) showed
    none on DeepSeek. The mechanism is not yet attributed.
  - **The models differ in grounding.** Correct answers with a support read:
    GLM 0.31–0.63, DeepSeek 0.75–0.94. GLM often answers from recognition. Its
    strict/lenient gap is about 0.19, against 0.06 or less for DeepSeek.
  - **All 25 error episodes were output truncation**
    (`finish_reason=length`), mostly on GLM's long missing-twin episodes.
- **[projected]** **Power.** The paired CI half-width is about ±7 pp at 250
  held-out pairs and about ±13 pp for the hard stratum. At 16 pairs, power is
  about 0.24, so the pilot cannot rank policies.
  - **Corrected 2026-11-22 (PR #14 erratum).** At 250 held-out pairs, mid-p
    McNemar power is 0.96–0.99 for a 75/25 discordant split but only
    0.57–0.74 for 65/35. A 65/35 effect needs 287 pairs, not the ~100 the
    decision doc stated. The hard stratum (63 pairs) is powered only for
    large effects, so a null result there is not equivalence.
  - Sources: [pilot-readiness-review](pilot_results/pilot-readiness-review-2026-11-19.md),
    [decisions/thresholds-and-statistics](decisions/thresholds-and-statistics.md).

## 4. Decisions in force

| Decision | Status | Source |
|---|---|---|
| Turn cap 15 (8 as a probe only) | Frozen | trial-pair pilot; Nov 18 spec amendment |
| Keep the frozen set despite judge truncation | Accepted 2026-11-22 | [production-audit](pilot_results/production-audit-2026-11-22.md) |
| Agent output cap 8192; truncated episodes stay failures, with a `truncated` column | Accepted; implemented (#15) | [decisions/truncation-handling](decisions/truncation-handling.md) |
| Lenient scoring primary, strict secondary; support (all supporting paragraphs read) as a separate axis | Accepted; implemented (#15) | [decisions/scoring-rule](decisions/scoring-rule.md) |
| Forced abstains count as their own coverage-loss category; keep the evidence contrast | Accepted; implemented (#15); render-controlled re-run not built | [decisions/evidence-policy-forced-abstains](decisions/evidence-policy-forced-abstains.md) |
| 0.5/0.8 engagement floors; Wilson, mid-p McNemar, Newcombe, Holm | Accepted; implemented (#14, #15); Holm family resolved 2026-11-23: two per-model families of 4 | [decisions/thresholds-and-statistics](decisions/thresholds-and-statistics.md) |
| Held-out run design: GLM primary model; core = standard/evidence/evidence_record both models; ablations = confidence + cap 8 on GLM; truncation diagnostic folded into calibration; second rater before report | Accepted 2026-11-23 | [decisions/held-out-run-design](decisions/held-out-run-design-2026-11-23.md) |

## 5. Still missing for the paper (minimal-publishable order)

1. ~~30-pair manual audit~~ (done 2026-11-23: validity 29/30). A blind second
   rater is still recommended.
2. ~~Implement the pending decisions~~ (done 2026-11-22).
3. Full-context control and closed-book probe (`src.eval.closed_book`) on the
   frozen set. Partly done 2026-11-24: closed-book both models, full-context
   DeepSeek. Still open: GLM full-context rerun, closed-book truncation decision.
4. Calibration on 100 dev pairs per model, then freeze the selected values.
5. Held-out matrix: 3 core policies × 2 models; the 2 ablations on the primary
   model. Then error taxonomy and feature–outcome analysis.

## 6. Numbers that are stale elsewhere

- Pilot spend of **$23.52** and "$0.03–0.13 per episode" in early versions of
  the pilot docs are wrong; the correct figure is $0.95.
- The runbook's step 6 cost ($10–20) still holds after the cost fix. The
  held-out matrix is about 4,000 episodes (3 policies × 2 models × 250 pairs ×
  2 twins, plus the 2 ablations on one model). At the measured $0.0025 per
  episode that is about $10 (*projected*; longer held-out episodes could cost
  more).
- `model-fit-review` gives the turn cap as 8. It was superseded by 15.
- The judge configuration "2048 tokens, high effort" in the postmortem (and in
  `.env_template`) was **not** what the production audit used: it ran at 1024
  tokens with effort unset, because the local `.env` lacked those lines.
