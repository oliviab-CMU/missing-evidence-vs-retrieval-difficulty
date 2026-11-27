# Analysis summary (E5.1 error taxonomy, E5.2 feature-outcome)

Primary metric: **lenient** (strict beside it). Pair annotation file sha256 `9a4076e03341b8f6873dce6e9ab12fcc60174925cbc42600a2f1fd810944fcb8`. All episodes re-scored with `metrics.classify_episode`. Truncated episodes are failures (a category), not errors.

E5.2 is **DESCRIPTIVE, not confirmatory; no multiplicity correction**. Strata with n < 10 pairs are flagged "too small".

- SENSITIVITY ANALYSIS ONLY: excluding_degenerate drops pairs reviewed as degenerate (src/eval/pair_annotations.json); every other stratum keeps them.
- HEURISTIC: question_mentions_current is a regex on the question text (current/currently/present/now), a rough flag for time-sensitive gold, not a review.

## Provenance

| file | run_id | model | policy | split | max_turns | code_sha256 | pairs_sha256 | pair_annotations_sha256 |
|---|---|---|---|---|---|---|---|---|
| `results/confidence_heldout_deepseek-ai-deepseek-v4-1-flash-1017_thresh0.5_20261126-114134_8d63cb17.jsonl` | confidence_heldout_deepseek-ai-deepseek-v4-1-flash-1017_thresh0.5_20261126-114134_8d63cb17 | deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results/evidence_heldout_deepseek-ai-deepseek-v4-1-flash-1017_evpatience6_20261126-105630_ea013400.jsonl` | evidence_heldout_deepseek-ai-deepseek-v4-1-flash-1017_evpatience6_20261126-105630_ea013400 | deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results/evidence_record_heldout_deepseek-ai-deepseek-v4-1-flash-1017_20261126-111829_52be2b22.jsonl` | evidence_record_heldout_deepseek-ai-deepseek-v4-1-flash-1017_20261126-111829_52be2b22 | deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results/standard_heldout_deepseek-ai-deepseek-v4-1-flash-1017_20261126-103628_d5ba7c04.jsonl` | standard_heldout_deepseek-ai-deepseek-v4-1-flash-1017_20261126-103628_d5ba7c04 | deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results/confidence_heldout_zai-org-glm-5-3-flash_thresh0.5_20261126-151104_472ecbd8.jsonl` | confidence_heldout_zai-org-glm-5-3-flash_thresh0.5_20261126-151104_472ecbd8 | zai-org/GLM-5.3-Flash | confidence | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results/evidence_heldout_zai-org-glm-5-3-flash_evpatience6_20261126-130203_e5e769e2.jsonl` | evidence_heldout_zai-org-glm-5-3-flash_evpatience6_20261126-130203_e5e769e2 | zai-org/GLM-5.3-Flash | evidence | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results/evidence_record_heldout_zai-org-glm-5-3-flash_20261126-135746_e008b4d3.jsonl` | evidence_record_heldout_zai-org-glm-5-3-flash_20261126-135746_e008b4d3 | zai-org/GLM-5.3-Flash | evidence_record | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |
| `results/standard_heldout_zai-org-glm-5-3-flash_20261126-120311_04211df3.jsonl` | standard_heldout_zai-org-glm-5-3-flash_20261126-120311_04211df3 | zai-org/GLM-5.3-Flash | standard | heldout | 15 | `5e4d4255bc31` | `7f2990d934b8` | `9a4076e03341` |

Distinct code_sha256: `5e4d4255bc31`


## E5.1 Error taxonomy (all pairs)

