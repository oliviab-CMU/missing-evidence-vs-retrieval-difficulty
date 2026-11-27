# Analysis summary (E5.1 error taxonomy, E5.2 feature-outcome)

Primary metric: **lenient** (strict beside it). Pair annotation file sha256 `9a4076e03341b8f6873dce6e9ab12fcc60174925cbc42600a2f1fd810944fcb8`. All episodes re-scored with `metrics.classify_episode`. Truncated episodes are failures (a category), not errors.

E5.2 is **DESCRIPTIVE, not confirmatory; no multiplicity correction**. Strata with n < 10 pairs are flagged "too small".

- SENSITIVITY ANALYSIS ONLY: excluding_degenerate drops pairs reviewed as degenerate (src/eval/pair_annotations.json); every other stratum keeps them.
- HEURISTIC: question_mentions_current is a regex on the question text (current/currently/present/now), a rough flag for time-sensitive gold, not a review.

## Provenance

| file | run_id | model | policy | split | max_turns | code_sha256 | pairs_sha256 | pair_annotations_sha256 |
|---|---|---|---|---|---|---|---|---|
| `results\confidence_heldout_google-gemma-4-31b-it_thresh0.5_20261126-212256_d81dd642.jsonl` | confidence_heldout_google-gemma-4-31b-it_thresh0.5_20261126-212256_d81dd642 | google/gemma-4-31B-it | confidence | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results\evidence_heldout_google-gemma-4-31b-it_evpatience6_20261126-211411_b6e6057f.jsonl` | evidence_heldout_google-gemma-4-31b-it_evpatience6_20261126-211411_b6e6057f | google/gemma-4-31B-it | evidence | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results\standard_heldout_google-gemma-4-31b-it_20261126-210743_06ec9ddc.jsonl` | standard_heldout_google-gemma-4-31b-it_20261126-210743_06ec9ddc | google/gemma-4-31B-it | standard | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |

Distinct code_sha256: `5e4d4255bc31`

- closed-book `results\closed_book\20261127-030953_google-gemma-4-31b-it.jsonl`: model google/gemma-4-31B-it, 350 rows

## E5.1 Error taxonomy (all pairs)

