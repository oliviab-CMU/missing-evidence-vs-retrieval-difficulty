# Generalization extension: GLM-5.3 and gemma-4-31B (live, tracked)

This doc runs the pre-registered extension: the spec amendment of 2026-11-26 in
[2026-11-18-run-readiness.md](../superpowers/specs/2026-11-18-run-readiness.md).

- **Spend:** projected $40–75 in total, with a hard stop at $150. Check spend
  after every run.
- **Runtime:** about 40–80 min per held-out run at `--workers 8`. GLM-5.3 is a
  reasoning model and may be slower.
- **Agent code:** unchanged (`code_sha256` 5e4d4255bc31). Do not merge any
  change to `src/agents` or `src/env` until Stage B finishes.

## 0. Setup (each terminal)

```sh
cd ~/CMU/AI_AGENTS/missing-evidence-vs-retrieval-difficulty
git checkout main && git pull            # after the extension PR is merged
source .venv/bin/activate
python -m pytest tests/ -q               # expect: all passed
cat src/data/CURRENT_AUDIT               # expect: audit_20261122-035722
python -c "from src.run_experiment import code_digest; print(code_digest()[:12])"   # expect: 5e4d4255bc31
unset SAIL_MAX_TOKENS SAIL_REASONING_EFFORT
A=src/data/audit_20261122-035722
g53() { SAIL_MODEL=zai-org/GLM-5.3       SAIL_PRICE_IN=0.50 SAIL_PRICE_OUT=2.50 "$@"; }
gem() { SAIL_MODEL=google/gemma-4-31B-it SAIL_PRICE_IN=0.12 SAIL_PRICE_OUT=0.60 "$@"; }
```

**wandb check.** Main runs are tracked. This must print `wandb OK`:

```sh
env $(grep '^WANDB_API_KEY=' .env) python -c "import wandb; wandb.login(verify=True); print('wandb OK')"
```

**Smoke test** (cents, untracked). Both must exit 0:

```sh
g53 python -m src.smoke_test --skip-judge
gem python -m src.smoke_test --skip-judge
```

## Stage A: diagnosis on dev (projected $5–9)

The two runs can go in parallel, in two terminals with `--workers 4` each, or
one after the other with `--workers 8`.

```sh
g53 python -m src.run_experiment --policy standard --split dev --pairs $A/dev_pairs.jsonl --max-turns 15 --workers 8
gem python -m src.run_experiment --policy standard --split dev --pairs $A/dev_pairs.jsonl --max-turns 15 --workers 8
```

Then make the prediction ($0):

```sh
python -m src.eval.failure_mode diagnose --pairs $A/dev_pairs.jsonl \
  --results results/standard_dev_zai-org-glm-5-3_2*.jsonl results/standard_dev_google-gemma-4-31b-it_2*.jsonl \
  --out results/failure_mode/diagnose_dev_new_models.json
```

**Push it before any Stage B run.** The push timestamp is the
pre-registration record.

```sh
git checkout -b results/generalization-stage-a
git add results/standard_dev_zai-org-glm-5-3_* results/standard_dev_google-gemma-4-31b-it_* \
        results/summary_standard_dev_zai-org-glm-5-3_* results/summary_standard_dev_google-gemma-4-31b-it_* \
        results/failure_mode/diagnose_dev_new_models.json
git commit -m "results: generalization Stage A diagnosis (pre-registered predictions)"
git push -u origin HEAD
```

Before Stage B, open `diagnose_dev_new_models.json` and check the truncation
count in each `missing_counts`. If it is above 10 of 100, stop and report it
(spec exclusion rule).

## Stage B: held-out test (projected $30–60)

```sh
H=(--split heldout --pairs $A/heldout_pairs.jsonl --max-turns 15 --workers 8)
g53 python -m src.run_experiment --policy standard   "${H[@]}"
g53 python -m src.run_experiment --policy evidence   "${H[@]}" --evidence-patience 6
g53 python -m src.run_experiment --policy confidence "${H[@]}" --confidence-threshold 0.5
gem python -m src.run_experiment --policy standard   "${H[@]}"
gem python -m src.run_experiment --policy evidence   "${H[@]}" --evidence-patience 6
gem python -m src.run_experiment --policy confidence "${H[@]}" --confidence-threshold 0.5
```

