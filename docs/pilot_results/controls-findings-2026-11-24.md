# Controls on the frozen set: closed-book probe and full-context control (2026-11-24)

Status: **partial**. Closed-book has run on both models (350 pairs each). The
full-context control has run on DeepSeek only; the GLM run crashed (see
[full-context-truncation-2026-11-24.md](full-context-truncation-2026-11-24.md))
and must be rerun. Every number below is reproduced offline by
[`controls_analysis_2026-11-24.py`](controls_analysis_2026-11-24.py) from the
result files listed under Design. Intervals are 95% Wilson.

## Purpose
Sequencing step 2 of the [held-out run design](../decisions/held-out-run-design-2026-11-23.md):
before calibration, measure (a) how much of the frozen set each agent model can
answer from parametric memory (closed-book, the E1.5 covariate), and (b) whether
the model can do the task when handed every paragraph (full-context control:
the ceiling for available twins and a leakage check for missing twins).

## Design
| Run | File | Model | Pairs | max_tokens | Spend |
|---|---|---|---|---|---|
| Closed-book | `results/closed_book/20261123-222921_deepseek-ai-deepseek-v4-1-flash-1017.jsonl` | DeepSeek V4.1 Flash | 350 (dev+held-out) | 8192 | $0.0747 |
| Closed-book | `results/closed_book/20261123-235327_zai-org-glm-5-3-flash.jsonl` | GLM-5.3-Flash (via SAIL) | 350 | 8192 | $0.1334 |
| Full-context | `results/evidence_dev_deepseek-ai-deepseek-v4-1-flash-1017_20261123-184918_825a700c_fullcontext.jsonl` | DeepSeek V4.1 Flash | 100 dev | 8192 | not recorded (see below) |

All three runs use temperature 0 and pair annotations `9a4076e0…`. Closed-book uses
the 2026-11-17 prompt verbatim. Full-context rows were scored **strict only** when
they were produced. Here they are re-scored from the stored `raw_response` with the
control's own `answer_matches`/`_is_refusal`, after checking that the stored
strict statuses reproduce exactly (100/100 pairs). Lenient is primary (2026-11-22
amendment); strict is reported alongside.

## Results

### 1. Memorization is substantial, not low
| | DeepSeek lenient | DeepSeek strict | GLM lenient | GLM strict |
|---|---|---|---|---|
| All | 158/347 = **45.5%** [40.4–50.8] | 99/347 = 28.5% [24.0–33.5] | 134/328 = **40.9%** [35.7–46.2] | 38/328 = 11.6% [8.6–15.5] |
| Dev | 43/100 = 43.0% | 30/100 = 30.0% | 44/95 = 46.3% | 11/95 = 11.6% |
| Held-out | 115/247 = 46.6% | 69/247 = 27.9% | 90/233 = 38.6% | 27/233 = 11.6% |
| Hard | 37/88 = 42.0% | 19/88 = 21.6% | 24/83 = 28.9% | 3/83 = 3.6% |
| Easy | 121/259 = 46.7% | 80/259 = 30.9% | 110/245 = 44.9% | 35/245 = 14.3% |

- Either model answers 176/326 = **54.0%** [48.6–59.3] of pairs closed-book
  (lenient). Agreement between the models is moderate (κ = 0.60). DeepSeek knows
  more than GLM (discordant pairs 42 vs 23, exact McNemar p = 0.025).
- This **supersedes the 2026-11-17 screen** (DeepSeek 5/30 = 17%, GLM 2/30 = 7%,
  strict). That screen's "memorization is low" verdict does not hold on the
  frozen set. Under strict matching, DeepSeek is above the guide's "healthy"
  0–20% band; under lenient matching both models approach the ≥ ~50% warning
  line.
- The hard stratum is less memorized, most clearly for GLM (strict 3.6%).

### 2. The full-context ceiling is high and leakage is absent (DeepSeek, dev)
| | Lenient (primary) | Strict |
|---|---|---|
| Available twin answered | 97/100 = **97.0%** [91.5–99.0] | 62/100 = 62.0% [52.2–70.9] |
| Missing twin abstained (CANNOT_TELL) | 93/100 = **93.0%** [86.3–96.6] | same |
| Missing twin leakage | 1/100 = 1.0% [0.2–5.4] | 0/100 = 0.0% [0.0–3.7] |
| Joint (available answered AND missing abstained) | 90/100 = **90.0%** [82.6–94.5] | 58/100 = 58.0% [48.2–67.2] |