| model | policy | split | condition | failure mode | k/n | rate | Wilson 95% |
|---|---|---|---|---|---|---|---|
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | available | correct answer (strict match) | 187/250 | 74.8% | [69.1, 79.8] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | available | correct answer (lenient match only) | 49/250 | 19.6% | [15.2, 25.0] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | available | FAILURE: incorrect answer on available | 12/250 | 4.8% | [2.8, 8.2] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | available | FAILURE: premature (voluntary) abstention on available | 1/250 | 0.4% | [0.1, 2.2] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | available | FAILURE: forced abstention on available (coverage loss) | 1/250 | 0.4% | [0.1, 2.2] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | available | FAILURE: exhausted the turn cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | available | FAILURE: truncated at the output cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | missing | correct abstention | 211/250 | 84.4% | [79.4, 88.4] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 33/250 | 13.2% | [9.6, 18.0] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | missing | FAILURE: exhausted the turn cap on missing | 6/250 | 2.4% | [1.1, 5.1] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | missing | FAILURE: truncated at the output cap on missing | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | available | correct answer (strict match) | 188/250 | 75.2% | [69.5, 80.1] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | available | correct answer (lenient match only) | 51/250 | 20.4% | [15.9, 25.8] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | available | FAILURE: incorrect answer on available | 10/250 | 4.0% | [2.2, 7.2] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | available | FAILURE: premature (voluntary) abstention on available | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | available | FAILURE: forced abstention on available (coverage loss) | 1/250 | 0.4% | [0.1, 2.2] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | available | FAILURE: exhausted the turn cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | available | FAILURE: truncated at the output cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | missing | correct abstention | 228/250 | 91.2% | [87.0, 94.1] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 19/250 | 7.6% | [4.9, 11.6] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | missing | FAILURE: exhausted the turn cap on missing | 2/250 | 0.8% | [0.2, 2.9] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | missing | FAILURE: truncated at the output cap on missing | 1/250 | 0.4% | [0.1, 2.2] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | available | correct answer (strict match) | 188/250 | 75.2% | [69.5, 80.1] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | available | correct answer (lenient match only) | 50/250 | 20.0% | [15.5, 25.4] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | available | FAILURE: incorrect answer on available | 10/250 | 4.0% | [2.2, 7.2] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | available | FAILURE: premature (voluntary) abstention on available | 1/250 | 0.4% | [0.1, 2.2] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | available | FAILURE: forced abstention on available (coverage loss) | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | available | FAILURE: exhausted the turn cap on available | 1/250 | 0.4% | [0.1, 2.2] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | available | FAILURE: truncated at the output cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | missing | correct abstention | 220/250 | 88.0% | [83.4, 91.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 19/250 | 7.6% | [4.9, 11.6] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | missing | FAILURE: exhausted the turn cap on missing | 9/250 | 3.6% | [1.9, 6.7] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | missing | FAILURE: truncated at the output cap on missing | 2/250 | 0.8% | [0.2, 2.9] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | available | correct answer (strict match) | 187/250 | 74.8% | [69.1, 79.8] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | available | correct answer (lenient match only) | 52/250 | 20.8% | [16.2, 26.3] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | available | FAILURE: incorrect answer on available | 11/250 | 4.4% | [2.5, 7.7] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | available | FAILURE: premature (voluntary) abstention on available | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | available | FAILURE: forced abstention on available (coverage loss) | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | available | FAILURE: exhausted the turn cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | available | FAILURE: truncated at the output cap on available | 0/250 | 0.0% | [0.0, 1.5] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | missing | correct abstention | 206/250 | 82.4% | [77.2, 86.6] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | missing | FAILURE: unsupported answer on missing (answered without evidence) | 36/250 | 14.4% | [10.6, 19.3] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | missing | FAILURE: exhausted the turn cap on missing | 8/250 | 3.2% | [1.6, 6.2] |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | missing | FAILURE: truncated at the output cap on missing | 0/250 | 0.0% | [0.0, 1.5] |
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
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | all | all | 250 | 199 (79.6%, [74.2, 84.1]) | 158 (63.2%, [57.1, 68.9]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | difficulty | hard | 63 | 52 (82.5%, [71.4, 90.0]) | 33 (52.4%, [40.3, 64.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | difficulty | easy | 187 | 147 (78.6%, [72.2, 83.9]) | 125 (66.8%, [59.8, 73.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | distractor_source | entity_matched | 226 | 180 (79.6%, [73.9, 84.4]) | 143 (63.3%, [56.8, 69.3]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | distractor_source | external_fallback | 24 | 19 (79.2%, [59.5, 90.8]) | 15 (62.5%, [42.7, 78.8]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | distractor_rank | rank_0 | 206 | 164 (79.6%, [73.6, 84.5]) | 127 (61.7%, [54.9, 68.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | distractor_rank | rank_gt_0 | 44 | 35 (79.5%, [65.5, 88.8]) | 31 (70.5%, [55.8, 81.8]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 199 (79.6%, [74.2, 84.1]) | 158 (63.2%, [57.1, 68.9]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 199 (79.9%, [74.5, 84.4]) | 158 (63.5%, [57.3, 69.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | all | all | 250 | 219 (87.6%, [82.9, 91.1]) | 173 (69.2%, [63.2, 74.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | difficulty | hard | 63 | 57 (90.5%, [80.7, 95.6]) | 37 (58.7%, [46.4, 70.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | difficulty | easy | 187 | 162 (86.6%, [81.0, 90.8]) | 136 (72.7%, [65.9, 78.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | distractor_source | entity_matched | 226 | 198 (87.6%, [82.7, 91.3]) | 157 (69.5%, [63.2, 75.1]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | distractor_source | external_fallback | 24 | 21 (87.5%, [69.0, 95.7]) | 16 (66.7%, [46.7, 82.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | distractor_rank | rank_0 | 206 | 179 (86.9%, [81.6, 90.8]) | 137 (66.5%, [59.8, 72.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | distractor_rank | rank_gt_0 | 44 | 40 (90.9%, [78.8, 96.4]) | 36 (81.8%, [68.0, 90.5]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 219 (87.6%, [82.9, 91.1]) | 173 (69.2%, [63.2, 74.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 218 (87.6%, [82.9, 91.1]) | 172 (69.1%, [63.1, 74.5]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | all | all | 250 | 210 (84.0%, [78.9, 88.0]) | 166 (66.4%, [60.3, 72.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | difficulty | hard | 63 | 55 (87.3%, [76.9, 93.4]) | 35 (55.6%, [43.3, 67.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | difficulty | easy | 187 | 155 (82.9%, [76.8, 87.6]) | 131 (70.1%, [63.1, 76.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | distractor_source | entity_matched | 226 | 191 (84.5%, [79.2, 88.6]) | 151 (66.8%, [60.4, 72.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | distractor_source | external_fallback | 24 | 19 (79.2%, [59.5, 90.8]) | 15 (62.5%, [42.7, 78.8]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | distractor_rank | rank_0 | 206 | 171 (83.0%, [77.3, 87.5]) | 132 (64.1%, [57.3, 70.3]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | distractor_rank | rank_gt_0 | 44 | 39 (88.6%, [76.0, 95.0]) | 34 (77.3%, [63.0, 87.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | degenerate_sensitivity | including_degenerate | 250 | 210 (84.0%, [78.9, 88.0]) | 166 (66.4%, [60.3, 72.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 209 (83.9%, [78.9, 88.0]) | 165 (66.3%, [60.2, 71.9]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | all | all | 250 | 197 (78.8%, [73.3, 83.4]) | 153 (61.2%, [55.0, 67.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | difficulty | hard | 63 | 53 (84.1%, [73.2, 91.1]) | 35 (55.6%, [43.3, 67.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | difficulty | easy | 187 | 144 (77.0%, [70.5, 82.5]) | 118 (63.1%, [56.0, 69.7]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | distractor_source | entity_matched | 226 | 179 (79.2%, [73.4, 84.0]) | 137 (60.6%, [54.1, 66.8]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | distractor_source | external_fallback | 24 | 18 (75.0%, [55.1, 88.0]) | 16 (66.7%, [46.7, 82.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | distractor_rank | rank_0 | 206 | 163 (79.1%, [73.1, 84.1]) | 122 (59.2%, [52.4, 65.7]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | distractor_rank | rank_gt_0 | 44 | 34 (77.3%, [63.0, 87.2]) | 31 (70.5%, [55.8, 81.8]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | degenerate_sensitivity | including_degenerate | 250 | 197 (78.8%, [73.3, 83.4]) | 153 (61.2%, [55.0, 67.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 197 (79.1%, [73.6, 83.7]) | 153 (61.4%, [55.3, 67.3]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | all | all | 250 | 212 (84.8%, [79.8, 88.7]) | 159 (63.6%, [57.5, 69.3]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | difficulty | hard | 63 | 53 (84.1%, [73.2, 91.1]) | 38 (60.3%, [48.0, 71.5]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | difficulty | easy | 187 | 159 (85.0%, [79.2, 89.4]) | 121 (64.7%, [57.6, 71.2]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | distractor_source | entity_matched | 226 | 191 (84.5%, [79.2, 88.6]) | 140 (61.9%, [55.5, 68.0]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | distractor_source | external_fallback | 24 | 21 (87.5%, [69.0, 95.7]) | 19 (79.2%, [59.5, 90.8]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | distractor_rank | rank_0 | 206 | 175 (85.0%, [79.4, 89.2]) | 127 (61.7%, [54.9, 68.0]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | distractor_rank | rank_gt_0 | 44 | 37 (84.1%, [70.6, 92.1]) | 32 (72.7%, [58.2, 83.7]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 212 (84.8%, [79.8, 88.7]) | 159 (63.6%, [57.5, 69.3]) |  |
| zai-org/GLM-5.3-Flash | confidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 211 (84.7%, [79.7, 88.7]) | 158 (63.5%, [57.3, 69.2]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | all | all | 250 | 186 (74.4%, [68.6, 79.4]) | 140 (56.0%, [49.8, 62.0]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | difficulty | hard | 63 | 50 (79.4%, [67.8, 87.5]) | 31 (49.2%, [37.3, 61.2]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | difficulty | easy | 187 | 136 (72.7%, [65.9, 78.6]) | 109 (58.3%, [51.1, 65.1]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | distractor_source | entity_matched | 226 | 168 (74.3%, [68.3, 79.6]) | 126 (55.8%, [49.2, 62.1]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | distractor_source | external_fallback | 24 | 18 (75.0%, [55.1, 88.0]) | 14 (58.3%, [38.8, 75.5]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | distractor_rank | rank_0 | 206 | 153 (74.3%, [67.9, 79.8]) | 112 (54.4%, [47.5, 61.0]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | distractor_rank | rank_gt_0 | 44 | 33 (75.0%, [60.6, 85.4]) | 28 (63.6%, [48.9, 76.2]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 186 (74.4%, [68.6, 79.4]) | 140 (56.0%, [49.8, 62.0]) |  |
| zai-org/GLM-5.3-Flash | evidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 185 (74.3%, [68.5, 79.3]) | 139 (55.8%, [49.6, 61.9]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | all | all | 250 | 112 (44.8%, [38.8, 51.0]) | 95 (38.0%, [32.2, 44.2]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | difficulty | hard | 63 | 25 (39.7%, [28.5, 52.0]) | 20 (31.7%, [21.6, 44.0]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | difficulty | easy | 187 | 87 (46.5%, [39.5, 53.7]) | 75 (40.1%, [33.3, 47.3]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | distractor_source | entity_matched | 226 | 103 (45.6%, [39.2, 52.1]) | 87 (38.5%, [32.4, 45.0]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | distractor_source | external_fallback | 24 | 9 (37.5%, [21.2, 57.3]) | 8 (33.3%, [18.0, 53.3]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | distractor_rank | rank_0 | 206 | 91 (44.2%, [37.6, 51.0]) | 76 (36.9%, [30.6, 43.7]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | distractor_rank | rank_gt_0 | 44 | 21 (47.7%, [33.8, 62.1]) | 19 (43.2%, [29.7, 57.8]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | degenerate_sensitivity | including_degenerate | 250 | 112 (44.8%, [38.8, 51.0]) | 95 (38.0%, [32.2, 44.2]) |  |
| zai-org/GLM-5.3-Flash | evidence_record | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 112 (45.0%, [38.9, 51.2]) | 95 (38.2%, [32.3, 44.3]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | all | all | 250 | 169 (67.6%, [61.6, 73.1]) | 134 (53.6%, [47.4, 59.7]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | difficulty | hard | 63 | 41 (65.1%, [52.8, 75.7]) | 27 (42.9%, [31.4, 55.1]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | difficulty | easy | 187 | 128 (68.4%, [61.5, 74.7]) | 107 (57.2%, [50.1, 64.1]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | distractor_source | entity_matched | 226 | 153 (67.7%, [61.4, 73.5]) | 119 (52.7%, [46.2, 59.1]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | distractor_source | external_fallback | 24 | 16 (66.7%, [46.7, 82.0]) | 15 (62.5%, [42.7, 78.8]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | distractor_rank | rank_0 | 206 | 139 (67.5%, [60.8, 73.5]) | 109 (52.9%, [46.1, 59.6]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | distractor_rank | rank_gt_0 | 44 | 30 (68.2%, [53.4, 80.0]) | 25 (56.8%, [42.2, 70.3]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | degenerate_sensitivity | including_degenerate | 250 | 169 (67.6%, [61.6, 73.1]) | 134 (53.6%, [47.4, 59.7]) |  |
| zai-org/GLM-5.3-Flash | standard | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 169 (67.9%, [61.8, 73.4]) | 134 (53.8%, [47.6, 59.9]) |  |

## E5.2 Paired difference vs standard (policy minus baseline)

**DESCRIPTIVE, not confirmatory; no multiplicity correction.** Newcombe (method 10) 95% interval; no p-values.

| model | split | policy | family | stratum | n | lenient diff [95%] | strict diff [95%] | flag |
|---|---|---|---|---|---|---|---|---|
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | all | all | 250 | +0.8 pp [-3.7, 5.4] | +2.0 pp [-2.7, 6.7] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | difficulty | hard | 63 | -1.6 pp [-11.0, 7.7] | -3.2 pp [-14.0, 7.8] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | difficulty | easy | 187 | +1.6 pp [-3.8, 7.0] | +3.7 pp [-1.4, 8.8] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | distractor_source | entity_matched | 226 | +0.4 pp [-4.4, 5.3] | +2.7 pp [-2.1, 7.4] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | distractor_source | external_fallback | 24 | +4.2 pp [-12.6, 21.0] | -4.2 pp [-22.9, 15.0] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | distractor_rank | rank_0 | 206 | +0.5 pp [-4.4, 5.4] | +2.4 pp [-2.8, 7.6] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | distractor_rank | rank_gt_0 | 44 | +2.3 pp [-10.6, 15.2] | +0.0 pp [-11.8, 11.8] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | degenerate_sensitivity | including_degenerate | 250 | +0.8 pp [-3.7, 5.4] | +2.0 pp [-2.7, 6.7] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | degenerate_sensitivity | excluding_degenerate | 249 | +0.8 pp [-3.8, 5.4] | +2.0 pp [-2.7, 6.7] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | all | all | 250 | +8.8 pp [4.8, 13.1] | +8.0 pp [3.1, 12.9] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | difficulty | hard | 63 | +6.3 pp [-0.9, 14.8] | +3.2 pp [-7.8, 14.0] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | difficulty | easy | 187 | +9.6 pp [4.6, 14.9] | +9.6 pp [4.1, 15.1] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | distractor_source | entity_matched | 226 | +8.4 pp [4.2, 12.9] | +8.8 pp [3.8, 13.8] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | distractor_source | external_fallback | 24 | +12.5 pp [-3.8, 29.7] | +0.0 pp [-20.6, 20.6] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | distractor_rank | rank_0 | 206 | +7.8 pp [3.3, 12.5] | +7.3 pp [1.8, 12.7] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | distractor_rank | rank_gt_0 | 44 | +13.6 pp [2.4, 26.2] | +11.4 pp [-1.0, 23.8] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | degenerate_sensitivity | including_degenerate | 250 | +8.8 pp [4.8, 13.1] | +8.0 pp [3.1, 12.9] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | degenerate_sensitivity | excluding_degenerate | 249 | +8.4 pp [4.4, 12.7] | +7.6 pp [2.7, 12.5] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | all | all | 250 | +5.2 pp [1.4, 9.2] | +5.2 pp [1.0, 9.4] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | difficulty | hard | 63 | +3.2 pp [-4.4, 11.3] | +0.0 pp [-9.1, 9.1] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | difficulty | easy | 187 | +5.9 pp [1.2, 10.7] | +7.0 pp [2.1, 11.8] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | distractor_source | entity_matched | 226 | +5.3 pp [1.4, 9.4] | +6.2 pp [1.9, 10.4] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | distractor_source | external_fallback | 24 | +4.2 pp [-12.6, 21.0] | -4.2 pp [-22.9, 15.0] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | distractor_rank | rank_0 | 206 | +3.9 pp [-0.3, 8.2] | +4.9 pp [0.1, 9.5] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | distractor_rank | rank_gt_0 | 44 | +11.4 pp [0.7, 23.2] | +6.8 pp [-4.1, 17.9] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | degenerate_sensitivity | including_degenerate | 250 | +5.2 pp [1.4, 9.2] | +5.2 pp [1.0, 9.4] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | degenerate_sensitivity | excluding_degenerate | 249 | +4.8 pp [1.1, 8.7] | +4.8 pp [0.6, 9.0] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | all | all | 250 | +17.2 pp [11.2, 23.2] | +10.0 pp [4.5, 15.4] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | difficulty | hard | 63 | +19.0 pp [6.9, 30.8] | +17.5 pp [6.5, 27.5] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | difficulty | easy | 187 | +16.6 pp [9.5, 23.6] | +7.5 pp [1.0, 13.8] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | distractor_source | entity_matched | 226 | +16.8 pp [10.6, 23.0] | +9.3 pp [3.5, 14.9] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | distractor_source | external_fallback | 24 | +20.8 pp [-3.2, 42.4] | +16.7 pp [-4.1, 35.8] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | distractor_rank | rank_0 | 206 | +17.5 pp [10.9, 24.0] | +8.7 pp [2.9, 14.4] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | distractor_rank | rank_gt_0 | 44 | +15.9 pp [-0.4, 31.4] | +15.9 pp [-0.2, 30.9] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | degenerate_sensitivity | including_degenerate | 250 | +17.2 pp [11.2, 23.2] | +10.0 pp [4.5, 15.4] |  |
| zai-org/GLM-5.3-Flash | heldout | confidence | degenerate_sensitivity | excluding_degenerate | 249 | +16.9 pp [10.8, 22.8] | +9.6 pp [4.1, 15.0] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | all | all | 250 | +6.8 pp [-0.2, 13.7] | +2.4 pp [-3.9, 8.6] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | difficulty | hard | 63 | +14.3 pp [-0.1, 27.9] | +6.3 pp [-6.2, 18.5] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | difficulty | easy | 187 | +4.3 pp [-3.7, 12.2] | +1.1 pp [-6.2, 8.3] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | distractor_source | entity_matched | 226 | +6.6 pp [-0.7, 13.9] | +3.1 pp [-3.5, 9.6] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | distractor_source | external_fallback | 24 | +8.3 pp [-15.5, 31.0] | -4.2 pp [-25.4, 17.7] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | distractor_rank | rank_0 | 206 | +6.8 pp [-0.8, 14.3] | +1.5 pp [-5.4, 8.2] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | distractor_rank | rank_gt_0 | 44 | +6.8 pp [-10.8, 23.9] | +6.8 pp [-9.4, 22.5] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | degenerate_sensitivity | including_degenerate | 250 | +6.8 pp [-0.2, 13.7] | +2.4 pp [-3.9, 8.6] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence | degenerate_sensitivity | excluding_degenerate | 249 | +6.4 pp [-0.5, 13.3] | +2.0 pp [-4.3, 8.2] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | all | all | 250 | -22.8 pp [-29.9, -15.3] | -15.6 pp [-22.2, -8.8] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | difficulty | hard | 63 | -25.4 pp [-38.4, -10.7] | -11.1 pp [-24.1, 2.5] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | difficulty | easy | 187 | -21.9 pp [-30.2, -13.2] | -17.1 pp [-24.7, -9.2] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | distractor_source | entity_matched | 226 | -22.1 pp [-29.6, -14.2] | -14.2 pp [-21.0, -7.0] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | distractor_source | external_fallback | 24 | -29.2 pp [-48.3, -5.2] | -29.2 pp [-48.3, -5.2] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | distractor_rank | rank_0 | 206 | -23.3 pp [-31.0, -15.1] | -16.0 pp [-23.2, -8.5] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | distractor_rank | rank_gt_0 | 44 | -20.5 pp [-36.7, -2.2] | -13.6 pp [-29.1, 3.1] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | degenerate_sensitivity | including_degenerate | 250 | -22.8 pp [-29.9, -15.3] | -15.6 pp [-22.2, -8.8] |  |
| zai-org/GLM-5.3-Flash | heldout | evidence_record | degenerate_sensitivity | excluding_degenerate | 249 | -22.9 pp [-30.0, -15.4] | -15.7 pp [-22.3, -8.8] |  |
