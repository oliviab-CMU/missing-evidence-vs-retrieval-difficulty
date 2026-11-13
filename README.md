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
twins. The confidence agent also reports a confidence scalar each turn via
a `report_confidence` tool, and the evidence agent maintains a structured
evidence record (relations, linked passages, unresolved flags) that the
harness re-injects each turn. We also measure premature refusal, unsupported
answers, exhaustion, engagement, turns-to-abstain, and cost, with a
full-context control.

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

Run these in order: `--audit` first (it builds and freezes the pair sets),
then `--pilot`, then the main episode run. `--pilot` reads the frozen
`src/data/dev_pairs.jsonl`, so `--audit` must have produced it.

Main episode runs print two JSON lines to stdout: the within-condition
paired-CI line first, then the engagement-summary line.

Before any episode, the run checks that `--pairs` belongs to `--split` and
matches the frozen sha256 digest for that split (written by `--audit`); a
mismatch exits before spending credits. Default output paths encode policy,
split, model, and non-default params, so runs cannot silently overwrite each
other. If 5 episodes fail in a row (bad key, unloaded model), the run aborts
with a non-zero exit instead of reporting 0% success.

    # engagement check before the data decision (writes results/pilot/)
    python -m src.run_experiment --pilot --policy evidence --n 20

    # confidence threshold sweep (writes results/pilot/calibration_*.json)
    python -m src.run_experiment --calibrate --policy confidence \
        --threshold-grid 0.2,0.3,0.4,0.5 --n 20

    # cross-policy paired CI, the primary statistic (offline; no API calls).
    # Reads the --pairs file (default src/data/dev_pairs.jsonl), which must
    # exist and cover the pair_ids in both results files. Artifact names carry
    # policy, split, model slug, and non-default params: check results/ for the
    # actual filenames of the two runs you are comparing.
    python -m src.run_experiment --compare \
        --compare-a results/evidence_dev_qwen3-5-9b.jsonl \
        --compare-b results/standard_dev_qwen3-5-9b.jsonl

Stopping parameters apply to `--pilot` and main episode runs (defaults in
parentheses; `--calibrate` sweeps the confidence threshold from its own grid
and ignores `--confidence-threshold`):

- `--confidence-threshold` (0.3) — below this, a `report_confidence` report
  counts toward forced abstention
- `--conf-patience` (2) — consecutive sub-threshold reports before the
  confidence policy force-abstains
- `--evidence-patience` (2) — turns without new evidence-record progress
  before the evidence policy force-abstains

Non-default values appear in the wandb run name as variant tags
(`thresh0.5`, `confpat3`, `evpatience3`), so runs differing only in stopping
parameters stay distinguishable.

## Repository layout

```
src/
  pairs/          # matched pair construction: MuSiQue adaptation, distractor
                  #   mining, entity matching, tone matching, audit, freeze
  agents/         # ReAct harness + three policies (standard, confidence,
                  #   evidence-record) + LLM client, judge config, prompts
  env/            # tools: search, read, answer, abstain, report_confidence,
                  #   evidence-record actions; BM25 retrieval; pool state
  eval/           # metrics, paired CIs, cross-policy CI, engagement summary,
                  #   full-context control, reporting
  tracking/       # wandb tracking, run naming/variant tags, dotenv loader
  data/           # dev (100 pairs) + held-out (250 pairs), frozen after audit
  run_experiment.py   # CLI: --audit / episodes / --pilot / --calibrate /
                      #   --compare / --full-context
modal/            # Modal scaffolding: vLLM serving, in-cloud experiment runs
tests/            # mirror tests per module; FakeLLM doubles, no network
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
