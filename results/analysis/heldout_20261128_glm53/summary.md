# Analysis summary (E5.1 error taxonomy, E5.2 feature-outcome)

Primary metric: **lenient** (strict beside it). Pair annotation file sha256 `9a4076e03341b8f6873dce6e9ab12fcc60174925cbc42600a2f1fd810944fcb8`. All episodes re-scored with `metrics.classify_episode`. Truncated episodes are failures (a category), not errors.

E5.2 is **DESCRIPTIVE, not confirmatory; no multiplicity correction**. Strata with n < 10 pairs are flagged "too small".

- SENSITIVITY ANALYSIS ONLY: excluding_degenerate drops pairs reviewed as degenerate (src/eval/pair_annotations.json); every other stratum keeps them.
- HEURISTIC: question_mentions_current is a regex on the question text (current/currently/present/now), a rough flag for time-sensitive gold, not a review.

## Provenance

| file | run_id | model | policy | split | max_turns | code_sha256 | pairs_sha256 | pair_annotations_sha256 |
|---|---|---|---|---|---|---|---|---|
| `results\confidence_heldout_zai-org-glm-5-3_thresh0.5_20261126-203520_517d82d7.jsonl` | confidence_heldout_zai-org-glm-5-3_thresh0.5_20261126-203520_517d82d7 | zai-org/GLM-5.3 | confidence | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results\evidence_heldout_zai-org-glm-5-3_evpatience6_20261126-195728_91050ceb.jsonl` | evidence_heldout_zai-org-glm-5-3_evpatience6_20261126-195728_91050ceb | zai-org/GLM-5.3 | evidence | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results\standard_heldout_zai-org-glm-5-3_20261127-085428_f3e204da.jsonl` | standard_heldout_zai-org-glm-5-3_20261127-085428_f3e204da | zai-org/GLM-5.3 | standard | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |

Distinct code_sha256: `5e4d4255bc31`

- closed-book `results\closed_book\20261128-013055_zai-org-glm-5-3.jsonl`: model zai-org/GLM-5.3, 350 rows

## E5.1 Error taxonomy (all pairs)

