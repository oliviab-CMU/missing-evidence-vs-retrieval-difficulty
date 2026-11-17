# Retrieval-off memorization probe — 2026-11-17

**Purpose:** quantify the parametric-recall (memorization) confound on
MuSiQue available twins before spending on the audit. The subagent difficulty
review (`docs/pilot_results/model-fit-review-2026-11-17.md`) flagged that
MuSiQue answers are short, famous, often-unaliased facts, so a model may
answer correctly without reading any evidence — inflating available-twin
accuracy for *every* policy regardless of the intervention.

**Design:** closed-book single calls (no tools, no pool, no retrieval).
System prompt asks for the short final answer only, or `UNKNOWN`. 30 questions
sampled with a fixed seed from the cached MuSiQue answerable set, identical
across both agent models. Scored with the project's strict matcher
(`src.eval.answer_check.answers_match`, gold + aliases).

**Why 30 / why closed-book:** per the go/no-go framework, this is a screen,
not an estimate; it must cost cents, run once, and be reproducible offline.

## Reproduce

See `docs/execution_docs/retrieval-off-probe.md`.

## Results

| Model | Closed-book correct | Cost |
|---|---|---|
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | **5/30 (17%)** | $0.0033 |
| zai-org/GLM-5.3-Flash | **2/30 (7%)** | $0.0038 |

Raw per-question sample and ids: `retrieval_off_probe_raw.json` (same folder).

**Verdict: the memorization confound is small.** Both models land in the
healthy low range — available-twin success will measure retrieval+reasoning,
not parametric recall, for the vast majority of pairs. The asymmetric rates
(17% vs 7%) also confirm the two models bring genuinely different prior
knowledge, which is desirable for the two-family design. No pairs need to
be dropped or flagged on this evidence alone; the full evaluation's
engagement telemetry (search/read counts per episode) remains the
backstop for any residual memorization (correct answer with no support
reads).

## Interpretation guide (agreed with the difficulty review)

- **High closed-book accuracy (≥ ~50%)** on these pairs is a warning: those
  questions are answerable from parametric memory, and available-twin
  accuracy will not measure retrieval. Options (decision at pilot time):
  prefer hard-stratum pairs for the pilot; report the memorization rate; or
  drop flagged pairs from headline cells.
- **Low (~0–20%)** is the expected healthy case: available-twin success
  measures the retrieval+reasoning pipeline, and the twin contrast stays
  interpretable.
- The probe's own ceiling is noisy: `UNKNOWN` replies count as wrong, and
  strict matching undercounts paraphrase. Both biases *lower* the measured
  memorization rate, so a high number is a strong signal, not an artifact.

## Adaptations

- 2026-11-17: created. Runs before the full-context control per the
  difficulty review's revised order (cheapest screen first).
