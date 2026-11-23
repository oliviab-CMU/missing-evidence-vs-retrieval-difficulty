# Production audit: 350 pairs frozen (88 hard), with a judge-truncation selection effect (2026-11-22)

**Status:** complete. The frozen set is `src/data/audit_20261122-035722` (active in
`src/data/CURRENT_AUDIT`). **Decision:** keep this set and report the truncation
effect as a limitation. See *Decision* below; accepted by jbermud2 on 2026-11-22,
pending teammate sign-off.
**Spend:** about **$28** of Kimi judge calls over two runs (reconstructed; see *Spend*).
**Reproduction:** [execution_docs/production-audit.md](../execution_docs/production-audit.md).

Every number below was computed offline from the audit artifacts
(`audit_verdicts.jsonl`, `pairs_fingerprint.json`, the frozen pair files) and
`python -m src.pairs.inspect`. No API calls were made. Facts that only the session
notes record, and not the artifacts, are marked *(session notes)*.

## Purpose

Run step 3 of the runbook. The goal was to build the frozen dev (100) and
held-out (250) pair sets under audit contract v3, with the hard-pair quota (87)
stratified across the two splits. These pairs feed calibration (dev) and every
reported result (held-out).

## Design

- `python -m src.run_experiment --audit` with `--n` at its default of 4,000
  candidates. Gates run cheapest-first: offline gate 3 (distractor retrievable
  in the BM25 top 5), then judge gates 1 (available twin answerable), 2 (missing
  twin unanswerable) and 4 (tone match). A failed gate stops the candidate.
  Before a candidate is rejected, up to 3 distractor attempts are made; the
  gate-1 verdict is reused across them.
- Judge: `moonshotai/Kimi-K3.1-Pro` via Sail, temperature unset. Neither
  `JUDGE_MAX_TOKENS` nor `JUDGE_REASONING_EFFORT` was set, so **max_tokens was the
  1024 default** (recorded in the fingerprint). The effort setting is not
  recorded. It was absent from `.env`, so it was presumably the provider
  default (*assumed*).
- The run stops early once both the size targets and the hard quota are met
  (`stopped_early: true`).

### Timeline

1. **First run** *(session notes)*. Started 2026-11-21 at 22:57 ET. An external
   spend watcher (not part of the repo) stopped it at about 01:59 on 2026-11-22
   at **$25.09**. By then it had processed 1,632 candidates, 794 had passed the
   gates, and 78 of the 87 required hard pairs were in.
2. **Resumed** with `--resume-audit` (`resumed: true`). The progress log replayed
   finished candidates at no cost. The run processed 208 more candidates and
   froze on reaching the hard quota. New judge spend was $3.15
   (`audit_cost_usd`); the judge cache served 77 hits and 394 misses.
3. The resumed run kept the same judge configuration (1024 tokens). As a
   result, one judge configuration produced the whole set, and the fingerprint
   records a single judge block.

## Results

### Funnel

| Stage | Count |
|---|---|
| Candidates built | 4,000 |
| Candidates processed (unique) | 1,840 (2,874 attempts: 1,261 needed one attempt, 124 two, 455 three) |
| Passed all gates | 902 (**49.0%** yield) |
| Frozen | 350: dev 100 (25 hard), held-out 250 (63 hard); `undersized: false` |
| Passed but not frozen | 552 (surplus easy pairs) |
| Rejected | 938 |

Rejections by the gate that failed on the final attempt:

| Gate | Rejected | of which truncation (`llm_truncated`) |
|---|---|---|
| 1 (available twin answerable) | 523 | 237 |
| 3 (distractor retrievable) | 293 | n/a (offline gate) |
| 4 (tone match) | 84 | 3 |
| 2 (missing twin unanswerable) | 38 | 23 |
| **Total** | **938** | **263 (28% of all rejections)** |

### The hard quota drove most of the cost

