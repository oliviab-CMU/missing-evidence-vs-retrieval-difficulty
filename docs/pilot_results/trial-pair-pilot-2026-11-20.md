# Trial-pair pilot — 2026-11-20

**Status:** complete for the 12 policy runs; full-context control deferred (budget).
**Spend:** $23.52 of the $25 cap (episodes: DeepSeek $11.22, GLM $12.15, smoke
$0.14, judge $0.0129). Per-episode cost ~$0.07–0.13 — ~10× the doc's original
estimate, which is corrected in `execution_docs/trial-pair-pilot.md`.
**Not a result.** 16 trial pairs from `audit_20261119-184320`, n=16 per cell;
nothing here goes in the paper. These numbers are a screen.

## Setup
Main at `b6423cc` (includes the round-trip fix, PR #8), clean tree, cap 15 with
the standard probe at 8, both models, `--workers 8`. Artifacts:
`results/pilot/<policy>_dev_<model>_<ts>_<id>.jsonl` (12 files).

## Headline table (strict scoring)

Success rates by condition; `exh_as_abstain` = `success_rate_exhausted_as_abstain`.

| Policy (cap 15) | DS avail / missing | GLM avail / missing | DS both | GLM both |
|---|---|---|---|---|
| standard | 0.88 / 0.75 | 0.75 / 0.88 | 0.69 | 0.69 |
| confidence | 1.00 / 0.69 | 0.75 / 0.75 | 0.69 | 0.62 |
| evidence | 0.75 / 0.94 | 0.63 / 0.63 | 0.69 | 0.44 |
| evidence_record | 1.00 / 0.81 | 0.81 / 0.69 | 0.81 | 0.56 |
| scratchpad | 1.00 / 0.75 | 0.81 / 0.81 | 0.75 | 0.69 |
| standard (cap 8 probe) | 0.88 / 0.62 | 0.75 / 0.56 | 0.50 | 0.50 |

## Go/no-go criteria (from `model-fit-review-2026-11-17.md`)

1. **No floor or ceiling.** Pass. No cell is 0.0 or 1.0 across both conditions;
   available rates 0.63–1.00, missing 0.56–0.94.
2. **Interventions not inert.** Pass. `relation_engaged_rate` 1.0 (both models,
   both evidence policies); `report_turn_rate` 1.0 (both models). The proposed
   thresholds (≥ 0.5, ≥ 0.8) are met with margin; recommend the team freezes
   them.
3. **Turn cap.** Cap 15 confirmed. At cap 8 the missing-twin success drops
   (DS 0.75→0.62, GLM 0.88→0.56) and the exhausted category appears
   (DS 5, GLM 7 of 16); at cap 15, exhausted is rare (DS 0, GLM 1–4). The
   `both_decisions_rate` vs `exh_as_abstain` gap at cap 8 (0.50 vs 0.81 DS;
   0.50 vs 0.75 GLM) shows the cap, not recognition, decides those episodes.
   At cap 15 the gap is ≤ 0.19 and usually 0.
4. **Scoring rule.** Strict/lenient gap on available twins: DS ≤ 0.06 in four
   of five policies (standard 0.88 vs 0.94), GLM 0.19 in three of five
   (standard/confidence/scratchpad 0.75 vs 0.94). GLM answers with unsupported
   wording (`unsupported_answer` 2–3 per run) more often than it answers
   wrongly. The readiness review's feared ~20% wording penalty is real **only
   for GLM**. Missing twins show no gap (abstain is abstain).

## Findings

1. **Truncation errors, one cause.** All 25 `error` episodes across both models
   are `completion truncated (finish_reason='length')` on both attempts. These
   score as failures under strict scoring but are a harness/model-cap issue,
   not agent behavior. Concentrated in GLM missing twins (up to 12.6 mean turns
   there; `evidence_record` GLM hit 4 exhausted + 1 error). A max-tokens bump
   (retry prompt trims the tool call) or scoring errors as neutral is worth a
   team decision before calibration.
2. **Evidence policy premature refusals.** The evidence policy's forced stop
   fired on available twins (DS 4/16 `premature_refusal`, GLM 4/16) — the
   mechanism works but sometimes fires when the answer was reachable.
   `evidence_record` shows none on DS (forced_abstain_rate 0.0), suggesting the
   record rendering matters. Read traces before trusting the evidence-vs-
   evidence_record contrast.
3. **Model asymmetry on recognition.** GLM abstains on missing twins *better*
   than it answers available ones (standard: 0.88 missing vs 0.75 available),
   with `correct_with_support_read_rate` only 0.31–0.63 — GLM often answers
   without reading the bridge. DS reads support more often (0.75–0.94). GLM is
   recognition-driven; DS is more retrieval-driven. The headline contrast
   (missing-twin deficit) may be model-dependent, which strengthens the case
   for the two-model design.
4. **Cap-8 probe confirms amendment A** with direct data (finding 3 above).

## Trace reading
Not yet done for this pilot (budget stop). The runbook asks for ~5 traces per
policy; recommend doing it offline (free) before the team signs off on
thresholds. `render_trace` commands in `execution_docs/trial-pair-pilot.md`.

## Next
- Team decisions: freeze engagement thresholds (met with margin); truncation
  handling (max-tokens bump vs neutral-error scoring) before calibration;
  scoring rule after reading GLM traces; run the full-context control on a
  fresh budget.
- Production audit can proceed; calibration/held-out wait on the frozen cap
  (15, now data-backed) and the truncation decision.

## Adaptations
- 2026-11-20: pilot cost ran ~10× the original estimate; measured numbers
  replaced the estimate in `trial-pair-pilot.md` same day.
- 2026-11-20: stopped before the full-context control at $23.52 of a $25 cap
  per operator instruction; control deferred, not cancelled.