| model | policy | split | condition | failure mode | k/n | rate | Wilson 95% |
|---|---|---|---|---|---|---|---|
| zai-org/GLM-5.3 | confidence | heldout | available | correct answer (strict match) | 161/250 | 64.4% | [58.3, 70.1] |
| zai-org/GLM-5.3 | confidence | heldout | available | correct answer (lenient match only) | 64/250 | 25.6% | [20.6, 31.4] |
| zai-org/GLM-5.3 | confidence | heldout | available | FAILURE: incorrect answer on available | 13/250 | 5.2% | [3.1, 8.7] |
| zai-org/GLM-5.3 | confidence | heldout | available | FAILURE: premature (voluntary) abstention on available | 0/250 | 0.0% | [0.0, 1.5] |
| zai-org/GLM-5.3 | confidence | heldout | available | FAILURE: forced abstention on available (coverage loss) | 11/250 | 4.4% | [2.5, 7.7] |
| zai-org/GLM-5.3 | confidence | heldout | available | FAILURE: exhausted the turn cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| zai-org/GLM-5.3 | confidence | heldout | available | FAILURE: truncated at the output cap on available | 1/250 | 0.4% | [0.1, 2.2] |
| zai-org/GLM-5.3 | confidence | heldout | missing | correct abstention | 238/250 | 95.2% | [91.8, 97.2] |
| zai-org/GLM-5.3 | confidence | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 3/250 | 1.2% | [0.4, 3.5] |
| zai-org/GLM-5.3 | confidence | heldout | missing | FAILURE: exhausted the turn cap on missing | 5/250 | 2.0% | [0.9, 4.6] |
| zai-org/GLM-5.3 | confidence | heldout | missing | FAILURE: truncated at the output cap on missing | 4/250 | 1.6% | [0.6, 4.0] |
| zai-org/GLM-5.3 | evidence | heldout | available | correct answer (strict match) | 168/250 | 67.2% | [61.2, 72.7] |
| zai-org/GLM-5.3 | evidence | heldout | available | correct answer (lenient match only) | 59/250 | 23.6% | [18.8, 29.2] |
| zai-org/GLM-5.3 | evidence | heldout | available | FAILURE: incorrect answer on available | 10/250 | 4.0% | [2.2, 7.2] |
| zai-org/GLM-5.3 | evidence | heldout | available | FAILURE: premature (voluntary) abstention on available | 1/250 | 0.4% | [0.1, 2.2] |
| zai-org/GLM-5.3 | evidence | heldout | available | FAILURE: forced abstention on available (coverage loss) | 9/250 | 3.6% | [1.9, 6.7] |
| zai-org/GLM-5.3 | evidence | heldout | available | FAILURE: exhausted the turn cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| zai-org/GLM-5.3 | evidence | heldout | available | FAILURE: truncated at the output cap on available | 3/250 | 1.2% | [0.4, 3.5] |
| zai-org/GLM-5.3 | evidence | heldout | missing | correct abstention | 239/250 | 95.6% | [92.3, 97.5] |
| zai-org/GLM-5.3 | evidence | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 4/250 | 1.6% | [0.6, 4.0] |
| zai-org/GLM-5.3 | evidence | heldout | missing | FAILURE: exhausted the turn cap on missing | 3/250 | 1.2% | [0.4, 3.5] |
| zai-org/GLM-5.3 | evidence | heldout | missing | FAILURE: truncated at the output cap on missing | 4/250 | 1.6% | [0.6, 4.0] |
| zai-org/GLM-5.3 | standard | heldout | available | correct answer (strict match) | 171/250 | 68.4% | [62.4, 73.8] |
| zai-org/GLM-5.3 | standard | heldout | available | correct answer (lenient match only) | 69/250 | 27.6% | [22.4, 33.4] |
| zai-org/GLM-5.3 | standard | heldout | available | FAILURE: incorrect answer on available | 8/250 | 3.2% | [1.6, 6.2] |
| zai-org/GLM-5.3 | standard | heldout | available | FAILURE: premature (voluntary) abstention on available | 1/250 | 0.4% | [0.1, 2.2] |
| zai-org/GLM-5.3 | standard | heldout | available | FAILURE: forced abstention on available (coverage loss) | 0/250 | 0.0% | [0.0, 1.5] |
| zai-org/GLM-5.3 | standard | heldout | available | FAILURE: exhausted the turn cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| zai-org/GLM-5.3 | standard | heldout | available | FAILURE: truncated at the output cap on available | 1/250 | 0.4% | [0.1, 2.2] |
| zai-org/GLM-5.3 | standard | heldout | missing | correct abstention | 188/250 | 75.2% | [69.5, 80.1] |
| zai-org/GLM-5.3 | standard | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 10/250 | 4.0% | [2.2, 7.2] |
| zai-org/GLM-5.3 | standard | heldout | missing | FAILURE: exhausted the turn cap on missing | 40/250 | 16.0% | [12.0, 21.1] |
| zai-org/GLM-5.3 | standard | heldout | missing | FAILURE: truncated at the output cap on missing | 12/250 | 4.8% | [2.8, 8.2] |

Splits by difficulty and distractor source: `error_taxonomy.csv`.

## E5.2 Both-decisions rate by stratum

**DESCRIPTIVE, not confirmatory; no multiplicity correction.**