After each run, check spend. Stop if the extension total passes $150:

```sh
python -m src.eval.cost results/*_zai-org-glm-5-3_2*.jsonl results/*_google-gemma-4-31b-it_2*.jsonl
```

If a run drops (no summary file yet), rerun the same command with
`--resume results/<run_id>.jsonl`. If it ends `run INVALID`, report it and do
not rerun it blindly. A run that *finished* (its summary exists) with
infrastructure-error rows cannot be resumed: `--resume` refuses it as
"already finished" (tested guard). `--compare` refuses such a run, so report it
before rerunning.  *(Corrected 2026-11-27; the earlier text implied resume
works on finished runs.)*

## Closed-book covariate (cents)

```sh
g53 python -m src.eval.closed_book --pairs $A/dev_pairs.jsonl $A/heldout_pairs.jsonl --workers 8
gem python -m src.eval.closed_book --pairs $A/dev_pairs.jsonl $A/heldout_pairs.jsonl --workers 8
```

The summary must show `"n_error": 0`, or `src.eval.analysis` refuses the
file. A finished closed-book file cannot be resumed (its summary exists), and
`max_tokens` is part of the recorded config, so a resume with a larger
`SAIL_MAX_TOKENS` is refused as a config mismatch. If truncations cause errors,
report them; the fix is a fresh full run with the larger cap set for that command
only, so all pairs share one config. *(Corrected 2026-11-27; the earlier text
suggested a resume, which the code refuses.)*

## Push and shut down

```sh
git checkout -b results/generalization-stage-b
git add results/*_heldout_zai-org-glm-5-3_* results/*_heldout_google-gemma-4-31b-it_* \
        results/summary_*_heldout_zai-org-glm-5-3_* results/summary_*_heldout_google-gemma-4-31b-it_* \
        results/closed_book/*_zai-org-glm-5-3.* results/closed_book/*_google-gemma-4-31b-it.*
git commit -m "results: generalization Stage B held-out + closed-book"
git push -u origin HEAD
pgrep -fl "run_experiment|closed_book|smoke_test" || echo "nothing running"
```

## Offline analysis after Stage B ($0)

```sh
P=$A/heldout_pairs.jsonl
for m in zai-org-glm-5-3 google-gemma-4-31b-it; do
  S=results/standard_heldout_${m}_2*.jsonl; E=results/evidence_heldout_${m}_*.jsonl; C=results/confidence_heldout_${m}_*.jsonl
  python -m src.run_experiment --compare --pairs $P --compare-a $E --compare-b $C --out results/compare/${m}_evidence_vs_confidence.json
  python -m src.run_experiment --compare --pairs $P --compare-a $E --compare-b $S --out results/compare/${m}_evidence_vs_standard.json
  python -m src.run_experiment --compare --pairs $P --compare-a $C --compare-b $S --out results/compare/${m}_confidence_vs_standard.json
  python -m src.eval.contrasts results/compare/${m}_*_vs_standard.json --out results/contrasts/holm_heldout_${m}.json
done
python -m src.eval.failure_mode verdict --diagnosis results/failure_mode/diagnose_dev_new_models.json \
  --compare zai-org/GLM-5.3=results/compare/zai-org-glm-5-3_evidence_vs_confidence.json \
            google/gemma-4-31B-it=results/compare/google-gemma-4-31b-it_evidence_vs_confidence.json \
  --out results/failure_mode/verdict_heldout_new_models.json
```

Note the GLM-5.3 globs end in `_2*` so that they do not match the GLM-5.3-Flash
files. The E5.1/E5.2 analysis, the cross-model figure and the results doc
follow [heldout-analysis.md](heldout-analysis.md).
