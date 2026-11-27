# Held-out comparisons, Holm, analysis, trace tally, spend (offline)

This doc reproduces every number in
[pilot_results/heldout-matrix-2026-11-26.md](../pilot_results/heldout-matrix-2026-11-26.md).

- **Cost:** $0. Nothing here calls a model or the network.
- **Runtime:** under a minute.
- **Prerequisites:** the nine held-out result files from PR #34 under
  `results/`, the frozen pairs, and the Nov 24 closed-book reruns.

Every tool refuses an `--out` that already exists. To regenerate, write to a new
path. Never edit the outputs by hand.

```sh
source .venv/bin/activate
P=src/data/audit_20261122-035722/heldout_pairs.jsonl
DS=deepseek-ai-deepseek-v4-1-flash-1017
GLM=zai-org-glm-5-3-flash
```

## 1. Paired comparisons vs standard (one per model and arm)

```sh
python -m src.run_experiment --compare --pairs $P \
  --compare-a results/evidence_heldout_${DS}_evpatience6_20261126-105630_ea013400.jsonl \
  --compare-b results/standard_heldout_${DS}_20261126-103628_d5ba7c04.jsonl \
  --out results/compare/${DS}_evidence_vs_standard.json
```

Run the same command for each remaining arm, keeping `--compare-b` as that
model's standard run:

- **DeepSeek:**
  - evidence_record: `evidence_record_heldout_${DS}_20261126-111829_52be2b22`
  - confidence: `confidence_heldout_${DS}_thresh0.5_20261126-114134_8d63cb17`
- **GLM** (`--compare-b`: `standard_heldout_${GLM}_20261126-120311_04211df3`):
  - evidence: `evidence_heldout_${GLM}_evpatience6_20261126-130203_e5e769e2`
  - evidence_record: `evidence_record_heldout_${GLM}_20261126-135746_e008b4d3`
  - confidence: `confidence_heldout_${GLM}_thresh0.5_20261126-151104_472ecbd8`

The GLM 8-turn run cannot be compared. `--compare` refuses it because
`max_turns` differs, so that run is reported descriptively only.

## 2. Holm within each model (3 contrasts per family)

```sh
python -m src.eval.contrasts results/compare/${DS}_*_vs_standard.json  --out results/contrasts/holm_heldout_${DS}.json
python -m src.eval.contrasts results/compare/${GLM}_*_vs_standard.json --out results/contrasts/holm_heldout_${GLM}.json
```

## 3. E5.1 / E5.2 analysis

Pass all 8 runs at the 15-turn cap and leave out the 8-turn run. In zsh,
list the files explicitly; zsh does not word-split `$(ls ...)`.

```sh
python -m src.eval.analysis --pairs $P --out results/analysis/heldout_20261126 \
  --results results/standard_heldout_${DS}_20261126-103628_d5ba7c04.jsonl \
            results/evidence_heldout_${DS}_evpatience6_20261126-105630_ea013400.jsonl \
            results/evidence_record_heldout_${DS}_20261126-111829_52be2b22.jsonl \
            results/confidence_heldout_${DS}_thresh0.5_20261126-114134_8d63cb17.jsonl \
            results/standard_heldout_${GLM}_20261126-120311_04211df3.jsonl \
            results/evidence_heldout_${GLM}_evpatience6_20261126-130203_e5e769e2.jsonl \
            results/evidence_record_heldout_${GLM}_20261126-135746_e008b4d3.jsonl \
            results/confidence_heldout_${GLM}_thresh0.5_20261126-151104_472ecbd8.jsonl
```

The memorization covariate (closed-book) runs for DeepSeek only:

```sh
python -m src.eval.analysis --pairs $P --out results/analysis/heldout_20261126_cb_deepseek \
  --closed-book results/closed_book/20261124-163350_${DS}.jsonl \
  --results <the four DeepSeek runs>
```

GLM's closed-book file (`20261124-191819`) is refused because it has 2 error
rows (p0145, p0550). It stays refused until the team decides how to treat
those pairs (findings step 3).

## 4. Trace tally (GLM evidence_record review)

```sh
python docs/execution_docs/heldout_trace_tally.py \
  results/evidence_record_heldout_${GLM}_20261126-135746_e008b4d3.jsonl \
  results/standard_heldout_${GLM}_20261126-120311_04211df3.jsonl \
  results/evidence_record_heldout_${DS}_20261126-111829_52be2b22.jsonl
python -m src.eval.render_trace results/evidence_record_heldout_${GLM}_20261126-135746_e008b4d3.jsonl \
  --pairs $P --pair p0450 --condition missing --max-chars 160
```

The other traces reviewed were p0489, p0502, p0689, p1022, p1358 and p1617, plus
p0450, p1022 and p1617 under GLM standard.

## 5. Spend

```sh
python -m src.eval.cost results/*_heldout_*.jsonl
```

The total is $11.90 over 9 runs. Each episode's spend is in `episode_cost_usd`.
Never sum `total_cost_usd`, which is a running total.