- Hard candidates passed the gates at **33.3%** (88/264). Easy candidates
  passed at **51.6%** (814/1,576). This repeats the census skew
  (27% vs 52%, `judge-validity-census-2026-11-19.md`).
- The 350-pair target was reached at **candidate #729**. The 87th hard pair
  came at **candidate #1,837**. That means about 60% of processed candidates,
  and so roughly 60% of judge spend (*estimated*: cost per candidate is roughly
  flat), went only to filling the hard quota.

### Judge truncation and its selection effect

- 353 verdicts were truncated at the 1024-token cap. By gate: 237 for gate 1,
  86 for gate 2, 30 for gate 4. They fail closed with reason `llm_truncated`.
- At gate 1, **20.3%** of hard candidates were truncated (41/202). The rate for
  easy candidates was **14.5%** (196/1,348).
- The candidates rejected for truncation are 17.1% hard. Passed candidates are
  9.8% hard, and genuine gate-1 rejections are 14.0% hard.
- Where the judge did finish, its answer length did not differ by difficulty:
  the median was 487 completion tokens for hard and 490 for easy (90th
  percentile 855 vs 861).
- **Every frozen pair has complete, parsed, passing verdicts on all four gates
  for the attempt that was frozen.** This was checked for 350/350. Twelve
  frozen pairs had a truncation on an *earlier* distractor attempt and passed
  on a later one.
- The judge cache stored the truncation marker as an ordinary reply, and its
  key (model + prompts) does not include `max_tokens`
  (`src/pairs/judge_cache.py`). A re-run with a larger budget would therefore
  replay the 353 truncations instead of re-judging them.

### Construction composition (E2.2 observational report)

| | entity_matched | external_fallback |
|---|---|---|
| Frozen pairs | 314 (89.7%) | 36 (10.3%) |
| Of which hard | 75 (24%) | 13 (36%) |

- All pairs are 2-hop. No MuSiQue ID appears twice, and no question appears in
  both dev and held-out.
- Distractor BM25 rank for the bridge query: rank 0 in 282/350 (80.6%), rank 1
  in 56, and ranks 2–4 in 12.
- 293 frozen pairs passed on their first distractor attempt; 57 needed a swap.
- 416 pool paragraphs appear in both splits. 39 of them are *supporting*
  paragraphs, and 48 held-out pairs share a supporting paragraph with dev.
  MuSiQue reuses paragraphs across questions, so this is expected.

### Provenance gaps found

- The judge block in `pairs_fingerprint.json` omits `reasoning_effort` and
  `use_max_completion_tokens`.
- `judge_summary.json` covers only the resumed run's 471 calls, and it has
  `model: null, config: {}`.
- The progress log is deleted on success. The first run's timeline therefore
  survives only in session notes, which is why this doc records it.

## Interpretation

1. **The frozen set is valid; the truncation effect is about representativeness.**
   Truncation can only cause false *rejections*, and every accepted pair carries
   complete verdicts. What it changes is *which* candidates were eligible:
   - Hard candidates were truncated about 1.4× as often as easy ones.
   - So the hard stratum under-represents pairs whose gate-1 judgment needed
     more than 1024 tokens of reasoning. Those are plausibly the more convoluted
     chains (*assumed*: no direct measure).
   - Held-out hard-stratum results should be read as results on
     "hard pairs the judge could resolve concisely".
2. **Hard pairs are scarce and expensive.** At a third of the easy pass rate,
   with gate 3 rejecting hard candidates most often (21.2% of gate-3 rejections
   are hard), any larger hard stratum would need several thousand more
   candidates. This is itself a finding: retrieval-hard pairs are the ones
   construction is least able to validate.
3. **The external-fallback stratum is too small for a source comparison.**
   36 pairs (13 hard) cannot support the E2.2 contrast. Following the ablation
   plan, a forced-fallback arm would be needed. That arm is Strengthening, not
   part of the minimal publishable set.