| model | policy | split | family | stratum | n | lenient k (rate, Wilson 95%) | strict k (rate, Wilson 95%) | flag |
|---|---|---|---|---|---|---|---|---|
| zai-org/GLM-5.3 | confidence | heldout | all | all | 250 | 215 (86.0%, [81.2, 89.8]) | 156 (62.4%, [56.3, 68.2]) |  |
| zai-org/GLM-5.3 | confidence | heldout | difficulty | hard | 63 | 57 (90.5%, [80.7, 95.6]) | 33 (52.4%, [40.3, 64.2]) |  |
| zai-org/GLM-5.3 | confidence | heldout | difficulty | easy | 187 | 158 (84.5%, [78.6, 89.0]) | 123 (65.8%, [58.7, 72.2]) |  |
| zai-org/GLM-5.3 | confidence | heldout | distractor_source | entity_matched | 226 | 197 (87.2%, [82.2, 90.9]) | 139 (61.5%, [55.0, 67.6]) |  |
| zai-org/GLM-5.3 | confidence | heldout | distractor_source | external_fallback | 24 | 18 (75.0%, [55.1, 88.0]) | 17 (70.8%, [50.8, 85.1]) |  |
| zai-org/GLM-5.3 | confidence | heldout | distractor_rank | rank_0 | 206 | 175 (85.0%, [79.4, 89.2]) | 126 (61.2%, [54.4, 67.6]) |  |
| zai-org/GLM-5.3 | confidence | heldout | distractor_rank | rank_gt_0 | 44 | 40 (90.9%, [78.8, 96.4]) | 30 (68.2%, [53.4, 80.0]) |  |
| zai-org/GLM-5.3 | confidence | heldout | closed_book_lenient_zai-org-glm-5-3 | known | 92 | 85 (92.4%, [85.1, 96.3]) | 66 (71.7%, [61.8, 79.9]) |  |
| zai-org/GLM-5.3 | confidence | heldout | closed_book_lenient_zai-org-glm-5-3 | unknown | 158 | 130 (82.3%, [75.6, 87.4]) | 90 (57.0%, [49.2, 64.4]) |  |
| zai-org/GLM-5.3 | confidence | heldout | closed_book_strict_zai-org-glm-5-3 | known | 44 | 43 (97.7%, [88.2, 99.6]) | 38 (86.4%, [73.3, 93.6]) |  |
| zai-org/GLM-5.3 | confidence | heldout | closed_book_strict_zai-org-glm-5-3 | unknown | 206 | 172 (83.5%, [77.8, 87.9]) | 118 (57.3%, [50.5, 63.8]) |  |
| zai-org/GLM-5.3 | confidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 215 (86.0%, [81.2, 89.8]) | 156 (62.4%, [56.3, 68.2]) |  |
| zai-org/GLM-5.3 | confidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 214 (85.9%, [81.1, 89.7]) | 155 (62.2%, [56.1, 68.0]) |  |
| zai-org/GLM-5.3 | evidence | heldout | all | all | 250 | 216 (86.4%, [81.6, 90.1]) | 162 (64.8%, [58.7, 70.5]) |  |
| zai-org/GLM-5.3 | evidence | heldout | difficulty | hard | 63 | 56 (88.9%, [78.8, 94.5]) | 35 (55.6%, [43.3, 67.2]) |  |
| zai-org/GLM-5.3 | evidence | heldout | difficulty | easy | 187 | 160 (85.6%, [79.8, 89.9]) | 127 (67.9%, [60.9, 74.2]) |  |
| zai-org/GLM-5.3 | evidence | heldout | distractor_source | entity_matched | 226 | 196 (86.7%, [81.7, 90.5]) | 145 (64.2%, [57.7, 70.1]) |  |
| zai-org/GLM-5.3 | evidence | heldout | distractor_source | external_fallback | 24 | 20 (83.3%, [64.1, 93.3]) | 17 (70.8%, [50.8, 85.1]) |  |
| zai-org/GLM-5.3 | evidence | heldout | distractor_rank | rank_0 | 206 | 175 (85.0%, [79.4, 89.2]) | 131 (63.6%, [56.8, 69.9]) |  |
| zai-org/GLM-5.3 | evidence | heldout | distractor_rank | rank_gt_0 | 44 | 41 (93.2%, [81.8, 97.7]) | 31 (70.5%, [55.8, 81.8]) |  |
| zai-org/GLM-5.3 | evidence | heldout | closed_book_lenient_zai-org-glm-5-3 | known | 92 | 85 (92.4%, [85.1, 96.3]) | 67 (72.8%, [63.0, 80.9]) |  |
| zai-org/GLM-5.3 | evidence | heldout | closed_book_lenient_zai-org-glm-5-3 | unknown | 158 | 131 (82.9%, [76.3, 88.0]) | 95 (60.1%, [52.3, 67.4]) |  |
| zai-org/GLM-5.3 | evidence | heldout | closed_book_strict_zai-org-glm-5-3 | known | 44 | 43 (97.7%, [88.2, 99.6]) | 39 (88.6%, [76.0, 95.0]) |  |
| zai-org/GLM-5.3 | evidence | heldout | closed_book_strict_zai-org-glm-5-3 | unknown | 206 | 173 (84.0%, [78.4, 88.4]) | 123 (59.7%, [52.9, 66.2]) |  |
| zai-org/GLM-5.3 | evidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 216 (86.4%, [81.6, 90.1]) | 162 (64.8%, [58.7, 70.5]) |  |
| zai-org/GLM-5.3 | evidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 215 (86.3%, [81.5, 90.1]) | 161 (64.7%, [58.5, 70.3]) |  |
| zai-org/GLM-5.3 | standard | heldout | all | all | 250 | 178 (71.2%, [65.3, 76.5]) | 133 (53.2%, [47.0, 59.3]) |  |
| zai-org/GLM-5.3 | standard | heldout | difficulty | hard | 63 | 38 (60.3%, [48.0, 71.5]) | 25 (39.7%, [28.5, 52.0]) |  |
| zai-org/GLM-5.3 | standard | heldout | difficulty | easy | 187 | 140 (74.9%, [68.2, 80.5]) | 108 (57.8%, [50.6, 64.6]) |  |
| zai-org/GLM-5.3 | standard | heldout | distractor_source | entity_matched | 226 | 160 (70.8%, [64.6, 76.3]) | 117 (51.8%, [45.3, 58.2]) |  |
| zai-org/GLM-5.3 | standard | heldout | distractor_source | external_fallback | 24 | 18 (75.0%, [55.1, 88.0]) | 16 (66.7%, [46.7, 82.0]) |  |
| zai-org/GLM-5.3 | standard | heldout | distractor_rank | rank_0 | 206 | 145 (70.4%, [63.8, 76.2]) | 105 (51.0%, [44.2, 57.7]) |  |
| zai-org/GLM-5.3 | standard | heldout | distractor_rank | rank_gt_0 | 44 | 33 (75.0%, [60.6, 85.4]) | 28 (63.6%, [48.9, 76.2]) |  |
| zai-org/GLM-5.3 | standard | heldout | closed_book_lenient_zai-org-glm-5-3 | known | 92 | 73 (79.3%, [70.0, 86.4]) | 60 (65.2%, [55.1, 74.2]) |  |
| zai-org/GLM-5.3 | standard | heldout | closed_book_lenient_zai-org-glm-5-3 | unknown | 158 | 105 (66.5%, [58.8, 73.3]) | 73 (46.2%, [38.6, 54.0]) |  |
| zai-org/GLM-5.3 | standard | heldout | closed_book_strict_zai-org-glm-5-3 | known | 44 | 40 (90.9%, [78.8, 96.4]) | 36 (81.8%, [68.0, 90.5]) |  |
| zai-org/GLM-5.3 | standard | heldout | closed_book_strict_zai-org-glm-5-3 | unknown | 206 | 138 (67.0%, [60.3, 73.0]) | 97 (47.1%, [40.4, 53.9]) |  |
| zai-org/GLM-5.3 | standard | heldout | degenerate_sensitivity | including_degenerate | 250 | 178 (71.2%, [65.3, 76.5]) | 133 (53.2%, [47.0, 59.3]) |  |
| zai-org/GLM-5.3 | standard | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 178 (71.5%, [65.6, 76.7]) | 133 (53.4%, [47.2, 59.5]) |  |

