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

Distinct code_sha256: `5e4d4255bc31`

- closed-book `results/closed_book/20261124-163350_deepseek-ai-deepseek-v4-1-flash-1017.jsonl`: model deepseek-ai/DeepSeek-V4.1-Flash-1017, 350 rows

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
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | known | 106 | 94 (88.7%, [81.2, 93.4]) | 77 (72.6%, [63.5, 80.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 144 | 105 (72.9%, [65.1, 79.5]) | 81 (56.2%, [48.1, 64.1]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | known | 64 | 55 (85.9%, [75.4, 92.4]) | 54 (84.4%, [73.6, 91.3]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 186 | 144 (77.4%, [70.9, 82.8]) | 104 (55.9%, [48.7, 62.9]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 199 (79.6%, [74.2, 84.1]) | 158 (63.2%, [57.1, 68.9]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | confidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 199 (79.9%, [74.5, 84.4]) | 158 (63.5%, [57.3, 69.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | all | all | 250 | 219 (87.6%, [82.9, 91.1]) | 173 (69.2%, [63.2, 74.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | difficulty | hard | 63 | 57 (90.5%, [80.7, 95.6]) | 37 (58.7%, [46.4, 70.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | difficulty | easy | 187 | 162 (86.6%, [81.0, 90.8]) | 136 (72.7%, [65.9, 78.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | distractor_source | entity_matched | 226 | 198 (87.6%, [82.7, 91.3]) | 157 (69.5%, [63.2, 75.1]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | distractor_source | external_fallback | 24 | 21 (87.5%, [69.0, 95.7]) | 16 (66.7%, [46.7, 82.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | distractor_rank | rank_0 | 206 | 179 (86.9%, [81.6, 90.8]) | 137 (66.5%, [59.8, 72.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | distractor_rank | rank_gt_0 | 44 | 40 (90.9%, [78.8, 96.4]) | 36 (81.8%, [68.0, 90.5]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | known | 106 | 101 (95.3%, [89.4, 98.0]) | 82 (77.4%, [68.5, 84.3]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 144 | 118 (81.9%, [74.9, 87.4]) | 91 (63.2%, [55.1, 70.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | known | 64 | 61 (95.3%, [87.1, 98.4]) | 58 (90.6%, [81.0, 95.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 186 | 158 (84.9%, [79.1, 89.4]) | 115 (61.8%, [54.7, 68.5]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | degenerate_sensitivity | including_degenerate | 250 | 219 (87.6%, [82.9, 91.1]) | 173 (69.2%, [63.2, 74.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 218 (87.6%, [82.9, 91.1]) | 172 (69.1%, [63.1, 74.5]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | all | all | 250 | 210 (84.0%, [78.9, 88.0]) | 166 (66.4%, [60.3, 72.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | difficulty | hard | 63 | 55 (87.3%, [76.9, 93.4]) | 35 (55.6%, [43.3, 67.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | difficulty | easy | 187 | 155 (82.9%, [76.8, 87.6]) | 131 (70.1%, [63.1, 76.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | distractor_source | entity_matched | 226 | 191 (84.5%, [79.2, 88.6]) | 151 (66.8%, [60.4, 72.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | distractor_source | external_fallback | 24 | 19 (79.2%, [59.5, 90.8]) | 15 (62.5%, [42.7, 78.8]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | distractor_rank | rank_0 | 206 | 171 (83.0%, [77.3, 87.5]) | 132 (64.1%, [57.3, 70.3]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | distractor_rank | rank_gt_0 | 44 | 39 (88.6%, [76.0, 95.0]) | 34 (77.3%, [63.0, 87.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | known | 106 | 99 (93.4%, [87.0, 96.8]) | 80 (75.5%, [66.5, 82.7]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 144 | 111 (77.1%, [69.6, 83.2]) | 86 (59.7%, [51.6, 67.4]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | known | 64 | 61 (95.3%, [87.1, 98.4]) | 59 (92.2%, [83.0, 96.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 186 | 149 (80.1%, [73.8, 85.2]) | 107 (57.5%, [50.3, 64.4]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | degenerate_sensitivity | including_degenerate | 250 | 210 (84.0%, [78.9, 88.0]) | 166 (66.4%, [60.3, 72.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | evidence_record | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 209 (83.9%, [78.9, 88.0]) | 165 (66.3%, [60.2, 71.9]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | all | all | 250 | 197 (78.8%, [73.3, 83.4]) | 153 (61.2%, [55.0, 67.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | difficulty | hard | 63 | 53 (84.1%, [73.2, 91.1]) | 35 (55.6%, [43.3, 67.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | difficulty | easy | 187 | 144 (77.0%, [70.5, 82.5]) | 118 (63.1%, [56.0, 69.7]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | distractor_source | entity_matched | 226 | 179 (79.2%, [73.4, 84.0]) | 137 (60.6%, [54.1, 66.8]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | distractor_source | external_fallback | 24 | 18 (75.0%, [55.1, 88.0]) | 16 (66.7%, [46.7, 82.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | distractor_rank | rank_0 | 206 | 163 (79.1%, [73.1, 84.1]) | 122 (59.2%, [52.4, 65.7]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | distractor_rank | rank_gt_0 | 44 | 34 (77.3%, [63.0, 87.2]) | 31 (70.5%, [55.8, 81.8]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | known | 106 | 95 (89.6%, [82.4, 94.1]) | 77 (72.6%, [63.5, 80.2]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 144 | 102 (70.8%, [62.9, 77.6]) | 76 (52.8%, [44.7, 60.8]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | known | 64 | 59 (92.2%, [83.0, 96.6]) | 57 (89.1%, [79.1, 94.6]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 186 | 138 (74.2%, [67.5, 79.9]) | 96 (51.6%, [44.5, 58.7]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | degenerate_sensitivity | including_degenerate | 250 | 197 (78.8%, [73.3, 83.4]) | 153 (61.2%, [55.0, 67.0]) |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | standard | heldout | degenerate_sensitivity | excluding_degenerate | 249 | 197 (79.1%, [73.6, 83.7]) | 153 (61.4%, [55.3, 67.3]) |  |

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
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | known | 106 | -0.9 pp [-8.3, 6.3] | +0.0 pp [-6.7, 6.7] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 144 | +2.1 pp [-4.0, 8.2] | +3.5 pp [-3.1, 10.0] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | known | 64 | -6.2 pp [-16.4, 3.3] | -4.7 pp [-14.2, 4.4] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 186 | +3.2 pp [-2.1, 8.5] | +4.3 pp [-1.3, 9.9] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | degenerate_sensitivity | including_degenerate | 250 | +0.8 pp [-3.7, 5.4] | +2.0 pp [-2.7, 6.7] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | confidence | degenerate_sensitivity | excluding_degenerate | 249 | +0.8 pp [-3.8, 5.4] | +2.0 pp [-2.7, 6.7] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | all | all | 250 | +8.8 pp [4.8, 13.1] | +8.0 pp [3.1, 12.9] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | difficulty | hard | 63 | +6.3 pp [-0.9, 14.8] | +3.2 pp [-7.8, 14.0] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | difficulty | easy | 187 | +9.6 pp [4.6, 14.9] | +9.6 pp [4.1, 15.1] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | distractor_source | entity_matched | 226 | +8.4 pp [4.2, 12.9] | +8.8 pp [3.8, 13.8] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | distractor_source | external_fallback | 24 | +12.5 pp [-3.8, 29.7] | +0.0 pp [-20.6, 20.6] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | distractor_rank | rank_0 | 206 | +7.8 pp [3.3, 12.5] | +7.3 pp [1.8, 12.7] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | distractor_rank | rank_gt_0 | 44 | +13.6 pp [2.4, 26.2] | +11.4 pp [-1.0, 23.8] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | known | 106 | +5.7 pp [0.0, 12.2] | +4.7 pp [-1.7, 11.2] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 144 | +11.1 pp [5.1, 17.2] | +10.4 pp [3.1, 17.5] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | known | 64 | +3.1 pp [-4.7, 11.8] | +1.6 pp [-6.9, 10.3] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 186 | +10.8 pp [5.7, 16.0] | +10.2 pp [4.0, 16.2] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | degenerate_sensitivity | including_degenerate | 250 | +8.8 pp [4.8, 13.1] | +8.0 pp [3.1, 12.9] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence | degenerate_sensitivity | excluding_degenerate | 249 | +8.4 pp [4.4, 12.7] | +7.6 pp [2.7, 12.5] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | all | all | 250 | +5.2 pp [1.4, 9.2] | +5.2 pp [1.0, 9.4] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | difficulty | hard | 63 | +3.2 pp [-4.4, 11.3] | +0.0 pp [-9.1, 9.1] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | difficulty | easy | 187 | +5.9 pp [1.2, 10.7] | +7.0 pp [2.1, 11.8] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | distractor_source | entity_matched | 226 | +5.3 pp [1.4, 9.4] | +6.2 pp [1.9, 10.4] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | distractor_source | external_fallback | 24 | +4.2 pp [-12.6, 21.0] | -4.2 pp [-22.9, 15.0] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | distractor_rank | rank_0 | 206 | +3.9 pp [-0.3, 8.2] | +4.9 pp [0.1, 9.5] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | distractor_rank | rank_gt_0 | 44 | +11.4 pp [0.7, 23.2] | +6.8 pp [-4.1, 17.9] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | known | 106 | +3.8 pp [-2.1, 10.2] | +2.8 pp [-3.1, 8.8] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | closed_book_lenient_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 144 | +6.2 pp [0.9, 11.7] | +6.9 pp [0.8, 12.9] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | known | 64 | +3.1 pp [-4.7, 11.8] | +3.1 pp [-4.6, 11.5] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | closed_book_strict_deepseek-ai-deepseek-v4-1-flash-1017 | unknown | 186 | +5.9 pp [1.3, 10.7] | +5.9 pp [0.6, 11.1] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | degenerate_sensitivity | including_degenerate | 250 | +5.2 pp [1.4, 9.2] | +5.2 pp [1.0, 9.4] |  |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | heldout | evidence_record | degenerate_sensitivity | excluding_degenerate | 249 | +4.8 pp [1.1, 8.7] | +4.8 pp [0.6, 9.0] |  |
