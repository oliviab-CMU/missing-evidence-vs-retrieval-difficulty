# Missing Evidence vs. Difficult Retrieval

CMU 11-768 research project (Olivia Brown & Juliana Bermudez, Fall 2026).

**Question:** Can search agents tell missing evidence from difficult retrieval?

**Hypothesis:** An explicit evidence record helps agents stop when evidence is
missing and persist when retrieval is difficult.

## Project documents

- `presentation.pptx` — proposal presentation (Nov 5, 2026)
- `research_proposal_missing_evidence_v2.pdf` — large scoping document
- `research_proposal_evidence_sensitive_stopping.pdf` — scoped-down proposal

## Experiment in one paragraph

We build matched question pairs that differ in exactly one way: in the
*available twin* the bridge passage needed to answer is present in the pool;
in the *missing twin* it is replaced by a distractor. A standard agent, a
confidence-based stopping agent, and an evidence-record agent (each with
search / read / answer / abstain tools) run over both twins. Success requires
both decisions: answer correctly on available twins, abstain on missing
twins. We also measure premature refusal, unsupported answers, exhaustion,
and cost, with a full-context control.

## Design decisions

All collaborative design decisions for the experiment framework are recorded
in [`docs/superpowers/specs/2026-11-09-experiment-framework-design.md`](docs/superpowers/specs/2026-11-09-experiment-framework-design.md).
Key choices: MuSiQue-adapted matched pairs (2-hop primary, bridge-paragraph
swap), entity- and tone-matched distractors with per-pair audit gates, one
agent harness with three stopping policies (the evidence record as structured
environment state, not prompt text), and a full-context control on all dev
pairs plus a held-out sample.

The 2026-11-10 methodological review is addressed in
[`docs/superpowers/specs/2026-11-12-policy-engagement-and-validity-fixes.md`](docs/superpowers/specs/2026-11-12-policy-engagement-and-validity-fixes.md):

- Confidence is reported through a `report_confidence` tool, with
  consecutive-patience stopping.
- Evidence-record patience is progress-based (stall on evidence-record
  progress, not on "no tool calls").
- A separate `JUDGE_*` model runs the audit gates and its answers are
  verified, not just trusted.
- The primary statistic is the cross-policy paired CI, emitted as the
  `cross_policy` results table by `--compare`; the within-condition paired CI
  is kept as descriptive.
- `--pilot` and `--calibrate` scaffold engagement checks and threshold sweeps
  before the data decision.

## Calibration & pilot

Main episode runs print two JSON lines to stdout: the within-condition
paired-CI line first, then the engagement-summary line.

    # engagement check before the data decision (writes results/pilot/)
    python -m src.run_experiment --pilot --policy evidence --n 20

    # confidence threshold sweep (writes results/pilot/calibration_*.json)
    python -m src.run_experiment --calibrate --policy confidence \
        --threshold-grid 0.2,0.3,0.4,0.5 --n 20

    # cross-policy paired CI, the primary statistic (offline; no API calls).
    # Reads the --pairs file (default src/data/dev_pairs.jsonl), which must
    # exist and cover the pair_ids in both results files.
    python -m src.run_experiment --compare \
        --compare-a results/dev_evidence.jsonl \
        --compare-b results/dev_standard.jsonl

## Repository layout

The framework for building the matched pairs and running the policies is being
co-designed. Planned structure:

```
src/
  pairs/          # matched question-pair construction (available / missing twins)
  agents/         # the three policies: standard, confidence-based, evidence-record
  env/            # tools: search, read, answer, abstain
  eval/           # metrics, paired confidence intervals, cross-policy CI, full-context control
  data/           # pilot + held-out pair sets (frozen after data decision)
docs/
  superpowers/specs/   # design docs as they are written
```

## Timeline

| Date | Milestone |
|------|-----------|
| Nov 8 | Pilot |
| Nov 12 | Data decision |
| Nov 19 | Freeze |
| Nov 20–23 | Evaluate |
| Nov 24–30 | Analyze, write, prepare poster |
