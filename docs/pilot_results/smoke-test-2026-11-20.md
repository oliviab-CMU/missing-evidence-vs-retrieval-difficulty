# Smoke test — 2026-11-20: every call rejected (401); preflight added

**Status:** resolved. Post-fix re-run passed on both models (below); pilot is unblocked.
**Spend:** $0. Every request was rejected at authentication (0 tokens).

## What ran
`python -m src.smoke_test` (judge + agent) and the second-model run with
`--skip-judge`, on branch `fix/pilot-readiness-2026-11-19`.
Artifacts: `results/smoke/20261120-122113_qwen-qwen3-6-35b-a3b/` and
`results/smoke/20261120-123108_zai-org-glm-5-3-flash/`.

## Results
| Run | Lines | Real findings |
|---|---|---|
| judge + agent (`SAIL_MODEL` = Qwen3.6-35B-A3B) | 17 FAIL, 8 WARN | 1: `401 Invalid API key` for judge and agent |
| agent GLM-5.3-Flash | 15 FAIL, 6 WARN | the same 401 |

Diagnosis (key values never printed):
- `SAIL_API_KEY` and `JUDGE_API_KEY` are the same well-formed 36-character value,
  with no quotes or whitespace, and no shell variable overrides them. A free
  `GET /v1/models` with that key also returned 401 on 2026-11-20, so Sail
  rejects the key itself (revoked, rotated or wrong account). It is not a
  transient error.
- `.env` still set `SAIL_MODEL=Qwen/Qwen3.6-35B-A3B` (0.05/0.40), which cannot
  serve synchronous chat on Sail (`model-selection-2026-11-17.md`). Once the key
  works, this would have failed every episode with a 400.
- Every other line was a knock-on effect of the 401, not a finding: "no native
  tool calls", "intervention inert", "no parallel calls", "set JUDGE_PRICE_IN/OUT"
  (the judge prices *are* set; no call returned usage).

**No model behavior was observed.** The pilot go/no-go and the
evidence-inertness question are still open.

## Fixes
1. `src/smoke_test.py` preflight: one ~16-token request per endpoint before
   anything else. A 401, 403, 404, 400 (tier-restricted model) or connection
   error becomes one FAIL line naming the env var to fix, and the run stops
   before pair building, judge gates or episodes.
2. De-cascading: a policy whose episodes all errored reports only the error,
   once, with a twin count. The judge cost line is omitted when every judge call
   failed.
3. `.env` (local, gitignored): `SAIL_MODEL=deepseek-ai/DeepSeek-V4.1-Flash-1017`,
   prices 0.07/0.22. The key needs a human: a new key from the Sail dashboard.
4. Runbook step 1: the preflight lines are now in the troubleshooting table.

Tests: `tests/test_smoke_test.py` (+8, real `openai` error types, no network).
Suite: 443 passed.

## Adaptations
- 2026-11-20: the smoke test gained a preflight stage, which costs a fraction of
  a cent when the endpoint accepts the request and nothing when it is rejected.

## Re-run with a valid key (same day)
Artifacts: `results/smoke/20261120-124404_deepseek-ai-deepseek-v4-1-flash-1017/`,
`results/smoke/20261120-125605_zai-org-glm-5-3-flash/`. Pair p0000: "When did the
country that Sanath Nandasiri is from leave the British Empire?" (gold February 4,
1948). This is one pair, the first candidate that passed the free gates, so it is
not representative; the results below are mechanics checks, not estimates.
Turn cap 15 (smoke default).

**Spend:** judge $0.0147 (3 gate calls); DeepSeek $0.0104 (10 episodes);
GLM $0.0219 (10 episodes).

| | DeepSeek-V4.1-Flash | GLM-5.3-Flash |
|---|---|---|
| Checklist | 12 OK, 0 FAIL | 7 OK, 1 WARN |
| Judge gates 1/2/4 | all parse; verdicts correct | — |
| Available twins correct (strict) | 5/5, 3–5 turns | 5/5, 3–5 turns |
| Missing twins abstained | 5/5, 5–7 turns | 4/5, 8–12 turns; evidence policy **exhausted at 15** |
| Mean time / tokens in per episode | ≈19 s / 13.6k | ≈35 s / 24.4k |
| Confidence `report_turn_rate` | 5/8 = 0.63 | 1/14 = 0.07 |
| Evidence-record relations recorded | evidence 2/2 episodes; record-only 1/2 | evidence 1/2; record-only 2/2 |

