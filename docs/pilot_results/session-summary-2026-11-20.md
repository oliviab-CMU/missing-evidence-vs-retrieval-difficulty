# Session summary — 2026-11-20 (smoke re-run → trial-pair pilot)

**Purpose:** one file with everything from today's session, for the teammate
who could not run it locally. Detailed results live in the linked docs; the
raw episode files are committed under `results/`.

## What happened, in order

1. **Pulled the merged pilot-readiness PR** (#7, `8eadc36`): A–E fixes, smoke
   preflight, 456 tests.
2. **Smoke re-run on both models** (post-fix): **passed, 0 FAIL, 0 WARN.**
   - DeepSeek: 12 OK; all 5 policies answer available / abstain missing.
   - GLM: 7 OK; same. The pre-fix pathologies are gone: GLM now notes
     relations (2–3 per episode, was 0), the forced stop fires at turn 6
     (was: identical-query loop to the cap), confidence report rate is
     **1.00 on both models** (was GLM 0.07 / DS 0.63).
   - Spend $0.015. Results: `smoke-test-2026-11-20.md`.
3. **First pilot attempt failed for a real reason (bug found and fixed).**
   All 6 runs were rejected by the frozen-set fingerprint guard: the trial
   pair file (`audit_20261119-184320`, copied from the audit machine) is
   sound, but `to_jsonl` re-serialized pre-`hard` records with an explicit
   `hard: null`, shifting `pairs_digest`. Any teammate re-running a pre-`hard`
   frozen set would hit the same wall.
   - **Fix:** `to_jsonl` omits `hard` when `None` (byte-identical to what the
     audit froze); `hard: true/false` still emitted. Regression-tested
     (round-trip, `hard=False` emission guard), reviewed by a subagent
     (no blocking issues), merged as **PR #8** at `b6423cc`. Suite: 460 passed.
4. **Trial-pair pilot ran clean** on the fixed main: 12 runs (5 policies ×
   cap 15 + standard probe at cap 8, both models), 384 episodes.
   Results: `trial-pair-pilot-2026-11-20.md`. **All go/no-go gates pass.**
5. **Cost doc corrected** *(itself corrected 2026-11-21; see Spend accounting)*:
   this said the pilot's $1.5–2.5 estimate ran ~10× low, at $0.07–0.13 per
   episode. The real figure is about $0.0025 per episode and $0.04–0.12 per run;
   the estimate was right.

## Pilot headline (strict scoring, 16 trial pairs — a screen, not a result)

| Policy (cap 15) | DeepSeek avail / missing | GLM avail / missing |
|---|---|---|
| standard | 0.88 / 0.75 | 0.75 / 0.88 |
| confidence | 1.00 / 0.69 | 0.75 / 0.75 |
| evidence | 0.75 / 0.94 | 0.63 / 0.63 |
| evidence_record | 1.00 / 0.81 | 0.81 / 0.69 |
| scratchpad | 1.00 / 0.75 | 0.81 / 0.81 |
| standard (cap 8 probe) | 0.88 / 0.62 | 0.75 / 0.56 |

**Gates:** no floor/ceiling (no cell 0.0 or 1.0); interventions not inert
(`relation_engaged_rate` 1.0, `report_turn_rate` 1.0, both above the proposed
0.5 / 0.8 thresholds); **cap 15 confirmed** — at cap 8 the exhausted category
appears (DS 5/16, GLM 7/16) and missing-twin success drops; strict/lenient
gap is real **only for GLM** (~19%, wording), DeepSeek ≤ 6%.

**Team decisions before calibration:**
1. Freeze engagement thresholds (0.5 relations / 0.8 reports) — met with margin.
2. Truncation errors: all 25 error episodes are `finish_reason='length'`
   (output cap, concentrated in GLM's long missing twins). Bump max tokens,
   or score errors neutral, before calibration.
3. Evidence-policy forced stops fire prematurely on available twins (~4/16
   both models); `evidence_record` shows none on DeepSeek. Read traces first.
4. Scoring rule (strict vs lenient) after reading GLM traces.

## Spend accounting (of a $25 cap) — corrected 2026-11-21

| Item | Cost (corrected) | Originally reported |
|---|---|---|
| Smoke re-runs + judge gates | $0.15 (as reported) | $0.15 |
| DeepSeek pilot arm (6 runs) | **$0.46** | $11.22 |
| GLM pilot arm (6 runs) | **$0.49** | $12.15 |
| **Total** | **≈ $1.10** | $23.52 |

The original figures summed each row's `total_cost_usd`, which is the client's
running total, so early episodes were counted once per later row (about 25×
overstatement). Recompute with `python -m src.eval.cost results/pilot/*.jsonl`.
The full-context control was deferred to stay under the cap, but at real prices
it costs well under $1 (estimated), so nothing blocks running it now
(`execution_docs/trial-pair-pilot.md` step 3).

## Commit map (all on main)
- `6db6730` — smoke re-run recorded; readiness + pilot prereqs annotated
- `b6423cc` — merge PR #8: pre-`hard` pairs round-trip to their frozen digest
- `10db76a` — pilot cost doc corrected to measured numbers
- `c9cb681` — trial-pair pilot results doc
- (this commit) — session summary + `results/` ungitignored

## Where the raw data lives (now committed)
- `results/pilot/*.jsonl` — 12 pilot runs, one file per policy × model × cap;
  per-episode records with trace, cost, engagement. Readable via
  `python -m src.eval.render_trace <file> --pairs src/data/audit_20261119-184320/dev_pairs.jsonl`.
- `results/smoke/<ts>_<model>/` — both post-fix smoke runs (episodes, judge
  verdicts, the smoke pair).
- Note: `src/data/audit_20261119-184320/` (the trial pair set itself) stays
  gitignored by design (frozen pair data, shared out of band); its
  `pairs_sha256` is `75b437d8…` if you need to verify your copy.

## Next steps
1. Production audit (`runbook` step 3) — unaffected by today; can run anytime.
2. Team sign-off on the three pending decisions above.
3. Full-context control (not budget-limited after the 2026-11-21 cost correction).
4. Trace reading (~5 per policy, free) before freezing thresholds.