| model | policy | split | condition | failure mode | k/n | rate | Wilson 95% |
|---|---|---|---|---|---|---|---|
| google/gemma-4-31B-it | confidence | heldout | available | correct answer (strict match) | 154/250 | 61.6% | [55.4, 67.4] |
| google/gemma-4-31B-it | confidence | heldout | available | correct answer (lenient match only) | 38/250 | 15.2% | [11.3, 20.2] |
| google/gemma-4-31B-it | confidence | heldout | available | FAILURE: incorrect answer on available | 2/250 | 0.8% | [0.2, 2.9] |
| google/gemma-4-31B-it | confidence | heldout | available | FAILURE: premature (voluntary) abstention on available | 56/250 | 22.4% | [17.7, 28.0] |
| google/gemma-4-31B-it | confidence | heldout | available | FAILURE: forced abstention on available (coverage loss) | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | confidence | heldout | available | FAILURE: exhausted the turn cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | confidence | heldout | available | FAILURE: truncated at the output cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | confidence | heldout | missing | correct abstention | 244/250 | 97.6% | [94.9, 98.9] |
| google/gemma-4-31B-it | confidence | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 4/250 | 1.6% | [0.6, 4.0] |
| google/gemma-4-31B-it | confidence | heldout | missing | FAILURE: exhausted the turn cap on missing | 2/250 | 0.8% | [0.2, 2.9] |
| google/gemma-4-31B-it | confidence | heldout | missing | FAILURE: truncated at the output cap on missing | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | evidence | heldout | available | correct answer (strict match) | 151/250 | 60.4% | [54.2, 66.3] |
| google/gemma-4-31B-it | evidence | heldout | available | correct answer (lenient match only) | 33/250 | 13.2% | [9.6, 18.0] |
| google/gemma-4-31B-it | evidence | heldout | available | FAILURE: incorrect answer on available | 4/250 | 1.6% | [0.6, 4.0] |
| google/gemma-4-31B-it | evidence | heldout | available | FAILURE: premature (voluntary) abstention on available | 50/250 | 20.0% | [15.5, 25.4] |
| google/gemma-4-31B-it | evidence | heldout | available | FAILURE: forced abstention on available (coverage loss) | 12/250 | 4.8% | [2.8, 8.2] |
| google/gemma-4-31B-it | evidence | heldout | available | FAILURE: exhausted the turn cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | evidence | heldout | available | FAILURE: truncated at the output cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | evidence | heldout | missing | correct abstention | 248/250 | 99.2% | [97.1, 99.8] |
| google/gemma-4-31B-it | evidence | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 2/250 | 0.8% | [0.2, 2.9] |
| google/gemma-4-31B-it | evidence | heldout | missing | FAILURE: exhausted the turn cap on missing | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | evidence | heldout | missing | FAILURE: truncated at the output cap on missing | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | standard | heldout | available | correct answer (strict match) | 146/250 | 58.4% | [52.2, 64.3] |
| google/gemma-4-31B-it | standard | heldout | available | correct answer (lenient match only) | 38/250 | 15.2% | [11.3, 20.2] |
| google/gemma-4-31B-it | standard | heldout | available | FAILURE: incorrect answer on available | 3/250 | 1.2% | [0.4, 3.5] |
| google/gemma-4-31B-it | standard | heldout | available | FAILURE: premature (voluntary) abstention on available | 63/250 | 25.2% | [20.2, 30.9] |
| google/gemma-4-31B-it | standard | heldout | available | FAILURE: forced abstention on available (coverage loss) | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | standard | heldout | available | FAILURE: exhausted the turn cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | standard | heldout | available | FAILURE: truncated at the output cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | standard | heldout | missing | correct abstention | 248/250 | 99.2% | [97.1, 99.8] |
| google/gemma-4-31B-it | standard | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 2/250 | 0.8% | [0.2, 2.9] |
| google/gemma-4-31B-it | standard | heldout | missing | FAILURE: exhausted the turn cap on missing | 0/250 | 0.0% | [0.0, 1.5] |
| google/gemma-4-31B-it | standard | heldout | missing | FAILURE: truncated at the output cap on missing | 0/250 | 0.0% | [0.0, 1.5] |

Splits by difficulty and distractor source: `error_taxonomy.csv`.

## E5.2 Both-decisions rate by stratum

**DESCRIPTIVE, not confirmatory; no multiplicity correction.**

