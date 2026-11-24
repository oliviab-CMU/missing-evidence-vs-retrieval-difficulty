# Controls on the frozen set: closed-book probe and full-context control (2026-11-24)

Status: **complete**. Both controls have run on both agent models:
- the closed-book probe on all 350 pairs, run twice per model;
- the full-context control on the 100 dev pairs.

Every number below is reproduced offline by
[`controls_analysis_2026-11-24.py`](controls_analysis_2026-11-24.py) from the
six result files listed under Design (the command is in the script's
docstring). Intervals are 95% Wilson. Lenient matching is primary and strict is
secondary (2026-11-22 amendment).

## Purpose
This is sequencing step 2 of the [held-out run design](../decisions/held-out-run-design-2026-11-23.md).
Before calibration, it measures two things:
- **Memorization.** How much of the frozen set each agent model can answer from
  parametric memory alone (closed-book; this is the E1.5 covariate).
- **Task ceiling and leakage.** Whether the model can do the task when handed
  every paragraph. For available twins this is the ceiling; for missing twins
  it is a leakage check.

## Design
| Run | File (`results/...`) | Model | Pairs | max_tokens | reasoning_effort | Spend |
|---|---|---|---|---|---|---|
| Closed-book, **covariate** | `closed_book/20261124-163350_deepseek-…-1017.jsonl` | DeepSeek V4.1 Flash | 350 | **32768** | not recorded | $0.0774 |
| Closed-book, **covariate** | `closed_book/20261124-191819_zai-org-glm-5-3-flash.jsonl` | GLM-5.3-Flash | 350 | 8192 | **medium** | $0.0230 |
| Closed-book, first run (superseded) | `closed_book/20261123-222921_deepseek-…-1017.jsonl` | DeepSeek | 350 | 8192 | not recorded | $0.0747 |
| Closed-book, first run (superseded) | `closed_book/20261123-235327_zai-org-glm-5-3-flash.jsonl` | GLM | 350 | 8192 | not recorded | $0.1334 |
| Full-context | `evidence_dev_deepseek-…-1017_20261123-184918_825a700c_fullcontext.jsonl` | DeepSeek | 100 dev | 8192 | not recorded | not recorded |
| Full-context | `evidence_dev_zai-org-glm-5-3-flash_20261124-112518_ffd5d891_fullcontext.jsonl` | GLM | 100 dev | 8192 | not recorded | $0.0678 |

- **Common settings.** Temperature 0, pair annotations `9a4076e0…`, pairs
  digest `6380280b…` (the frozen set). Closed-book uses the 2026-11-17 prompt
  verbatim.
- **Why the closed-book probe ran twice.** The first runs recorded truncations
  as `error` (3 DeepSeek, 22 GLM), so neither covariate was usable. The reruns
  change one setting each:
  - DeepSeek at a 32768-token budget: 0 errors.
  - GLM with `reasoning_effort=medium` on #23's code (no re-ask at temperature
    0, 8 workers): 2 errors, p0145 and p0550.
- **The reruns are not identical in configuration to the agent runs.**
  - Agents use the default 8192 cap and, for GLM, effort unset as in the
    pilot. Two values here are *assumed* from the defaults: the full-context
    rows and both first runs predate #23 and do not record effort.
  - The GLM rerun's effort changes its behavior (section 4).
- **Re-scoring.** Every full-context row is re-scored from its stored
  `raw_response` with the control's own `answer_matches`/`_is_refusal`.
  - The stored statuses reproduce exactly: 100/100 strict for DeepSeek, and
    100/100 lenient and strict for GLM.
  - Truncated rows count as neither answered nor abstained.

## Results

### 1. Memorization is substantial (covariate runs)
| | DeepSeek lenient | DeepSeek strict | GLM lenient | GLM strict |
|---|---|---|---|---|
| All | 149/350 = **42.6%** [37.5–47.8] | 93/350 = 26.6% [22.2–31.4] | 124/348 = **35.6%** [30.8–40.8] | 53/348 = 15.2% [11.8–19.4] |
| Dev | 43/100 = 43.0% | 29/100 = 29.0% | 38/99 = 38.4% | 17/99 = 17.2% |
| Held-out | 106/250 = 42.4% | 64/250 = 25.6% | 86/249 = 34.5% | 36/249 = 14.5% |
| Hard | 37/88 = 42.0% | 17/88 = 19.3% | 26/87 = 29.9% | 3/87 = 3.4% |
| Easy | 112/262 = 42.7% | 76/262 = 29.0% | 98/261 = 37.5% | 50/261 = 19.2% |
| Replies UNKNOWN | 10/350 = 2.9% | | 74/348 = 21.3% | |

