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

Distinct code_sha256: `5e4d4255bc31`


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
| zai-org/GLM-5.3 | confidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 215 (86.0%, [81.2, 89.8]) | 156 (62.4%, [56.3, 68.2]) |  |
| zai-org/GLM-5.3 | confidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 214 (85.9%, [81.1, 89.7]) | 155 (62.2%, [56.1, 68.0]) |  |
| zai-org/GLM-5.3 | evidence | heldout | all | all | 250 | 216 (86.4%, [81.6, 90.1]) | 162 (64.8%, [58.7, 70.5]) |  |
| zai-org/GLM-5.3 | evidence | heldout | difficulty | hard | 63 | 56 (88.9%, [78.8, 94.5]) | 35 (55.6%, [43.3, 67.2]) |  |
| zai-org/GLM-5.3 | evidence | heldout | difficulty | easy | 187 | 160 (85.6%, [79.8, 89.9]) | 127 (67.9%, [60.9, 74.2]) |  |
| zai-org/GLM-5.3 | evidence | heldout | distractor_source | entity_matched | 226 | 196 (86.7%, [81.7, 90.5]) | 145 (64.2%, [57.7, 70.1]) |  |
| zai-org/GLM-5.3 | evidence | heldout | distractor_source | external_fallback | 24 | 20 (83.3%, [64.1, 93.3]) | 17 (70.8%, [50.8, 85.1]) |  |
| zai-org/GLM-5.3 | evidence | heldout | distractor_rank | rank_0 | 206 | 175 (85.0%, [79.4, 89.2]) | 131 (63.6%, [56.8, 69.9]) |  |
| zai-org/GLM-5.3 | evidence | heldout | distractor_rank | rank_gt_0 | 44 | 41 (93.2%, [81.8, 97.7]) | 31 (70.5%, [55.8, 81.8]) |  |
| zai-org/GLM-5.3 | evidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 216 (86.4%, [81.6, 90.1]) | 162 (64.8%, [58.7, 70.5]) |  |
| zai-org/GLM-5.3 | evidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 215 (86.3%, [81.5, 90.1]) | 161 (64.7%, [58.5, 70.3]) |  |

## E5.2 Paired difference vs standard (policy minus baseline)

**DESCRIPTIVE, not confirmatory; no multiplicity correction.** Newcombe (method 10) 95% interval; no p-values.

| model | split | policy | family | stratum | n | lenient diff [95%] | strict diff [95%] | flag |
|---|---|---|---|---|---|---|---|---|

- Skipped zai-org/GLM-5.3 heldout confidence: no standard run in this group

- Skipped zai-org/GLM-5.3 heldout evidence: no standard run in this group