| model | policy | split | family | stratum | n | lenient k (rate, Wilson 95%) | strict k (rate, Wilson 95%) | flag |
|---|---|---|---|---|---|---|---|---|
| google/gemma-4-31B-it | confidence | heldout | all | all | 250 | 187 (74.8%, [69.1, 79.8]) | 151 (60.4%, [54.2, 66.3]) |  |
| google/gemma-4-31B-it | confidence | heldout | difficulty | hard | 63 | 47 (74.6%, [62.7, 83.7]) | 31 (49.2%, [37.3, 61.2]) |  |
| google/gemma-4-31B-it | confidence | heldout | difficulty | easy | 187 | 140 (74.9%, [68.2, 80.5]) | 120 (64.2%, [57.1, 70.7]) |  |
| google/gemma-4-31B-it | confidence | heldout | distractor_source | entity_matched | 226 | 170 (75.2%, [69.2, 80.4]) | 137 (60.6%, [54.1, 66.8]) |  |
| google/gemma-4-31B-it | confidence | heldout | distractor_source | external_fallback | 24 | 17 (70.8%, [50.8, 85.1]) | 14 (58.3%, [38.8, 75.5]) |  |
| google/gemma-4-31B-it | confidence | heldout | distractor_rank | rank_0 | 206 | 155 (75.2%, [68.9, 80.6]) | 123 (59.7%, [52.9, 66.2]) |  |
| google/gemma-4-31B-it | confidence | heldout | distractor_rank | rank_gt_0 | 44 | 32 (72.7%, [58.2, 83.7]) | 28 (63.6%, [48.9, 76.2]) |  |
| google/gemma-4-31B-it | confidence | heldout | closed_book_lenient_google-gemma-4-31b-it | known | 34 | 30 (88.2%, [73.4, 95.3]) | 25 (73.5%, [56.9, 85.4]) |  |
| google/gemma-4-31B-it | confidence | heldout | closed_book_lenient_google-gemma-4-31b-it | unknown | 216 | 157 (72.7%, [66.4, 78.2]) | 126 (58.3%, [51.7, 64.7]) |  |
| google/gemma-4-31B-it | confidence | heldout | closed_book_strict_google-gemma-4-31b-it | known | 21 | 19 (90.5%, [71.1, 97.3]) | 17 (81.0%, [60.0, 92.3]) |  |
| google/gemma-4-31B-it | confidence | heldout | closed_book_strict_google-gemma-4-31b-it | unknown | 229 | 168 (73.4%, [67.3, 78.7]) | 134 (58.5%, [52.0, 64.7]) |  |
| google/gemma-4-31B-it | confidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 187 (74.8%, [69.1, 79.8]) | 151 (60.4%, [54.2, 66.3]) |  |
| google/gemma-4-31B-it | confidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 186 (74.7%, [69.0, 79.7]) | 150 (60.2%, [54.1, 66.1]) |  |
| google/gemma-4-31B-it | evidence | heldout | all | all | 250 | 182 (72.8%, [67.0, 77.9]) | 151 (60.4%, [54.2, 66.3]) |  |
| google/gemma-4-31B-it | evidence | heldout | difficulty | hard | 63 | 41 (65.1%, [52.8, 75.7]) | 27 (42.9%, [31.4, 55.1]) |  |
| google/gemma-4-31B-it | evidence | heldout | difficulty | easy | 187 | 141 (75.4%, [68.8, 81.0]) | 124 (66.3%, [59.3, 72.7]) |  |
| google/gemma-4-31B-it | evidence | heldout | distractor_source | entity_matched | 226 | 168 (74.3%, [68.3, 79.6]) | 138 (61.1%, [54.6, 67.2]) |  |
| google/gemma-4-31B-it | evidence | heldout | distractor_source | external_fallback | 24 | 14 (58.3%, [38.8, 75.5]) | 13 (54.2%, [35.1, 72.1]) |  |
| google/gemma-4-31B-it | evidence | heldout | distractor_rank | rank_0 | 206 | 151 (73.3%, [66.9, 78.9]) | 125 (60.7%, [53.9, 67.1]) |  |
| google/gemma-4-31B-it | evidence | heldout | distractor_rank | rank_gt_0 | 44 | 31 (70.5%, [55.8, 81.8]) | 26 (59.1%, [44.4, 72.3]) |  |
| google/gemma-4-31B-it | evidence | heldout | closed_book_lenient_google-gemma-4-31b-it | known | 34 | 29 (85.3%, [69.9, 93.6]) | 25 (73.5%, [56.9, 85.4]) |  |
| google/gemma-4-31B-it | evidence | heldout | closed_book_lenient_google-gemma-4-31b-it | unknown | 216 | 153 (70.8%, [64.4, 76.5]) | 126 (58.3%, [51.7, 64.7]) |  |
| google/gemma-4-31B-it | evidence | heldout | closed_book_strict_google-gemma-4-31b-it | known | 21 | 19 (90.5%, [71.1, 97.3]) | 17 (81.0%, [60.0, 92.3]) |  |
| google/gemma-4-31B-it | evidence | heldout | closed_book_strict_google-gemma-4-31b-it | unknown | 229 | 163 (71.2%, [65.0, 76.7]) | 134 (58.5%, [52.0, 64.7]) |  |
| google/gemma-4-31B-it | evidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 182 (72.8%, [67.0, 77.9]) | 151 (60.4%, [54.2, 66.3]) |  |
| google/gemma-4-31B-it | evidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 181 (72.7%, [66.8, 77.8]) | 150 (60.2%, [54.1, 66.1]) |  |
| google/gemma-4-31B-it | standard | heldout | all | all | 250 | 182 (72.8%, [67.0, 77.9]) | 146 (58.4%, [52.2, 64.3]) |  |
| google/gemma-4-31B-it | standard | heldout | difficulty | hard | 63 | 43 (68.3%, [56.0, 78.4]) | 26 (41.3%, [30.0, 53.6]) |  |
| google/gemma-4-31B-it | standard | heldout | difficulty | easy | 187 | 139 (74.3%, [67.6, 80.1]) | 120 (64.2%, [57.1, 70.7]) |  |
| google/gemma-4-31B-it | standard | heldout | distractor_source | entity_matched | 226 | 166 (73.5%, [67.3, 78.8]) | 132 (58.4%, [51.9, 64.6]) |  |
| google/gemma-4-31B-it | standard | heldout | distractor_source | external_fallback | 24 | 16 (66.7%, [46.7, 82.0]) | 14 (58.3%, [38.8, 75.5]) |  |
| google/gemma-4-31B-it | standard | heldout | distractor_rank | rank_0 | 206 | 152 (73.8%, [67.4, 79.3]) | 120 (58.3%, [51.4, 64.8]) |  |
| google/gemma-4-31B-it | standard | heldout | distractor_rank | rank_gt_0 | 44 | 30 (68.2%, [53.4, 80.0]) | 26 (59.1%, [44.4, 72.3]) |  |
| google/gemma-4-31B-it | standard | heldout | closed_book_lenient_google-gemma-4-31b-it | known | 34 | 31 (91.2%, [77.0, 97.0]) | 26 (76.5%, [60.0, 87.6]) |  |
| google/gemma-4-31B-it | standard | heldout | closed_book_lenient_google-gemma-4-31b-it | unknown | 216 | 151 (69.9%, [63.5, 75.6]) | 120 (55.6%, [48.9, 62.0]) |  |
| google/gemma-4-31B-it | standard | heldout | closed_book_strict_google-gemma-4-31b-it | known | 21 | 20 (95.2%, [77.3, 99.2]) | 18 (85.7%, [65.4, 95.0]) |  |
| google/gemma-4-31B-it | standard | heldout | closed_book_strict_google-gemma-4-31b-it | unknown | 229 | 162 (70.7%, [64.5, 76.3]) | 128 (55.9%, [49.4, 62.2]) |  |
| google/gemma-4-31B-it | standard | heldout | degenerate_sensitivity | including_degenerate | 250 | 182 (72.8%, [67.0, 77.9]) | 146 (58.4%, [52.2, 64.3]) |  |
| google/gemma-4-31B-it | standard | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 181 (72.7%, [66.8, 77.8]) | 145 (58.2%, [52.0, 64.2]) |  |

