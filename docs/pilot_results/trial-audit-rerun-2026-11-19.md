# Trial audit rerun — 16/36 frozen (44.4%), lenient gate-1 + judge hardening

**Date:** 2026-11-19
**Status:** success — projection met (16/36); production-run decision now clear
**Spend:** $0.61 judge calls (142 calls, 297,566 tokens — first run with per-call usage logging)

## What ran

`python -m src.run_experiment --audit --n 36` with the merged gate/judge fixes
(lenient gate-1 matching with gold⊆prediction direction, bidirectional lenient
gate-2 leak detection, normalized quote-support check, gate-1 short-circuit
halting distractor retries, minimal-answer prompts, gate-4 polarity fix,
per-verdict `judge_usage`, `judge_summary.json`). Judge: Kimi K3.1 Pro,
`reasoning_effort=high`, `max_completion_tokens` mode.

## Results (audit_20261119-184320)

| Metric | 2026-11-18 trial (strict) | This run |
|---|---|---|
| Frozen | 11/36 (30.6%) | **16/36 (44.4%)** |
| Judge spend | $0.85 (88 calls) | $0.61 (142 calls) |
| Final gate1/gate2/gate3/gate4 failures | 19 / 3 / 1 / 2 | 12 / 3 / 3 / 2 |

Gate-1 short-circuit verified in the summary: exactly 36 gate-1 calls for 36
candidates (one per pair — no retry burn). Per-verdict usage logged on 159/212
verdicts; the 53 nulls are gate-3/offline verdicts by design, and the 142
non-null usages match `judge_summary.json` exactly.

Answer-mismatch rejections fell 9 → 4: the minimal-answer prompt plus the
normalized quote-support check eliminated verbosity failures. The 12 gate-1
final rejections are 8 `derivable=false` (legitimate underivability) and 4
genuine mismatches. Gate-4's two rejections carry well-reasoned tone
justifications.

## Known issues (documented, deferred)

- **Gate-2 bidirectional over-fire risk (review finding #5).** A generic short
  gold ("Year", "month") can match any judge answer containing it, failing a
  valid `derivable=false` verdict as a leak. Costs yield, not correctness
  (fail-closed). Revisit if gate-2 rejects rise in the production run.
- **Truncated completions undetected (review finding #7).** `finish_reason` is
  never read; a length-truncated response fails closed via JSON parse
  rejection but is indistinguishable from a genuine false verdict and burns a
  candidate. One parse rejection appeared this run. Diagnostic fix only.
- **`gold_leak` is now the largest offline rejector** (9 attempt-level
  occurrences). Validity-protective, but before the 350-pair run, consider
  whether the offline gold-scan threshold (e.g. single-word generic golds)
  can be tuned to avoid discarding otherwise-valid pairs.

## Adaptations

- **2026-11-19:** gate-1/gate-2 answer matching switched strict → lenient
  containment (`answers_match_lenient`); gate-1 restricted to
  gold⊆prediction so under-specified answers fail. Gate-2 stays
  bidirectional (fail-closed).
- **2026-11-19:** quote-support check (`_quote_supported_answer`) now uses the
  same normalization as the answer matcher instead of raw substring — the two
  checks previously disagreed, rejecting pairs that matched gold.
- **2026-11-19:** gate-1 failure short-circuits the distractor-retry loop
  (previously burned gate-2/gate-4 calls on guaranteed rejections).
- **2026-11-19:** GATE1/GATE2 prompts require minimal verbatim answers;
  GATE_4 prompt polarity aligned with the `tone_match` field.
- **2026-11-19:** judge calls now log per-verdict token usage and a run-level
  `judge_summary.json` (model, config, per-gate token breakdown).

## Artifacts

- `src/data/audit_20261119-184320/` — active version (16 dev pairs frozen,
  verdict log with `judge_usage`, `judge_summary.json`, rejected pairs,
  fingerprint)
- Prior versions retained for provenance; `CURRENT_AUDIT` points at
  20261119-184320