4. **Yield came in below projection.** It was 49.0%, against the 55–58%
   projected by the census. The truncation rejections (263) account for the
   gap: without them, yield would be roughly 902/(1,840 − 263) ≈ 57%. This is an
   upper bound that assumes every truncated candidate would have passed, which
   overstates it.
5. **Calibration on dev is not tuning on held-out items.** Shared supporting
   paragraphs (48 held-out pairs) are a weak overlap. Calibration selects one
   scalar per policy, not item-level behavior. Still, report it.

## Decision: keep the frozen set (recommended, 2026-11-22)

**Keep `audit_20261122-035722` as the frozen set. Do not re-audit. Fix the
judge pipeline before any future audit. Report the truncation selection with
the numbers above.** Reasons:

1. **The accepted pairs are not compromised.** Truncation fails closed, and all
   350 frozen pairs passed all four gates with complete verdicts. The defect
   could only exclude pairs, never admit a bad one.
2. **Every target is met:** 100/250 pairs, 88 hard against a quota of 87, no
   shortfall, and the split is stratified.
3. **The bias is small, measurable and reportable:** 20.3% vs 14.5% truncation
   at gate 1. The paper already reports the hard stratum separately, so the
   limitation attaches to a clearly labelled subset.
4. **A re-audit is poor value at this point in the course.** It would cost
   about $25–30 more (*estimated* from this run) and about a day. It would
   produce a new dataset version that needs a fresh 30-pair manual audit. The
   posters are due Dec 1/3, and calibration and held-out runs have not started.
   Nothing downstream depends on the set yet, so if the set were ever to
   change, now would be the time. The bias does not justify the change.
5. **A cheaper check exists if a reviewer asks for one.** Fix the cache, then
   re-judge only the 263 truncation-rejected candidates at a 4096-token cap,
   and compare their hard share and pass rate with the frozen set. The cost is
   *estimated* at about $5–8, and the frozen set would not change. Not
   recommended now.

**Follow-ups (code, separate branch with regression tests; no live runs):**

- Do not cache replies equal to `TRUNCATION_MARKER`.
- Include `max_tokens` and `reasoning_effort` in the judge-cache key and in the
  fingerprint judge block.
- Pass the judge config into `judge_summary.json`, and keep a run-level summary
  across a resume.
- In the runbook's audit step, set `JUDGE_MAX_TOKENS` (and the effort setting
  the postmortem chose) explicitly.

## Spend

| Item | Cost | Source |
|---|---|---|
| First run | $25.09 | session notes (spend watcher) |
| Resumed run, new calls | $3.15 | `pairs_fingerprint.json` `audit_cost_usd` |
| **Total** | **≈ $28.2** | |

- Reconstructed independently from per-verdict `judge_usage` at $1.20/$8.00
  per 1M tokens: **$24.30** (8.55M input, 1.76M output, 4,009 calls, gate-1
  replays de-duplicated).
- The ~$3.9 gap is consistent with the first call of each of the 353
  truncations, which the client retries once and whose usage the verdict does
  not record (353 × ~$0.011; *estimated*).
- Truncated calls alone cost about $3.9 recorded, so about $8 including their
  retries (*estimated*).

## Adaptations

- **2026-11-22.** The audit ran with the 1024-token judge default instead of the
  2048/high-effort configuration chosen in
  `trial-audit-postmortem-2026-11-17.md`. `.env_template` sets both, but the
  `.env` used for the run lacked those lines, and the runbook's audit step did
  not mention them. Kept as-is per the decision above; the runbook fix and
  start-of-audit config warning are in PR #12. Copy the `JUDGE_*` lines from
  `.env_template` into `.env` before any future audit.
- **2026-11-22.** The run was stopped by spend and resumed with
  `--resume-audit` under the same judge configuration, deliberately unchanged
  so the frozen set has one configuration.
- **2026-11-22.** The offline construction review was written to
  `src/data/audit_20261122-035722/construction_review.json` (gitignored like
  the pairs, because it contains pair text) rather than
  `results/construction_review.json`.