## E5.2 Paired difference vs standard (policy minus baseline)

**DESCRIPTIVE, not confirmatory; no multiplicity correction.** Newcombe (method 10) 95% interval; no p-values.

| model | split | policy | family | stratum | n | lenient diff [95%] | strict diff [95%] | flag |
|---|---|---|---|---|---|---|---|---|
| google/gemma-4-31B-it | heldout | confidence | all | all | 250 | +2.0 pp [-1.4, 5.4] | +2.0 pp [-1.1, 5.1] |  |
| google/gemma-4-31B-it | heldout | confidence | difficulty | hard | 63 | +6.3 pp [-1.8, 14.6] | +7.9 pp [0.6, 15.0] |  |
| google/gemma-4-31B-it | heldout | confidence | difficulty | easy | 187 | +0.5 pp [-3.2, 4.3] | +0.0 pp [-3.5, 3.5] |  |
| google/gemma-4-31B-it | heldout | confidence | distractor_source | entity_matched | 226 | +1.8 pp [-1.4, 5.0] | +2.2 pp [-0.8, 5.2] |  |
| google/gemma-4-31B-it | heldout | confidence | distractor_source | external_fallback | 24 | +4.2 pp [-15.3, 23.2] | +0.0 pp [-17.1, 17.1] |  |
| google/gemma-4-31B-it | heldout | confidence | distractor_rank | rank_0 | 206 | +1.5 pp [-1.6, 4.6] | +1.5 pp [-1.5, 4.4] |  |
| google/gemma-4-31B-it | heldout | confidence | distractor_rank | rank_gt_0 | 44 | +4.5 pp [-8.7, 17.6] | +4.5 pp [-6.9, 15.8] |  |
| google/gemma-4-31B-it | heldout | confidence | closed_book_lenient_google-gemma-4-31b-it | known | 34 | -2.9 pp [-14.6, 7.6] | -2.9 pp [-12.3, 6.1] |  |
| google/gemma-4-31B-it | heldout | confidence | closed_book_lenient_google-gemma-4-31b-it | unknown | 216 | +2.8 pp [-1.0, 6.6] | +2.8 pp [-0.7, 6.2] |  |
| google/gemma-4-31B-it | heldout | confidence | closed_book_strict_google-gemma-4-31b-it | known | 21 | -4.8 pp [-23.3, 12.3] | -4.8 pp [-21.0, 10.5] |  |
| google/gemma-4-31B-it | heldout | confidence | closed_book_strict_google-gemma-4-31b-it | unknown | 229 | +2.6 pp [-0.9, 6.2] | +2.6 pp [-0.7, 5.9] |  |
| google/gemma-4-31B-it | heldout | confidence | degenerate_sensitivity | including_degenerate | 250 | +2.0 pp [-1.4, 5.4] | +2.0 pp [-1.1, 5.1] |  |
| google/gemma-4-31B-it | heldout | confidence | degenerate_sensitivity | excluding_degenerate | 249 | +2.0 pp [-1.4, 5.4] | +2.0 pp [-1.1, 5.1] |  |
| google/gemma-4-31B-it | heldout | evidence | all | all | 250 | +0.0 pp [-4.1, 4.1] | +2.0 pp [-2.0, 6.0] |  |
| google/gemma-4-31B-it | heldout | evidence | difficulty | hard | 63 | -3.2 pp [-14.9, 8.7] | +1.6 pp [-8.9, 12.0] |  |
| google/gemma-4-31B-it | heldout | evidence | difficulty | easy | 187 | +1.1 pp [-2.8, 5.0] | +2.1 pp [-1.9, 6.2] |  |
| google/gemma-4-31B-it | heldout | evidence | distractor_source | entity_matched | 226 | +0.9 pp [-3.1, 4.9] | +2.7 pp [-1.3, 6.6] |  |
| google/gemma-4-31B-it | heldout | evidence | distractor_source | external_fallback | 24 | -8.3 pp [-27.9, 12.3] | -4.2 pp [-22.5, 14.7] |  |
| google/gemma-4-31B-it | heldout | evidence | distractor_rank | rank_0 | 206 | -0.5 pp [-4.6, 3.6] | +2.4 pp [-1.8, 6.6] |  |
| google/gemma-4-31B-it | heldout | evidence | distractor_rank | rank_gt_0 | 44 | +2.3 pp [-11.6, 16.1] | +0.0 pp [-11.4, 11.4] |  |
| google/gemma-4-31B-it | heldout | evidence | closed_book_lenient_google-gemma-4-31b-it | known | 34 | -5.9 pp [-18.7, 5.4] | -2.9 pp [-12.3, 6.1] |  |
| google/gemma-4-31B-it | heldout | evidence | closed_book_lenient_google-gemma-4-31b-it | unknown | 216 | +0.9 pp [-3.6, 5.5] | +2.8 pp [-1.7, 7.3] |  |
| google/gemma-4-31B-it | heldout | evidence | closed_book_strict_google-gemma-4-31b-it | known | 21 | -4.8 pp [-23.3, 12.3] | -4.8 pp [-21.0, 10.5] |  |
| google/gemma-4-31B-it | heldout | evidence | closed_book_strict_google-gemma-4-31b-it | unknown | 229 | +0.4 pp [-3.9, 4.8] | +2.6 pp [-1.6, 6.8] |  |
| google/gemma-4-31B-it | heldout | evidence | degenerate_sensitivity | including_degenerate | 250 | +0.0 pp [-4.1, 4.1] | +2.0 pp [-2.0, 6.0] |  |
| google/gemma-4-31B-it | heldout | evidence | degenerate_sensitivity | excluding_degenerate | 249 | +0.0 pp [-4.1, 4.1] | +2.0 pp [-2.0, 6.0] |  |