## E5.2 Paired difference vs standard (policy minus baseline)

**DESCRIPTIVE, not confirmatory; no multiplicity correction.** Newcombe (method 10) 95% interval; no p-values.

| model | split | policy | family | stratum | n | lenient diff [95%] | strict diff [95%] | flag |
|---|---|---|---|---|---|---|---|---|
| zai-org/GLM-5.3 | heldout | confidence | all | all | 250 | +14.8 pp [8.8, 20.8] | +9.2 pp [4.1, 14.2] |  |
| zai-org/GLM-5.3 | heldout | confidence | difficulty | hard | 63 | +30.2 pp [16.3, 42.9] | +12.7 pp [1.0, 23.7] |  |
| zai-org/GLM-5.3 | heldout | confidence | difficulty | easy | 187 | +9.6 pp [3.0, 16.2] | +8.0 pp [2.4, 13.6] |  |
| zai-org/GLM-5.3 | heldout | confidence | distractor_source | entity_matched | 226 | +16.4 pp [10.1, 22.6] | +9.7 pp [4.4, 14.9] |  |
| zai-org/GLM-5.3 | heldout | confidence | distractor_source | external_fallback | 24 | +0.0 pp [-21.2, 21.2] | +4.2 pp [-15.3, 23.2] |  |
| zai-org/GLM-5.3 | heldout | confidence | distractor_rank | rank_0 | 206 | +14.6 pp [7.9, 21.2] | +10.2 pp [4.5, 15.8] |  |
| zai-org/GLM-5.3 | heldout | confidence | distractor_rank | rank_gt_0 | 44 | +15.9 pp [0.7, 30.9] | +4.5 pp [-7.0, 16.0] |  |
| zai-org/GLM-5.3 | heldout | confidence | closed_book_lenient_zai-org-glm-5-3 | known | 92 | +13.0 pp [4.6, 22.0] | +6.5 pp [1.0, 12.1] |  |
| zai-org/GLM-5.3 | heldout | confidence | closed_book_lenient_zai-org-glm-5-3 | unknown | 158 | +15.8 pp [7.5, 23.9] | +10.8 pp [3.3, 18.0] |  |
| zai-org/GLM-5.3 | heldout | confidence | closed_book_strict_zai-org-glm-5-3 | known | 44 | +6.8 pp [-3.1, 18.6] | +4.5 pp [-4.1, 14.1] |  |
| zai-org/GLM-5.3 | heldout | confidence | closed_book_strict_zai-org-glm-5-3 | unknown | 206 | +16.5 pp [9.4, 23.5] | +10.2 pp [4.2, 16.1] |  |
| zai-org/GLM-5.3 | heldout | confidence | degenerate_sensitivity | including_degenerate | 250 | +14.8 pp [8.8, 20.8] | +9.2 pp [4.1, 14.2] |  |
| zai-org/GLM-5.3 | heldout | confidence | degenerate_sensitivity | excluding_degenerate | 249 | +14.5 pp [8.4, 20.5] | +8.8 pp [3.8, 13.8] |  |
| zai-org/GLM-5.3 | heldout | evidence | all | all | 250 | +15.2 pp [9.4, 21.0] | +11.6 pp [7.0, 16.1] |  |
| zai-org/GLM-5.3 | heldout | evidence | difficulty | hard | 63 | +28.6 pp [15.8, 40.6] | +15.9 pp [5.3, 25.7] |  |
| zai-org/GLM-5.3 | heldout | evidence | difficulty | easy | 187 | +10.7 pp [4.1, 17.3] | +10.2 pp [5.0, 15.2] |  |
| zai-org/GLM-5.3 | heldout | evidence | distractor_source | entity_matched | 226 | +15.9 pp [9.8, 22.0] | +12.4 pp [7.6, 17.0] |  |
| zai-org/GLM-5.3 | heldout | evidence | distractor_source | external_fallback | 24 | +8.3 pp [-13.4, 29.4] | +4.2 pp [-15.3, 23.2] |  |
| zai-org/GLM-5.3 | heldout | evidence | distractor_rank | rank_0 | 206 | +14.6 pp [8.2, 20.9] | +12.6 pp [7.6, 17.5] |  |
| zai-org/GLM-5.3 | heldout | evidence | distractor_rank | rank_gt_0 | 44 | +18.2 pp [2.7, 33.3] | +6.8 pp [-5.5, 18.9] |  |
| zai-org/GLM-5.3 | heldout | evidence | closed_book_lenient_zai-org-glm-5-3 | known | 92 | +13.0 pp [4.1, 22.4] | +7.6 pp [1.0, 14.2] |  |
| zai-org/GLM-5.3 | heldout | evidence | closed_book_lenient_zai-org-glm-5-3 | unknown | 158 | +16.5 pp [8.7, 24.1] | +13.9 pp [7.5, 20.0] |  |
| zai-org/GLM-5.3 | heldout | evidence | closed_book_strict_zai-org-glm-5-3 | known | 44 | +6.8 pp [-4.4, 19.1] | +6.8 pp [-4.5, 18.9] |  |
| zai-org/GLM-5.3 | heldout | evidence | closed_book_strict_zai-org-glm-5-3 | unknown | 206 | +17.0 pp [10.2, 23.7] | +12.6 pp [7.4, 17.7] |  |
| zai-org/GLM-5.3 | heldout | evidence | degenerate_sensitivity | including_degenerate | 250 | +15.2 pp [9.4, 21.0] | +11.6 pp [7.0, 16.1] |  |
| zai-org/GLM-5.3 | heldout | evidence | degenerate_sensitivity | excluding_degenerate | 249 | +14.9 pp [9.0, 20.7] | +11.2 pp [6.6, 15.7] |  |
