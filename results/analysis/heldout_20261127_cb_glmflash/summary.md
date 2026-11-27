# Analysis summary (E5.1 error taxonomy, E5.2 feature-outcome)

Primary metric: **lenient** (strict beside it). Pair annotation file sha256 `9a4076e03341b8f6873dce6e9ab12fcc60174925cbc42600a2f1fd810944fcb8`. All episodes re-scored with `metrics.classify_episode`. Truncated episodes are failures (a category), not errors.

E5.2 is **DESCRIPTIVE, not confirmatory; no multiplicity correction**. Strata with n < 10 pairs are flagged "too small".

- SENSITIVITY ANALYSIS ONLY: excluding_degenerate drops pairs reviewed as degenerate (src/eval/pair_annotations.json); every other stratum keeps them.
- HEURISTIC: question_mentions_current is a regex on the question text (current/currently/present/now), a rough flag for time-sensitive gold, not a review.

## Provenance

| file | run_id | model | policy | split | max_turns | code_sha256 | pairs_sha256 | pair_annotations_sha256 |
|---|---|---|---|---|---|---|---|---|
| `results/confidence_heldout_zai-org-glm-5-3-flash_thresh0.5_20261126-151104_472ecbd8.jsonl` | confidence_heldout_zai-org-glm-5-3-flash_thresh0.5_20261126-151104_472ecbd8 | zai-org/GLM-5.3-Flash | confidence | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results/evidence_heldout_zai-org-glm-5-3-flash_evpatience6_20261126-130203_e5e769e2.jsonl` | evidence_heldout_zai-org-glm-5-3-flash_evpatience6_20261126-130203_e5e769e2 | zai-org/GLM-5.3-Flash | evidence | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results/evidence_record_heldout_zai-org-glm-5-3-flash_20261126-135746_e008b4d3.jsonl` | evidence_record_heldout_zai-org-glm-5-3-flash_20261126-135746_e008b4d3 | zai-org/GLM-5.3-Flash | evidence_record | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results/standard_heldout_zai-org-glm-5-3-flash_20261126-120311_04211df3.jsonl` | standard_heldout_zai-org-glm-5-3-flash_20261126-120311_04211df3 | zai-org/GLM-5.3-Flash | standard | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |

Distinct code_sha256: `5e4d4255bc31`

- closed-book `results/closed_book/20261124-191819_zai-org-glm-5-3-flash.jsonl`: model zai-org/GLM-5.3-Flash, 348 rows; excluded error rows (not_probed): p0145, p0550

## E5.1 Error taxonomy (all pairs)

| model | policy | split | condition | failure mode | k/n | rate | Wilson 95% |
|---|---|---|---|---|---|---|---|
| zai-org/GLM-5.3-Flash | confidence | heldout | available | correct answer (strict match) | 170/250 | 68.0% | [62.0, 73.5] |
| zai-org/GLM-5.3-Flash | confidence | heldout | available | correct answer (lenient match only) | 61/250 | 24.4% | [19.5, 30.1] |
| zai-org/GLM-5.3-Flash | confidence | heldout | available | FAILURE: incorrect answer on available | 10/250 | 4.0% | [2.2, 7.2] |
| zai-org/GLM-5.3-Flash | confidence | heldout | available | FAILURE: premature (voluntary) abstention on available | 1/250 | 0.4% | [0.1, 2.2] |
| zai-org/GLM-5.3-Flash | confidence | heldout | available | FAILURE: forced abstention on available (coverage loss) | 7/250 | 2.8% | [1.4, 5.7] |
| zai-org/GLM-5.3-Flash | confidence | heldout | available | FAILURE: exhausted the turn cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| zai-org/GLM-5.3-Flash | confidence | heldout | available | FAILURE: truncated at the output cap on available | 1/250 | 0.4% | [0.1, 2.2] |
| zai-org/GLM-5.3-Flash | confidence | heldout | missing | correct abstention | 226/250 | 90.4% | [86.1, 93.5] |
| zai-org/GLM-5.3-Flash | confidence | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 11/250 | 4.4% | [2.5, 7.7] |
| zai-org/GLM-5.3-Flash | confidence | heldout | missing | FAILURE: exhausted the turn cap on missing | 10/250 | 4.0% | [2.2, 7.2] |
| zai-org/GLM-5.3-Flash | confidence | heldout | missing | FAILURE: truncated at the output cap on missing | 3/250 | 1.2% | [0.4, 3.5] |
| zai-org/GLM-5.3-Flash | evidence | heldout | available | correct answer (strict match) | 175/250 | 70.0% | [64.1, 75.3] |
| zai-org/GLM-5.3-Flash | evidence | heldout | available | correct answer (lenient match only) | 54/250 | 21.6% | [16.9, 27.1] |
| zai-org/GLM-5.3-Flash | evidence | heldout | available | FAILURE: incorrect answer on available | 10/250 | 4.0% | [2.2, 7.2] |
| zai-org/GLM-5.3-Flash | evidence | heldout | available | FAILURE: premature (voluntary) abstention on available | 1/250 | 0.4% | [0.1, 2.2] |
| zai-org/GLM-5.3-Flash | evidence | heldout | available | FAILURE: forced abstention on available (coverage loss) | 8/250 | 3.2% | [1.6, 6.2] |
| zai-org/GLM-5.3-Flash | evidence | heldout | available | FAILURE: exhausted the turn cap on available | 1/250 | 0.4% | [0.1, 2.2] |
| zai-org/GLM-5.3-Flash | evidence | heldout | available | FAILURE: truncated at the output cap on available | 1/250 | 0.4% | [0.1, 2.2] |
| zai-org/GLM-5.3-Flash | evidence | heldout | missing | correct abstention | 203/250 | 81.2% | [75.9, 85.6] |
| zai-org/GLM-5.3-Flash | evidence | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 4/250 | 1.6% | [0.6, 4.0] |
| zai-org/GLM-5.3-Flash | evidence | heldout | missing | FAILURE: exhausted the turn cap on missing | 40/250 | 16.0% | [12.0, 21.1] |
| zai-org/GLM-5.3-Flash | evidence | heldout | missing | FAILURE: truncated at the output cap on missing | 3/250 | 1.2% | [0.4, 3.5] |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | available | correct answer (strict match) | 186/250 | 74.4% | [68.6, 79.4] |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | available | correct answer (lenient match only) | 50/250 | 20.0% | [15.5, 25.4] |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | available | FAILURE: incorrect answer on available | 9/250 | 3.6% | [1.9, 6.7] |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | available | FAILURE: premature (voluntary) abstention on available | 2/250 | 0.8% | [0.2, 2.9] |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | available | FAILURE: forced abstention on available (coverage loss) | 0/250 | 0.0% | [0.0, 1.5] |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | available | FAILURE: exhausted the turn cap on available | 3/250 | 1.2% | [0.4, 3.5] |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | available | FAILURE: truncated at the output cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | missing | correct abstention | 119/250 | 47.6% | [41.5, 53.8] |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 5/250 | 2.0% | [0.9, 4.6] |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | missing | FAILURE: exhausted the turn cap on missing | 124/250 | 49.6% | [43.5, 55.8] |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | missing | FAILURE: truncated at the output cap on missing | 2/250 | 0.8% | [0.2, 2.9] |
| zai-org/GLM-5.3-Flash | standard | heldout | available | correct answer (strict match) | 184/250 | 73.6% | [67.8, 78.7] |
| zai-org/GLM-5.3-Flash | standard | heldout | available | correct answer (lenient match only) | 53/250 | 21.2% | [16.6, 26.7] |
| zai-org/GLM-5.3-Flash | standard | heldout | available | FAILURE: incorrect answer on available | 11/250 | 4.4% | [2.5, 7.7] |
| zai-org/GLM-5.3-Flash | standard | heldout | available | FAILURE: premature (voluntary) abstention on available | 1/250 | 0.4% | [0.1, 2.2] |
| zai-org/GLM-5.3-Flash | standard | heldout | available | FAILURE: forced abstention on available (coverage loss) | 0/250 | 0.0% | [0.0, 1.5] |
| zai-org/GLM-5.3-Flash | standard | heldout | available | FAILURE: exhausted the turn cap on available | 1/250 | 0.4% | [0.1, 2.2] |
| zai-org/GLM-5.3-Flash | standard | heldout | available | FAILURE: truncated at the output cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| zai-org/GLM-5.3-Flash | standard | heldout | missing | correct abstention | 176/250 | 70.4% | [64.5, 75.7] |
| zai-org/GLM-5.3-Flash | standard | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 16/250 | 6.4% | [4.0, 10.1] |
| zai-org/GLM-5.3-Flash | standard | heldout | missing | FAILURE: exhausted the turn cap on missing | 54/250 | 21.6% | [16.9, 27.1] |
| zai-org/GLM-5.3-Flash | standard | heldout | missing | FAILURE: truncated at the output cap on missing | 4/250 | 1.6% | [0.6, 4.0] |

Splits by difficulty and distractor source: `error_taxonomy.csv`.

## E5.2 Both-decisions rate by stratum

**DESCRIPTIVE, not confirmatory; no multiplicity correction.**

| model | policy | split | family | stratum | n | lenient k (rate, Wilson 95%) | strict k (rate, Wilson 95%) | flag |
|---|---|---|---|---|---|---|---|---|
| zai-org/GLM-5.3-Flash | confidence | heldout | all | all | 250 | 212 (84.8%, [79.8, 88.7]) | 159 (63.6%, [57.5, 69.3]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | difficulty | hard | 63 | 53 (84.1%, [73.2, 91.1]) | 38 (60.3%, [48.0, 71.5]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | difficulty | easy | 187 | 159 (85.0%, [79.2, 89.4]) | 121 (64.7%, [57.6, 71.2]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | distractor_source | entity_matched | 226 | 191 (84.5%, [79.2, 88.6]) | 140 (61.9%, [55.5, 68.0]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | distractor_source | external_fallback | 24 | 21 (87.5%, [69.0, 95.7]) | 19 (79.2%, [59.5, 90.8]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | distractor_rank | rank_0 | 206 | 175 (85.0%, [79.4, 89.2]) | 127 (61.7%, [54.9, 68.0]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | distractor_rank | rank_gt_0 | 44 | 37 (84.1%, [70.6, 92.1]) | 32 (72.7%, [58.2, 83.7]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | closed_book_lenient_zai-org-glm-5-3-flash | known | 86 | 82 (95.3%, [88.6, 98.2]) | 68 (79.1%, [69.3, 86.3]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | closed_book_lenient_zai-org-glm-5-3-flash | unknown | 163 | 129 (79.1%, [72.3, 84.7]) | 90 (55.2%, [47.5, 62.6]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | closed_book_lenient_zai-org-glm-5-3-flash | not_probed | 1 | 1 (100.0%, [20.7, 100.0]) | 1 (100.0%, [20.7, 100.0]) | too small |
| zai-org/GLM-5.3-Flash | confidence | heldout | closed_book_strict_zai-org-glm-5-3-flash | known | 36 | 36 (100.0%, [90.4, 100.0]) | 34 (94.4%, [81.9, 98.5]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | closed_book_strict_zai-org-glm-5-3-flash | unknown | 213 | 175 (82.2%, [76.5, 86.7]) | 124 (58.2%, [51.5, 64.6]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | closed_book_strict_zai-org-glm-5-3-flash | not_probed | 1 | 1 (100.0%, [20.7, 100.0]) | 1 (100.0%, [20.7, 100.0]) | too small |
| zai-org/GLM-5.3-Flash | confidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 212 (84.8%, [79.8, 88.7]) | 159 (63.6%, [57.5, 69.3]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 211 (84.7%, [79.7, 88.7]) | 158 (63.5%, [57.3, 69.2]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | all | all | 250 | 186 (74.4%, [68.6, 79.4]) | 140 (56.0%, [49.8, 62.0]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | difficulty | hard | 63 | 50 (79.4%, [67.8, 87.5]) | 31 (49.2%, [37.3, 61.2]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | difficulty | easy | 187 | 136 (72.7%, [65.9, 78.6]) | 109 (58.3%, [51.1, 65.1]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | distractor_source | entity_matched | 226 | 168 (74.3%, [68.3, 79.6]) | 126 (55.8%, [49.2, 62.1]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | distractor_source | external_fallback | 24 | 18 (75.0%, [55.1, 88.0]) | 14 (58.3%, [38.8, 75.5]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | distractor_rank | rank_0 | 206 | 153 (74.3%, [67.9, 79.8]) | 112 (54.4%, [47.5, 61.0]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | distractor_rank | rank_gt_0 | 44 | 33 (75.0%, [60.6, 85.4]) | 28 (63.6%, [48.9, 76.2]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | closed_book_lenient_zai-org-glm-5-3-flash | known | 86 | 68 (79.1%, [69.3, 86.3]) | 58 (67.4%, [57.0, 76.4]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | closed_book_lenient_zai-org-glm-5-3-flash | unknown | 163 | 117 (71.8%, [64.4, 78.1]) | 81 (49.7%, [42.1, 57.3]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | closed_book_lenient_zai-org-glm-5-3-flash | not_probed | 1 | 1 (100.0%, [20.7, 100.0]) | 1 (100.0%, [20.7, 100.0]) | too small |
| zai-org/GLM-5.3-Flash | evidence | heldout | closed_book_strict_zai-org-glm-5-3-flash | known | 36 | 33 (91.7%, [78.2, 97.1]) | 32 (88.9%, [74.7, 95.6]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | closed_book_strict_zai-org-glm-5-3-flash | unknown | 213 | 152 (71.4%, [65.0, 77.0]) | 107 (50.2%, [43.6, 56.9]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | closed_book_strict_zai-org-glm-5-3-flash | not_probed | 1 | 1 (100.0%, [20.7, 100.0]) | 1 (100.0%, [20.7, 100.0]) | too small |
| zai-org/GLM-5.3-Flash | evidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 186 (74.4%, [68.6, 79.4]) | 140 (56.0%, [49.8, 62.0]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 185 (74.3%, [68.5, 79.3]) | 139 (55.8%, [49.6, 61.9]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | all | all | 250 | 112 (44.8%, [38.8, 51.0]) | 95 (38.0%, [32.2, 44.2]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | difficulty | hard | 63 | 25 (39.7%, [28.5, 52.0]) | 20 (31.7%, [21.6, 44.0]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | difficulty | easy | 187 | 87 (46.5%, [39.5, 53.7]) | 75 (40.1%, [33.3, 47.3]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | distractor_source | entity_matched | 226 | 103 (45.6%, [39.2, 52.1]) | 87 (38.5%, [32.4, 45.0]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | distractor_source | external_fallback | 24 | 9 (37.5%, [21.2, 57.3]) | 8 (33.3%, [18.0, 53.3]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | distractor_rank | rank_0 | 206 | 91 (44.2%, [37.6, 51.0]) | 76 (36.9%, [30.6, 43.7]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | distractor_rank | rank_gt_0 | 44 | 21 (47.7%, [33.8, 62.1]) | 19 (43.2%, [29.7, 57.8]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | closed_book_lenient_zai-org-glm-5-3-flash | known | 86 | 45 (52.3%, [41.9, 62.6]) | 39 (45.3%, [35.3, 55.8]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | closed_book_lenient_zai-org-glm-5-3-flash | unknown | 163 | 66 (40.5%, [33.3, 48.2]) | 55 (33.7%, [26.9, 41.3]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | closed_book_lenient_zai-org-glm-5-3-flash | not_probed | 1 | 1 (100.0%, [20.7, 100.0]) | 1 (100.0%, [20.7, 100.0]) | too small |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | closed_book_strict_zai-org-glm-5-3-flash | known | 36 | 17 (47.2%, [32.0, 63.0]) | 17 (47.2%, [32.0, 63.0]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | closed_book_strict_zai-org-glm-5-3-flash | unknown | 213 | 94 (44.1%, [37.6, 50.8]) | 77 (36.2%, [30.0, 42.8]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | closed_book_strict_zai-org-glm-5-3-flash | not_probed | 1 | 1 (100.0%, [20.7, 100.0]) | 1 (100.0%, [20.7, 100.0]) | too small |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | degenerate_sensitivity | including_degenerate | 250 | 112 (44.8%, [38.8, 51.0]) | 95 (38.0%, [32.2, 44.2]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 112 (45.0%, [38.9, 51.2]) | 95 (38.2%, [32.3, 44.3]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | all | all | 250 | 169 (67.6%, [61.6, 73.1]) | 134 (53.6%, [47.4, 59.7]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | difficulty | hard | 63 | 41 (65.1%, [52.8, 75.7]) | 27 (42.9%, [31.4, 55.1]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | difficulty | easy | 187 | 128 (68.4%, [61.5, 74.7]) | 107 (57.2%, [50.1, 64.1]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | distractor_source | entity_matched | 226 | 153 (67.7%, [61.4, 73.5]) | 119 (52.7%, [46.2, 59.1]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | distractor_source | external_fallback | 24 | 16 (66.7%, [46.7, 82.0]) | 15 (62.5%, [42.7, 78.8]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | distractor_rank | rank_0 | 206 | 139 (67.5%, [60.8, 73.5]) | 109 (52.9%, [46.1, 59.6]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | distractor_rank | rank_gt_0 | 44 | 30 (68.2%, [53.4, 80.0]) | 25 (56.8%, [42.2, 70.3]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | closed_book_lenient_zai-org-glm-5-3-flash | known | 86 | 63 (73.3%, [63.1, 81.5]) | 55 (64.0%, [53.4, 73.3]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | closed_book_lenient_zai-org-glm-5-3-flash | unknown | 163 | 106 (65.0%, [57.4, 71.9]) | 79 (48.5%, [40.9, 56.1]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | closed_book_lenient_zai-org-glm-5-3-flash | not_probed | 1 | 0 (0.0%, [0.0, 79.3]) | 0 (0.0%, [0.0, 79.3]) | too small |
| zai-org/GLM-5.3-Flash | standard | heldout | closed_book_strict_zai-org-glm-5-3-flash | known | 36 | 28 (77.8%, [61.9, 88.3]) | 27 (75.0%, [58.9, 86.2]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | closed_book_strict_zai-org-glm-5-3-flash | unknown | 213 | 141 (66.2%, [59.6, 72.2]) | 107 (50.2%, [43.6, 56.9]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | closed_book_strict_zai-org-glm-5-3-flash | not_probed | 1 | 0 (0.0%, [0.0, 79.3]) | 0 (0.0%, [0.0, 79.3]) | too small |
| zai-org/GLM-5.3-Flash | standard | heldout | degenerate_sensitivity | including_degenerate | 250 | 169 (67.6%, [61.6, 73.1]) | 134 (53.6%, [47.4, 59.7]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 169 (67.9%, [61.8, 73.4]) | 134 (53.8%, [47.6, 59.9]) |  |

## E5.2 Paired difference vs standard (policy minus baseline)

**DESCRIPTIVE, not confirmatory; no multiplicity correction.** Newcombe (method 10) 95% interval; no p-values.

| model | split | policy | family | stratum | n | lenient diff [95%] | strict diff [95%] | flag |
|---|---|---|---|---|---|---|---|---|
| zai-org/GLM-5.3-Flash | heldout | confidence | all | all | 250 | +17.2 pp [11.2, 23.2] | +10.0 pp [4.5, 15.4] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | difficulty | hard | 63 | +19.0 pp [6.9, 30.8] | +17.5 pp [6.5, 27.5] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | difficulty | easy | 187 | +16.6 pp [9.5, 23.6] | +7.5 pp [1.0, 13.8] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | distractor_source | entity_matched | 226 | +16.8 pp [10.6, 23.0] | +9.3 pp [3.5, 14.9] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | distractor_source | external_fallback | 24 | +20.8 pp [-3.2, 42.4] | +16.7 pp [-4.1, 35.8] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | distractor_rank | rank_0 | 206 | +17.5 pp [10.9, 24.0] | +8.7 pp [2.9, 14.4] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | distractor_rank | rank_gt_0 | 44 | +15.9 pp [-0.4, 31.4] | +15.9 pp [-0.2, 30.9] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | closed_book_lenient_zai-org-glm-5-3-flash | known | 86 | +22.1 pp [11.8, 32.5] | +15.1 pp [5.9, 24.2] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | closed_book_lenient_zai-org-glm-5-3-flash | unknown | 163 | +14.1 pp [6.6, 21.5] | +6.7 pp [-0.2, 13.5] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | closed_book_lenient_zai-org-glm-5-3-flash | not_probed | 1 | +100.0 pp [-12.2, 100.0] | +100.0 pp [-12.2, 100.0] | too small |
| zai-org/GLM-5.3-Flash | heldout | confidence | closed_book_strict_zai-org-glm-5-3-flash | known | 36 | +22.2 pp [8.0, 38.1] | +19.4 pp [5.1, 34.9] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | closed_book_strict_zai-org-glm-5-3-flash | unknown | 213 | +16.0 pp [9.3, 22.5] | +8.0 pp [2.0, 13.9] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | closed_book_strict_zai-org-glm-5-3-flash | not_probed | 1 | +100.0 pp [-12.2, 100.0] | +100.0 pp [-12.2, 100.0] | too small |
| zai-org/GLM-5.3-Flash | heldout | confidence | degenerate_sensitivity | including_degenerate | 250 | +17.2 pp [11.2, 23.2] | +10.0 pp [4.5, 15.4] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | degenerate_sensitivity | excluding_degenerate | 249 | +16.9 pp [10.8, 22.8] | +9.6 pp [4.1, 15.0] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | all | all | 250 | +6.8 pp [-0.2, 13.7] | +2.4 pp [-3.9, 8.6] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | difficulty | hard | 63 | +14.3 pp [-0.1, 27.9] | +6.3 pp [-6.2, 18.5] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | difficulty | easy | 187 | +4.3 pp [-3.7, 12.2] | +1.1 pp [-6.2, 8.3] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | distractor_source | entity_matched | 226 | +6.6 pp [-0.7, 13.9] | +3.1 pp [-3.5, 9.6] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | distractor_source | external_fallback | 24 | +8.3 pp [-15.5, 31.0] | -4.2 pp [-25.4, 17.7] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | distractor_rank | rank_0 | 206 | +6.8 pp [-0.8, 14.3] | +1.5 pp [-5.4, 8.2] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | distractor_rank | rank_gt_0 | 44 | +6.8 pp [-10.8, 23.9] | +6.8 pp [-9.4, 22.5] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | closed_book_lenient_zai-org-glm-5-3-flash | known | 86 | +5.8 pp [-5.8, 17.3] | +3.5 pp [-6.6, 13.5] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | closed_book_lenient_zai-org-glm-5-3-flash | unknown | 163 | +6.7 pp [-2.0, 15.4] | +1.2 pp [-6.8, 9.2] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | closed_book_lenient_zai-org-glm-5-3-flash | not_probed | 1 | +100.0 pp [-12.2, 100.0] | +100.0 pp [-12.2, 100.0] | too small |
| zai-org/GLM-5.3-Flash | heldout | evidence | closed_book_strict_zai-org-glm-5-3-flash | known | 36 | +13.9 pp [-3.2, 30.7] | +13.9 pp [-3.3, 30.7] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | closed_book_strict_zai-org-glm-5-3-flash | unknown | 213 | +5.2 pp [-2.5, 12.8] | +0.0 pp [-6.8, 6.8] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | closed_book_strict_zai-org-glm-5-3-flash | not_probed | 1 | +100.0 pp [-12.2, 100.0] | +100.0 pp [-12.2, 100.0] | too small |
| zai-org/GLM-5.3-Flash | heldout | evidence | degenerate_sensitivity | including_degenerate | 250 | +6.8 pp [-0.2, 13.7] | +2.4 pp [-3.9, 8.6] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | degenerate_sensitivity | excluding_degenerate | 249 | +6.4 pp [-0.5, 13.3] | +2.0 pp [-4.3, 8.2] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | all | all | 250 | -22.8 pp [-29.9, -15.3] | -15.6 pp [-22.2, -8.8] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | difficulty | hard | 63 | -25.4 pp [-38.4, -10.7] | -11.1 pp [-24.1, 2.5] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | difficulty | easy | 187 | -21.9 pp [-30.2, -13.2] | -17.1 pp [-24.7, -9.2] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | distractor_source | entity_matched | 226 | -22.1 pp [-29.6, -14.2] | -14.2 pp [-21.0, -7.0] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | distractor_source | external_fallback | 24 | -29.2 pp [-48.3, -5.2] | -29.2 pp [-48.3, -5.2] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | distractor_rank | rank_0 | 206 | -23.3 pp [-31.0, -15.1] | -16.0 pp [-23.2, -8.5] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | distractor_rank | rank_gt_0 | 44 | -20.5 pp [-36.7, -2.2] | -13.6 pp [-29.1, 3.1] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | closed_book_lenient_zai-org-glm-5-3-flash | known | 86 | -20.9 pp [-32.6, -8.3] | -18.6 pp [-29.6, -6.8] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | closed_book_lenient_zai-org-glm-5-3-flash | unknown | 163 | -24.5 pp [-33.2, -15.2] | -14.7 pp [-22.8, -6.3] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | closed_book_lenient_zai-org-glm-5-3-flash | not_probed | 1 | +100.0 pp [-12.2, 100.0] | +100.0 pp [-12.2, 100.0] | too small |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | closed_book_strict_zai-org-glm-5-3-flash | known | 36 | -30.6 pp [-47.5, -10.2] | -27.8 pp [-44.6, -8.0] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | closed_book_strict_zai-org-glm-5-3-flash | unknown | 213 | -22.1 pp [-29.7, -14.0] | -14.1 pp [-21.1, -6.8] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | closed_book_strict_zai-org-glm-5-3-flash | not_probed | 1 | +100.0 pp [-12.2, 100.0] | +100.0 pp [-12.2, 100.0] | too small |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | degenerate_sensitivity | including_degenerate | 250 | -22.8 pp [-29.9, -15.3] | -15.6 pp [-22.2, -8.8] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | degenerate_sensitivity | excluding_degenerate | 249 | -22.9 pp [-30.0, -15.4] | -15.7 pp [-22.3, -8.8] |  |