Observations:
1. **Recognition is strong on this pair.** Every abstention names the actual
   missing relation ("no passage states when Sri Lanka (Ceylon) left the British
   Empire"). No answer was wordy, and strict and lenient scoring agree.
2. **GLM evidence/missing loop.** It recorded no relations, so the forced stop
   (which needs unresolved relations) could not fire. From turn 6 to turn 15 it
   repeated the same two queries word for word. The empty record renders as
   "Unresolved evidence: none", which tells the model nothing is missing.
3. **The turn cap binds for GLM.** Its non-exhausted missing twins took 8, 10, 11
   and 12 turns. At cap 8, three of four would have ended `exhausted`. No episode
   read more than 6 of 20 paragraphs, so the near-exhaustive reading that
   motivated cap 8 was not observed (with search k ≤ 5 and no titles in the task
   prompt).
4. **The agent never learns the budget.** The prompt says "before the turn limit"
   but never states the number.
5. **Confidence is under-reported.** GLM made 2 tool calls per turn, both task
   calls, and reported only once, just before abstaining. DeepSeek reported on
   5 of 8 turns. Both are below the proposed 0.8 threshold.
6. **Parametric knowledge is visible.** GLM's queries contained the gold date
   ("Dominion of Ceylon 4 February 1948"), and it still abstained on the missing
   twin. The 200-character search snippets also carry the first-hop fact, so
   `support_read` undercounts grounding from snippets.

## Fixes adopted after the re-run (spec amendment 2026-11-20 A–E)
| Finding | Fix |
|---|---|
| 3. Cap binds for GLM; no exhaustive reading | A: pilot cap 15, probe at 8 |
| 4. Agent never learns the budget | B: task turn states "at most N turns" (all policies) |
| 2. Empty record rendered "Unresolved evidence: none" | C: the empty record asks for note_relation |
| 2. Ten turns of identical queries | D: neutral "identical to an earlier query" note (all policies) |
| 5. Confidence on 1/14 (GLM) and 5/8 (DeepSeek) turns | E: `confidence` argument on every task call; smoke warns below 0.8 |

Tests: +13 (harness 5, tools 4, evidence record 2, trace renderer 1, smoke checks 1).
Suite: 456 passed. **Next:** re-run the smoke test on both models (about $0.05) and
check that GLM's evidence episode notes relations and confidence covers at least
80% of turns.

## Post-fix re-run (same day, main at 8eadc36)

Artifacts: `results/smoke/20261120-173500_deepseek-ai-deepseek-v4-1-flash-1017/`,
`results/smoke/20261120-184422_zai-org-glm-5-3-flash/`. Same pair p0000, cap 15.
Both checklists **0 FAIL, 0 WARN**.

**Spend:** judge $0.0129 (3 gate calls); DeepSeek $0.0121 (10 episodes);
GLM $0.0202 (10 episodes). Total $0.045, at the estimate.

| | DeepSeek-V4.1-Flash | GLM-5.3-Flash |
|---|---|---|
| Checklist | 12 OK, 0 FAIL | 7 OK, 0 FAIL |
| All 5 policies | answer available / abstain missing | answer available / abstain missing |
| Relations noted (evidence policies) | 2 per episode | 2–3 per episode |
| Forced stop fired on missing twin | yes (`evidence`, turn 5) | yes (`evidence`, turn 6) |
| Confidence report rate | **1.00** (7/7 turns) | **1.00** (12/12 turns) |

The A–E fixes are validated:
- **C/D:** GLM's evidence policy records relations (2–3 per episode; 0 pre-fix),
  and the forced abstention fires at turn 6 instead of looping identical queries
  to the cap. No episode ended `exhausted`.
- **E:** confidence reporting is 1.00 on both models (pre-fix: GLM 0.07,
  DeepSeek 0.63), above the proposed 0.8 threshold on every episode.
- **B:** GLM's missing-twin abstentions arrive in 6–14 turns; the longest
  (`evidence_record`, 14 turns) abstained rather than exhausting.

The smoke criteria from the previous section are met. The proposed engagement
thresholds (relations ≥ 0.5, confidence ≥ 0.8) are empirically supported on both
models, pending team sign-off to freeze. The strict/lenient scoring decision
stays open until the trial-pair pilot measures the gap.

### Adaptations
- 2026-11-20 (evening): post-fix re-run passed on both models. `code_sha256`
  matches the A–E fix commit; these runs supersede both earlier same-day runs.