- **Coverage across models.** At least one model answers 165/348 = **47.4%**
  [42.2–52.7] of pairs closed-book (lenient).
  - The models agree moderately (κ = 0.65).
  - DeepSeek knows more than GLM: 41 vs 18 discordant pairs, exact McNemar
    p = 0.004.
- **The 2026-11-17 screen is superseded.** That screen found DeepSeek 5/30 =
  17% and GLM 2/30 = 7% (strict), and concluded memorization was low. That
  does not hold on the frozen set.
- **The hard stratum is less memorized**, most clearly under strict matching
  (GLM 3.4%).

### 2. The full-context ceiling is high on both models
| | DeepSeek lenient | DeepSeek strict | GLM lenient | GLM strict |
|---|---|---|---|---|
| Available twin answered | 97/100 = **97.0%** [91.5–99.0] | 62/100 = 62.0% | 99/100 = **99.0%** [94.6–99.8] | 0/100 = 0.0% |
| Missing twin abstained (CANNOT_TELL) | 93/100 = **93.0%** [86.3–96.6] | same | 86/100 = **86.0%** [77.9–91.5] | same |
| Missing twin truncated | 0/100 | | 3/100 = 3.0% | |
| Missing twin matched gold | 1/100 (p0060) | 0/100 | 1/100 (p0158) | 0/100 |
| **Joint** (available answered AND missing abstained) | 90/100 = **90.0%** [82.6–94.5] | 58/100 | 85/100 = **85.0%** [76.7–90.7] | 0/100 |

Paired by pair, the two models' joint outcomes do not differ significantly:
84 pairs succeed on both, 6 on DeepSeek only, 1 on GLM only, 9 on neither
(exact McNemar p = 0.125).