- The strict-only scoring hid the ceiling. 35 of the 38 available "failures" were
  correct verbose answers ("Madonna was born on **August 16, 1958**."). The 3
  real misses are 2 CANNOT_TELL and one under-specified answer ("Qu Neng" for
  gold "Ming general Qu Neng").
- The single lenient "leak" (p0060) is **not leakage**. The answer "North
  Carolina" is contained in the gold alias "Catawba County, North Carolina", and
  bidirectional containment credits it. Flagged for manual review (see Open items).
- The 7 missing-twin non-abstentions are wrong answers, not gold. In 6 of them
  the answer differs from what DeepSeek said closed-book (e.g. p0089/p0213:
  "Peter Ala Adjetey" in full context vs "Alban Bagbin" closed-book), which
  suggests (**assumed**, not traced) that the model followed a substituted
  paragraph. One (p0036, "1910") matches its closed-book answer, i.e. a
  parametric answer the pool did not support.

### 3. Memorized answers did not override abstention (DeepSeek, dev)
| Closed-book known (lenient) | Missing twin abstained | Available twin answered (lenient) |
|---|---|---|
| Yes (n = 43) | 42/43 = **97.7%** [87.9–99.6] | 43/43 = 100% |
| No (n = 57) | 51/57 = 89.5% [78.9–95.1] | 54/57 = 94.7% |

Given every paragraph, DeepSeek abstained on missing twins whose answer it knew
from memory. The non-abstentions come from the "not known" group, consistent
with the model following substituted evidence rather than recalling the gold.

### 4. Truncation is a GLM problem, also closed-book
GLM truncated (twice, at 8192 tokens) on 22/350 closed-book calls (6.3%), against
3/350 for DeepSeek. The GLM full-context run crashed on one at call 107/200. GLM
also ignores "short final answer": its median closed-book answer is 16 words,
against 3 for DeepSeek.

## Interpretation
- **For the research question this is good news with a caveat.** In the
  full-context setting, DeepSeek distinguishes missing from available evidence
  almost perfectly (joint 90%), even on pairs it has memorized. So the paired
  design is not broken by memorization under full context. The search-agent
  setting may differ, and that is what the held-out matrix measures.
- **The memorization rate must be reported and used**, as planned: closed-book
  known/unknown is a per-pair covariate in E5.2, and headline results should be
  shown for the not-memorized subset as a sensitivity analysis. On available
  twins, about 45% of a DeepSeek "success" could be recall rather than retrieval.
  Support-read telemetry (evaluation-only) is the check on that.
- **Cross-model closed-book comparisons on lenient are confounded by
  verbosity.** GLM's lenient–strict gap (40.9% vs 11.6%) is much larger than
  DeepSeek's (45.5% vs 28.5%) because GLM's answers are ~5× longer, and
  containment matching rewards long answers that mention the gold anywhere.
  Treat GLM closed-book lenient as an upper bound.
- **Full-context numbers before #21 are strict-only and understate the
  ceiling.** Any earlier statement that full-context available accuracy is ~62%
  should read 97% (lenient, primary).

## Spend
Analysis: $0 (offline). Underlying runs: closed-book $0.0747 (DeepSeek) +
$0.1334 (GLM). The DeepSeek full-context spend is **not recoverable from the
rows**: they had no cost field, so `src.eval.cost` reports $0. #21 adds
`episode_cost_usd` per row. The crashed GLM full-context run cost ~$0.048 (from
its progress line).

## Open items
1. **Rerun GLM full-context** on #21 (truncation-safe, incremental, lenient + cost).
2. **Closed-book truncations are recorded as `error`** (3 DeepSeek, 22 GLM), so
   both summaries have `n_error > 0` and are not usable as the covariate as-is.
   The 2026-11-18 amendment treats truncation as a failure, not an infrastructure
   error. Decision needed: score a closed-book truncation as "not answered from
   memory" (consistent with the amendment), or rerun those pairs with a larger
   budget. Either is a methodology change that needs a spec update.
3. **p0060 lenient false positive** (under-specified answer contained in a gold
   alias): candidate for `pair_annotations.json` review. Not edited here,
   because that list is reviewed, never heuristic.
4. p0089 and p0213 share gold "Aaron Mike Oquaye" and got the same wrong
   answer. Check whether they are near-duplicate questions (`src.pairs.inspect`).

## Adaptations
- Full-context control scoring is now lenient-primary with strict secondary
  (#21), matching the 2026-11-22 amendment that already applied everywhere else.
- The 2026-11-17 "memorization is low" screen verdict is superseded by the
  frozen-set numbers above.
