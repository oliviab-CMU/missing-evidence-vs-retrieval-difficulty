# Generalization extension: pre-registration, prediction tool, post-hoc check (2026-11-26)

## Purpose

On held-out data the better gate differed by model: evidence for DeepSeek and
confidence for GLM ([heldout-matrix](heldout-matrix-2026-11-26.md)). Two models
cannot separate a general pattern from coincidence. The team (Juliana and
Olivia, 2026-11-26) agreed to test a rule fixed in advance on two models it was
not derived from: GLM-5.3 and gemma-4-31B. The full protocol is the spec
amendment of 2026-11-26 in
[2026-11-18-run-readiness.md](../superpowers/specs/2026-11-18-run-readiness.md).

## Design

- **Rule.** The agent runs under the standard policy on dev. Count its
  missing-twin outcomes. If unsupported answers outnumber turn-cap hits,
  predict that evidence beats confidence. If turn-cap hits outnumber
  unsupported answers, predict that confidence beats evidence. A tie makes no
  prediction.
- **Test.** On held-out, compare evidence (A) against confidence (B) for each
  new model. Lenient joint, mid-p McNemar, α 0.05. Verdicts are confirmed,
  directional, contradicted, null or no_prediction.
- **Tool.** `src/eval/failure_mode.py` has two subcommands:
  - `diagnose` accepts only standard runs and refuses two runs of one model;
  - `verdict` refuses any comparison that isn't A=evidence vs. B=confidence on
    the same model and the same code.

  Tests: `tests/eval/test_failure_mode.py` (25 cases, using fakes).
- **Model checks (2026-11-26).** gemma-4-31B-it and GLM-5.3 each returned a
  proper tool call through the synchronous Sail API, at a fraction of a cent.
  Prices come from docs.sailresearch.com/pricing:

  | Model | Balanced (input / output, $ per M) | ASAP default (input / output) |
  |---|---|---|
  | gemma-4-31B-it | 0.12 / 0.60 | 0.40 / 0.60 |
  | GLM-5.3 | 0.50 / 2.50 | 0.98 / 3.08 |

## Results: post hoc only [measured]

The rule was written *after* these results were seen. They show the rule is
consistent with the data it came from. They are not evidence for it.

| Model | Standard held-out: unsupported vs turn cap | Prediction | Evidence − confidence, lenient [95% CI] | p | Strict |
|---|---|---|---|---|---|
| DeepSeek-V4.1-Flash | 36 vs 8 | evidence | +0.080 [0.039, 0.123] | 1.0e-4 | +0.060, p 0.007 |
| GLM-5.3-Flash | 16 vs 54 | confidence | −0.104 [−0.162, −0.046] | 4.6e-4 | −0.076, p 0.006 |

Outputs:
- `results/compare/*_evidence_vs_confidence.json`
- `results/failure_mode/posthoc_{diagnose,verdict}_heldout_original_models.json`

The post-hoc diagnosis uses the held-out standard runs, because the original
models have no standard run on dev. The new models are diagnosed on dev, so
their prediction never sees the held-out test data.

## Interpretation

So far this only says the rule fits the data it came from. The real test is
Stage A and Stage B on the new models, run with the commands in
[execution_docs/generalization-extension.md](../execution_docs/generalization-extension.md).

## Spend

About $0.0001 for the two tool-use probes. Everything else in this doc was
offline, $0.

## Adaptations

- **2026-11-26: the frozen gate values transfer without recalibration** to the
  new models (patience 6, threshold 0.5). This was chosen so the test is a
  transfer test, and to save time before the Dec 4 deadline. If a gate
  underperforms on a new model, the limitation is reported, not corrected.
- **2026-11-26: models excluded.**
  - Kimi-K3.1-Pro: it was the audit judge, and audit gate 1 kept only pairs
    it could answer.
  - Qwen3.6: flex-tier only.
  - gemma-4-12B: 16k context.
