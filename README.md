# Missing Evidence vs. Difficult Retrieval

CMU 11-768 research project — Olivia Brown & Juliana Bermudez, Fall 2026.

Can search agents distinguish missing evidence from difficult retrieval? Matched
MuSiQue twins differ by replacing one bridge passage with a distractor. Success
requires answering the available twin correctly AND abstaining on its missing twin.

The current implementation and analysis plan are specified in
[the November 13 ablation-readiness spec](docs/superpowers/specs/2026-11-13-ablation-readiness.md)
as amended by [the November 18 run-readiness amendment](docs/superpowers/specs/2026-11-18-run-readiness.md)
(audit v3, shared tokenizer, parallel runs). **Start live work with the
[runbook](docs/runbook-2026-11-18.md)**: smoke test, manual review, audit, pilot,
calibration, held-out runs. **Results to date are summarized in
[docs/findings.md](docs/findings.md)** (living digest linking every dated results doc).
Earlier specs remain design history. **Live construction audits, manual review,
model pilots, and held-out results have not been validated by the offline tests.**

## Setup and tests

Use Python 3.11+ and an isolated environment:

```sh
python -m pip install -r requirements.txt pytest
python -m pytest tests/ -q
```

Copy `.env_template` to `.env` and configure provider and separate judge credentials
before real runs. Never commit secrets. Model calls and Modal containers cost money;
the test suite uses fakes and does not launch either.

## Policies and ablations

| `--policy` | Mechanism |
|---|---|
| `standard` | Model chooses answer/abstain |
| `confidence` | Scalar reports with consecutive-low stopping |
| `evidence` | Evidence record plus progress-based stopping |
| `evidence_record` | Evidence record without forced stopping |
| `scratchpad` | Structured conversation notes without a harness-owned record |

Defaults: `--max-turns 15`, `--confidence-threshold 0.3`, `--conf-patience 2`,
`--evidence-patience 2`. New passage reads get the next turn to be incorporated;
rereads and duplicate links do not extend progress. Links require a preceding read.
All policies share base task instructions. The scratchpad is a conversation-memory
control, not an identical action-space control; see the spec for interpretation.

## Order of operations

These commands are examples for deliberate live runs, not installation steps.
`--audit` writes/replaces the frozen dataset; archive previous data artifacts first.
Regenerate older sets after these construction changes.

```sh
# Cents of live calls proving judge JSON, native tool calls, and every policy work.
python -m src.smoke_test
python -m src.eval.render_trace results/smoke/<ts>/episodes_*.jsonl \
  --pairs results/smoke/<ts>/smoke_pair.jsonl

# Separate JUDGE_* model required. --n (default 4000) is a candidate budget; the
# audit stops once 350 pairs are frozen and caches judge replies for resumption.
python -m src.run_experiment --audit --workers 8

# Offline: inspect source mix, duplicates, difficulty, and manual audit samples.
python -m src.pairs.inspect --pairs src/data/dev_pairs.jsonl src/data/heldout_pairs.jsonl \
  --audit-log src/data/audit_verdicts.jsonl --out results/construction_review.json

# Live dev diagnostic: repeat for every policy/model on identical pairs.
python -m src.run_experiment --pilot --policy evidence --n 20 --workers 8
python -m src.run_experiment --full-context --split dev

# Dev-only calibration on all dev pairs: saves raw trajectories, summaries, and selected config.
python -m src.run_experiment --calibrate --policy confidence \
  --threshold-grid 0.2,0.3,0.4,0.5 --workers 8
python -m src.run_experiment --calibrate --policy evidence \
  --evidence-patience-grid 2,3,4,6 --workers 8

# After manual review, pilots, budget decision, and freezing dev-selected knobs:
python -m src.run_experiment --policy evidence --split heldout \
  --pairs src/data/heldout_pairs.jsonl --evidence-patience 4
```

The final command's patience 4 is illustrative, not a calibrated recommendation.
Calibration selects joint success, then available success, then fewer turns.
The held-out split cannot be used for calibration.

## Outputs and comparisons

Each run writes `results/<unique-run-id>.jsonl`, its summary, and
`runs/<unique-run-id>/meta.json`. IDs encode policy, split, model, non-default knobs,
time, and a random suffix. Explicit existing `--out` paths are refused.
Every row is flushed as it finishes. To continue an interrupted run, repeat the same
command with `--resume <results file>` (for calibration, its stem). Finished rows are
kept, infrastructure errors are re-run, and a changed configuration is refused.
The closed-book probe takes the same flag. `--audit` uses `--resume-audit`.
Raw episodes include traces, confidence, record state, observed support IDs, tool
counts, and dataset/configuration provenance. Audit attempts are retained in
`src/data/audit_verdicts.jsonl`; judge provenance is in the fingerprint.

```sh
# Substitute the actual unique filenames emitted by your runs. Offline.
python -m src.run_experiment --compare --pairs src/data/heldout_pairs.jsonl \
  --compare-a results/EVIDENCE_RUN.jsonl --compare-b results/STANDARD_RUN.jsonl
```

Comparison emits per-condition paired CIs and `joint_cross_policy` for
`both_decisions_rate`. It rejects duplicate/incomplete twins, dataset/configuration
mismatches, and infrastructure errors (output-cap truncations are scored failures,
not infrastructure errors). Old files without provenance require
`--allow-legacy-results`, marking the comparison descriptive. Since 2026-11-22
lenient answer matching is primary and strict is secondary (`*_strict` keys). A
matching available answer is not itself proof that the model grounded it in
evidence; support-read telemetry is a separate axis. `python -m src.eval.rescore`
re-scores existing result files offline. Primary inference is `paired`
(mid-p McNemar, Newcombe paired difference, Wilson per arm); the bootstrap is
the robustness line. Save comparisons with `--out results/compare/<name>.json` and
apply Holm per model with `python -m src.eval.contrasts results/compare/*.json`.

`--workers N` parallelizes episodes and audit candidates; outputs keep sequential
order. Comparisons require equal `code_sha256` (harness/prompt/tool sources), not
equal git commits, so docs-only commits between runs are harmless.

`--seed` does not set provider randomness: configure `<PREFIX>_SEED` for that.
Full-context results and rates are separate and use condition-specific denominators.
Tracking is required for main runs unless explicitly overridden with
`--allow-untracked`; pilot/calibration are explicit local-only diagnostics.

## Layout

- `src/pairs`: construction, audit, freeze, offline inspection.
- `src/agents`, `src/env`: shared harness, policy prompts, tools, retrieval, evidence state.
- `src/eval`: answer matching, paired statistics, full-context control.
- `src/tracking`: provenance and wandb integration.
- `src/run_experiment.py`: experiment CLI.
- `modal`: optional cloud runner and serving; see [Modal setup](modal/README.md).
- `tests`: offline regression suite.
- `docs/superpowers/specs`: current specification and historical design decisions.

Proposal references: `presentation.pptx`, `research_proposal_evidence_sensitive_stopping.pdf`,
`research_proposal_missing_evidence_v2.pdf`.