**Strict matching is uninformative for GLM in this control.** GLM wraps every
answer in markdown and an explanation; the median available answer is 44
words. Under strict matching, all 100 correct answers fail ("**Covington,
Georgia**\n\nRobert Johnson Henderson was born in…"). This applies to the
control's free-text reply only. Agent episodes answer through a tool argument.

**No real leakage on either model.** Each model's single lenient missing-twin
"match" is a known artefact:
- **GLM p0158** is the degenerate ABC pair from the manual audit. Its hop-1
  answer "ABC" is the gold. This is the defect that
  `pair_annotations.json` already flags for sensitivity.
- **DeepSeek p0060** answers "North Carolina", which is contained in the gold
  alias "Catawba County, North Carolina".

**The missing-twin non-abstentions are mostly wrong answers that come from the
substituted evidence.**
- **The same wrong answer from both models.** p0089 and p0213 (Peter Ala
  Adjetey) and p0036 (1910). In p0089/p0213 that answer differs from what
  either model says closed-book (Bagbin), so the substituted paragraph, not
  memory, is the likely source (**assumed**, not traced).
- **GLM-only non-abstentions:** 10 wrong, 3 truncated (p0142, p0145, p0099)
  and the degenerate p0158. On 3 of the wrong ones (p0019, p0096, p0106),
  GLM's closed-book answer is UNKNOWN, which again points to the context
  rather than memory.

### 3. Memorized answers did not override abstention
Missing-twin abstention in full context, split by the same model's closed-book
knowledge (lenient):

| | Known closed-book | Not known |
|---|---|---|
| DeepSeek, missing abstained | 41/43 = **95.3%** [84.5–98.7] | 52/57 = 91.2% [81.1–96.2] |
| DeepSeek, available answered | 43/43 = 100% | 54/57 = 94.7% |
| GLM, missing abstained | 34/38 = **89.5%** [75.9–95.8] | 52/61 = 85.2% [74.3–92.0] |
| GLM, available answered | 38/38 = 100% | 60/61 = 98.4% |

Given every paragraph, both models abstain on missing twins whose answer they
know from memory at least as often as on twins they do not know. If memory
leaked into answers, the "known" column would be lower.

### 4. Closed-book reliability: run-to-run agreement and the effect of configuration
| Run-to-run (pairs ok in both) | Both | First only | Rerun only | Neither | κ | Exact McNemar p |
|---|---|---|---|---|---|---|
| DeepSeek lenient (n = 347) | 140 | 18 | 9 | 180 | 0.84 | 0.12 |
| GLM lenient (n = 326) | 110 | 22 | 13 | 181 | 0.78 | 0.18 |
| GLM strict | 32 | 6 | 21 | 267 | 0.66 | 0.006 |
| GLM UNKNOWN | 27 | 10 | 32 | 257 | 0.49 | 0.0009 |

- **The lenient flag is stable on both models.** Disagreements are symmetric
  (p ≥ 0.12), with κ ≥ 0.78. DeepSeek's change (45.5% → 42.6%) is within run
  noise.
- **`reasoning_effort=medium` changes GLM's answer style, not its knowledge.**
  - Median answer length fell from 16 words to 3.
  - Strict matches rose (11.6% → 15.2%).
  - UNKNOWN replies nearly doubled (11.3% → 21.3%).
  - Truncations fell from 22 to 2, and cost fell from $0.133 to $0.023.
  - The lenient rate did not change significantly (40.9% → 35.6%).
- **Truncation was a GLM problem, also closed-book.** In the first runs GLM
  truncated on 22/350 calls (6.3%), against 3/350 for DeepSeek.

## Interpretation
- **The paired design survives memorization under full context.**
  - Both models separate missing from available evidence when handed every
    paragraph: joint 90% (DeepSeek), 85% (GLM).
  - They do so even on pairs they have memorized.
  - The search-agent setting may differ, and that is what the held-out matrix
    measures.
  - The full-context joint rate is also a practical ceiling for agents: about
    10–15 pairs per 100 fail even with perfect retrieval.
- **Memorization must be reported and used as planned.**
  - Closed-book known/unknown is a per-pair covariate in E5.2.
  - Headline results should also be shown for the not-memorized subset, as a
    sensitivity analysis.
  - Roughly 40% of available-twin "successes" could be recall rather than
    retrieval. Support-read telemetry, which is evaluation-only, is the check
    on that.
- **Compare closed-book rates across models on the covariate runs, and treat
  the GLM number with care.** The GLM rerun used a different reasoning effort
  from the one GLM agents will use (unset, as in the pilot, *assumed*). Its
  lenient flag agrees with the effort-unset run (κ 0.78, no significant shift),
  so it is usable as a covariate. Its UNKNOWN and strict rates are not
  comparable to effort-unset runs.
- **GLM's full-context gap to DeepSeek comes from the missing twins.**
  - Available: 99% vs 97%.
  - Missing abstained: 86% vs 93%.
  - The extra GLM failures are confident wrong answers and truncations.
  - This matches the pilot, where GLM was weaker on evidence-based abstention.

## Spend
| Item | Spend |
|---|---|
| Analysis | $0 (offline) |
| Closed-book, covariate runs | $0.0774 (DeepSeek) + $0.0230 (GLM) |
| Closed-book, first runs | $0.0747 + $0.1334 |
| GLM full-context | $0.0678 |
| Crashed GLM full-context attempt | ~$0.048, from its progress line |
| DeepSeek full-context | not recoverable: its rows have no cost field (pre-#21) |
| **Recorded total** | **≈ $0.42** |

## Open items
1. **Covariate choice (team).** Recommended:
   - **DeepSeek:** the 32768-token rerun (0 errors).
   - **GLM:** the medium-effort rerun, with the first run as a sensitivity
     check.
   - **The 2 remaining GLM truncations (p0145, p0550):** exclude them from
     covariate analyses (n = 348), or score them "not answered from memory"
     under the 2026-11-22 truncation rule.

   Either way, record the choice in the spec before `src.eval.analysis` uses
   the covariate.
2. **p0060** (lenient false positive, an under-specified answer contained in a
   gold alias) is a candidate for `pair_annotations.json` review. It is not
   edited here, because that list is reviewed, never heuristic.
3. **p0089 and p0213** share the gold "Aaron Mike Oquaye" and get the same
   wrong answer on both models. Check whether they are near-duplicate questions
   (`src.pairs.inspect`).
4. **GLM reasoning effort for agent runs** must be fixed before calibration and
   stay the same through held-out. `--compare` refuses runs that differ in
   `reasoning_effort`. The pilot ran with it unset.

## Adaptations
- Full-context control scoring is now lenient-primary with strict secondary
  (#21), matching the 2026-11-22 amendment that already applied everywhere
  else.
- The 2026-11-17 "memorization is low" screen verdict is superseded by the
  frozen-set numbers above.
- **2026-11-24 (update).** The closed-book probe was rerun on both models to
  clear the truncation errors.
  - DeepSeek used a 32768-token budget; GLM used `reasoning_effort=medium`.
  - These reruns are now the reported covariate. The first runs are kept as
    superseded artifacts and as the run-to-run reliability check.
  - The earlier figures (45.5% / 40.9% lenient, "either model 54.0%", 42/43)
    are replaced by 42.6% / 35.6%, 47.4% and 41/43.
- **2026-11-24 (update).** The GLM full-context control has run (#21 code,
  0 errors), so this doc is complete.
