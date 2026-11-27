# Missing Evidence vs. Difficult Retrieval

CMU 11-768 research project — Olivia Brown & Juliana Bermudez, Fall 2026.

Can search agents distinguish missing evidence from difficult retrieval? Matched
MuSiQue twins differ by replacing one bridge passage with a distractor. Success
requires answering the available twin correctly AND abstaining on its missing twin.
Question pairs, not episodes, are the sampling unit.

## Documentation

| File | What it holds |
|---|---|
| [docs/METHODS.md](docs/METHODS.md) | The current specification: pair construction, policies, scoring, controls, calibration, statistics, and every accepted decision with its rationale and citations. |
| [docs/RESULTS.md](docs/RESULTS.md) | Findings summary, open next steps, spend, artifact map, and a dated log of every live run, review and fix. |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | Exact commands for every live procedure (smoke, audit, controls, calibration, held-out, extension) and offline analysis. |
| [AGENTS.md](AGENTS.md) | Rules for coding agents working in this repo. |
| [modal/README.md](modal/README.md) | Optional cloud execution on Modal. |
| [docs/course/](docs/course/) | Original proposals and presentation. |

The offline tests do not validate live audits, manual review, model pilots or
held-out results; those are recorded in RESULTS.md.

## Setup and tests

Python 3.11+, in an isolated environment:

```sh
python -m pip install -r requirements.txt pytest
python -m pytest tests/ -q
```

Copy `.env_template` to `.env` and set the provider and separate judge
credentials before real runs. Never commit secrets. Model calls and Modal
containers cost money; the test suite uses fakes and launches neither.

## Policies

| `--policy` | Mechanism |
|---|---|
| `standard` | Model chooses answer/abstain |
| `confidence` | Scalar confidence reports with consecutive-low stopping |
| `evidence` | Evidence record plus progress-based stopping |
| `evidence_record` | Evidence record without forced stopping |
| `scratchpad` | Structured conversation notes without a harness-owned record |

CLI defaults: `--max-turns 15`, `--confidence-threshold 0.3`, `--conf-patience 2`,
`--evidence-patience 2`. The held-out runs use the dev-calibrated values
(evidence patience 6, confidence threshold 0.5); see METHODS.md and RESULTS.md.

## Typical workflow

Every command that calls a model spends money; see RUNBOOK.md for the exact
arguments, costs and prerequisites of each step.

```sh
python -m src.smoke_test                                   # live pre-audit check (cents)
python -m src.run_experiment --audit --workers 8           # build + freeze pairs
python -m src.run_experiment --calibrate --policy evidence --evidence-patience-grid 2,3,4,6
python -m src.run_experiment --policy evidence --split heldout --pairs <frozen heldout> --evidence-patience 6
python -m src.run_experiment --compare --pairs <frozen heldout> --compare-a <A.jsonl> --compare-b <B.jsonl>  # offline
python -m src.eval.contrasts results/compare/*.json        # Holm per model, offline
python -m src.eval.cost results/<run>.jsonl                # spend, offline
```

Each run writes `results/<unique-run-id>.jsonl`, a summary, and
`runs/<unique-run-id>/meta.json`. Interrupted runs continue with `--resume`.

## Layout

- `src/pairs`: construction, audit, freeze, offline inspection.
- `src/agents`, `src/env`: shared harness, policy prompts, tools, retrieval, evidence state.
- `src/eval`: answer matching, paired statistics, controls, analysis, cost, resume.
- `src/tracking`: provenance and wandb integration.
- `src/run_experiment.py`: experiment CLI. `src/smoke_test.py`: live pre-audit check.
- `src/data`: the frozen pair set (`CURRENT_AUDIT` names it).
- `scripts`: one-off helpers referenced from RUNBOOK.md.
- `results`: tracked run artifacts (see the artifact map in RESULTS.md).
- `modal`: optional cloud runner and serving.
- `tests`: offline regression suite.
