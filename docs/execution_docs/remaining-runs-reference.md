# Remaining live runs: command reference (2026-11-24)

This is a step-by-step command reference for both teammates, covering
everything from setup to the held-out analysis.

- The design comes from
  [decisions/held-out-run-design-2026-11-23.md](../decisions/held-out-run-design-2026-11-23.md).
- Background and full detail are in [runbook-2026-11-18.md](../runbook-2026-11-18.md).
- Live status and owners are in [findings.md](../findings.md) ("Next steps").

**Costs are projected** from the measured ~$0.0025 per episode.

## 0. One-time machine setup

The frozen production pair set now ships with the repo, so every machine
evaluates exactly the same pairs:
- `src/data/CURRENT_AUDIT`;
- `src/data/audit_20261122-035722/{dev_pairs,heldout_pairs}.jsonl`;
- `pairs_fingerprint.json`.

If your machine has an older local `src/data/CURRENT_AUDIT` (e.g. pointing at
the 16-pair trial set), git will refuse to pull over it. Move it aside first:

```sh
cd ~/CMU/AI_AGENTS/missing-evidence-vs-retrieval-difficulty   # your clone
mv src/data/CURRENT_AUDIT src/data/CURRENT_AUDIT.local.bak 2>/dev/null
git checkout main && git pull
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # first time only
```

`.env` (copy `.env_template` and fill it in) needs:
- `SAIL_BASE_URL` and `SAIL_API_KEY` for the agent models;
- `WANDB_API_KEY` and `WANDB_ENTITY` for the held-out runs only, which are
  tracked. Calibration and controls do not need wandb.

Do **not** set `SAIL_MAX_TOKENS`.

## Setup, at the start of each terminal session

```sh
cd ~/CMU/AI_AGENTS/missing-evidence-vs-retrieval-difficulty
git checkout main && git pull
source .venv/bin/activate                      # so `python` below is the repo venv
python -m pytest tests/ -q                     # expect: all passed (694 after PR #23)
cat src/data/CURRENT_AUDIT                     # expect: audit_20261122-035722
shasum -a 256 src/data/audit_20261122-035722/pairs_fingerprint.json | cut -c1-12   # expect: 9812ef09b184
env | grep SAIL_MAX_TOKENS                     # expect: no output (agents must use the 8192 default)

A=src/data/audit_20261122-035722
ds()  { SAIL_MODEL=deepseek-ai/DeepSeek-V4.1-Flash-1017 SAIL_PRICE_IN=0.07 SAIL_PRICE_OUT=0.22 "$@"; }
glm() { SAIL_MODEL=zai-org/GLM-5.3-Flash SAIL_PRICE_IN=0.08 SAIL_PRICE_OUT=0.28 "$@"; }
```

`ds` and `glm` set the model and prices explicitly for each command, so nothing
depends on what is in `.env`.

### If any run stops (crash, Ctrl-C, closed laptop, streak abort)

Every run prints `results: <path> (resume with --resume <path>)` when it starts.
Re-run **the same command, with the same model wrapper (`ds`/`glm`) and flags**, plus `--resume`:

```sh
glm python -m src.run_experiment --policy evidence $H --resume results/<run_id>.jsonl
glm python -m src.run_experiment --calibrate --policy evidence --evidence-patience-grid 2,3,4,6 \
    --max-turns <frozen> --workers 8 --resume results/pilot/calibration_<...>      # the stem
glm python -m src.run_experiment --full-context --split dev --resume results/<run_id>_fullcontext.jsonl
glm python -m src.eval.closed_book --pairs $A/dev_pairs.jsonl $A/heldout_pairs.jsonl \
    --resume results/closed_book/<...>.jsonl
# audit: --resume-audit (unchanged)
```

Finished rows are not re-bought. Infrastructure-error rows are re-run (the old rows go to
`<file>.superseded.jsonl`). Truncated episodes are kept. A flag or model that
differs from the original is refused, with the differing keys listed. `--workers` may
change. Details: `docs/pilot_results/resume-runs-2026-11-24.md`.

## Step 1 – Smoke test ✅ done (2026-11-23)

Both models passed: DeepSeek 12/12 OK and GLM 7/7 OK.

## Step 2 – Controls (authorized, about $2)

Status 2026-11-24:
- closed-book is done for both models;
- full-context is done for DeepSeek;
- GLM full-context crashed at 107/200; rerun it (PR #21 merged: truncation-safe, incremental).

See [controls-findings-2026-11-24](../pilot_results/controls-findings-2026-11-24.md),
(merged with PR #21).

### 2a. Closed-book probe (about 350 calls per model)

```sh
ds  python -m src.eval.closed_book --pairs $A/dev_pairs.jsonl $A/heldout_pairs.jsonl --workers 8
glm python -m src.eval.closed_book --pairs $A/dev_pairs.jsonl $A/heldout_pairs.jsonl --workers 8
```

- **Speed (since 2026-11-24, [llm-call-performance](../pilot_results/llm-call-performance-2026-11-24.md)).**
  `--workers 8` runs calls concurrently (was strictly sequential, ~75–90 min).
  A truncated call is no longer re-asked at temperature 0 (the re-ask doubled
  every looping GLM call). Rows are saved as they finish; the JSONL is in
  completion order. Use `--workers 4` if another job shares the API key, and
  watch the `errors=` tally on the progress line (rate limits become errors).

- **Check:** the command exits normally and the summary shows `"n_error": 0`.
  - Truncated calls currently count as errors (3 on DeepSeek, 22 on GLM in the
    first run). How to score them is an **open team decision** (findings.md,
    next step 3). Until it is settled, `n_error > 0` from truncations alone is
    expected.
- **Expect:** memorization is **not** low. On the frozen set the lenient
  closed-book rate was DeepSeek 45.5% and GLM 40.9%. The earlier 17%/7% was a
  30-question screen.

### 2b. Full-context control on dev

```sh
ds  python -m src.run_experiment --full-context --split dev --workers 8
glm python -m src.run_experiment --full-context --split dev --workers 8
```

Each writes `results/<run>_fullcontext.jsonl` plus a `.summary.json`.

- **Check the available-twin match rate.** Below 0.5 for a model means it can't
  do the task even with every paragraph in front of it. Per the proposal, that
  model must be dropped or replaced, so stop and tell the team.
  - DeepSeek: 0.97 lenient.
- **Check missing-twin leakage**, a correct answer on the missing twin. It
  should be near zero; anything else means the removed evidence is still in
  the pool.
  - DeepSeek: no true leakage. p0060 is a lenient false positive under review.

## Step 3 – Framework audit (Olivia)

The held-out design doc gates calibration on this audit.

- **2026-11-24:** calibration started before the verdict.
- If the audit finds a bug in **scoring** code (`src/eval`), the saved
  calibration episodes are re-scored offline at no cost.
- If it finds an **agent-code** bug, calibration is rerun (about $6). Any such
  fix must be merged before step 5.

## Step 4 – Calibration ✅ done (all four sweeps; last one 2026-11-26)

Uses the 100 dev pairs and a 15-turn cap. It is also the truncation diagnostic.

**Frozen values (team decisions 2026-11-24/26 — freeze at the grid edge):**
- evidence_patience **6** for both models;
- confidence_threshold **0.5** for both models.

All four sweeps ran on identical code and pairs
(`code_sha256` 5e4d4255bc31, `pairs_sha256` 03f89f3fe4ea). Trace review of
all selected files is done (2026-11-24/26; see findings.md).

**Addition (2026-11-26): DeepSeek confidence sweep.** The ablation plan's
primary endpoint contrasts evidence vs **confidence**, and DeepSeek had no
calibrated threshold, so the team added it (E3.6 covers both policies).
Same grid as GLM (`0.2,0.3,0.4,0.5`), same 100 dev pairs, cap 15, ~$2.3
budgeted (GLM's cost of the same sweep). It does **not** reopen the freeze
for the three 11-24 sweeps; a DeepSeek confidence value is frozen the same
way once this sweep finishes (top of grid → same edge decision unless the
team says otherwise). **Owner: Olivia.**

### Who runs which sweep

Each sweep is independent. Split them so nothing is run twice; agree in the
team chat before starting.

| Sweep | Command | Suggested owner |
|---|---|---|
| GLM evidence | `glm python -m src.run_experiment --calibrate --policy evidence --evidence-patience-grid 2,3,4,6 --max-turns 15 --workers 8` | Juliana (done 11-24) |
| GLM confidence | `glm python -m src.run_experiment --calibrate --policy confidence --threshold-grid 0.2,0.3,0.4,0.5 --max-turns 15 --workers 8` | Juliana (done 11-24) |
| DeepSeek evidence | `ds python -m src.run_experiment --calibrate --policy evidence --evidence-patience-grid 2,3,4,6 --max-turns 15 --workers 8` | Olivia (done 11-24) |
| DeepSeek confidence | `ds python -m src.run_experiment --calibrate --policy confidence --threshold-grid 0.2,0.3,0.4,0.5 --max-turns 15 --workers 8` | **Olivia (added 11-26; done 11-26, selected 0.5)** |

Rules for parallel runs:
- **Same code on both machines.** Run from `main`. Every result row records
  `run_config.code_sha256` (agent code) and `pairs_sha256`, and the two
  machines' calibration rows must match on both. Merge nothing that touches
  `src/agents/{harness,prompts,llm}.py` or
  `src/env/{tools,pool,retrieval,evidence_record}.py` from now until the
  held-out runs finish.
- **Shared API key.** If two jobs share one key, use `--workers 4` to lower
  the chance of rate-limit errors. Workers change speed, not results.

If a sweep stops:
- `calibration ABORTED ... truncated`: the output cap is probably mis-set.
  Check `env | grep MAX_TOKENS`, then tell the team.
- `calibration contains episode errors`: these are provider errors. Re-run
  that command once, and report it if it happens again.

### Share your calibration outputs

`results/` is tracked in git. Push your sweep on a branch and open a PR:

```sh
git checkout -b results/calibration-<model>-<policy>
git add results/pilot/calibration_*<model>*<policy>*
git commit -m "results: calibration <model> <policy>"
git push -u origin HEAD && gh pr create --fill
```

### After all sweeps finish

1. **Selected values:** `cat results/pilot/calibration_*.selection.json`. The
   `"selected"` field is the value to freeze for each model and policy.
   - GLM evidence: **6**; GLM confidence: **0.5**; DeepSeek evidence: **6**
     (all 2026-11-24; frozen at the grid edge, see findings.md).
   - DeepSeek confidence: **0.5** (2026-11-26; same edge decision).
2. **Read traces**, 5–10 per policy, on the selected value's file:

   ```sh
   ls results/pilot/calibration_*           # find the files ending in _<selected value>.jsonl
   python -m src.eval.render_trace results/pilot/<that file>.jsonl --pairs $A/dev_pairs.jsonl --condition missing --max-chars 600 | less
   python -m src.eval.render_trace results/pilot/<that file>.jsonl --pairs $A/dev_pairs.jsonl --condition available --max-chars 600 | less
   ```

   Look for:
   - on missing twins, does it answer from memory instead of abstaining?
   - on available twins, does the forced stop cut it off before it reaches the
     second paragraph?
   - does it loop on the same searches?
   - note odd episode ids.

   **Status:** DeepSeek evidence (patience 6) reviewed 11-24 — no memory
   leakage, no loops, 1/100 forced abstains (a genuinely hard pair), and two
   new lenient-match misses (p0064, p0075) for the alias-review list; details
   in findings.md. **GLM traces not yet read (Juliana).**
   Note: on Windows, run render_trace with `PYTHONIOENCODING=utf-8` set —
   the pool text is not cp1252-safe.

3. **Freeze.** A docs-only PR writes the calibration results doc, including:
   - the truncation check against the pilot's 25/384 (6.5%) rate;
   - the engagement checks;
   - the frozen values in the spec.

   **Values are frozen (2026-11-24, at the grid edge); the results doc and
   GLM trace reads are the remaining pieces of this step.**

   Docs-only merges do not change the code fingerprint. **If GLM truncation
   stays above 6.5%**, the design doc says to revisit before running GLM's
   ablation policies. (It does not: at most 2% per value.)

## Step 5 – Held-out runs (after the freeze is merged, about $10, tracked in wandb)

**Merge no agent-code changes between step 4 and the end of step 5.** Docs-only
merges are fine. `--compare` refuses runs whose agent code differs.

**Frozen values from step 4:** evidence_patience **6** for both models,
confidence_threshold **0.5** for both models (DeepSeek from the 11-26 sweep).

```sh
H=(--split heldout --pairs $A/heldout_pairs.jsonl --max-turns 15 --workers 8)
# DeepSeek: core policies
ds  python -m src.run_experiment --policy standard        "${H[@]}"
ds  python -m src.run_experiment --policy evidence        "${H[@]}" --evidence-patience 6
ds  python -m src.run_experiment --policy evidence_record "${H[@]}"
ds  python -m src.run_experiment --policy confidence      "${H[@]}" --confidence-threshold 0.5   # added 11-26
# GLM (primary): core policies + ablations
glm python -m src.run_experiment --policy standard        "${H[@]}"
glm python -m src.run_experiment --policy evidence        "${H[@]}" --evidence-patience 6
glm python -m src.run_experiment --policy evidence_record "${H[@]}"
glm python -m src.run_experiment --policy confidence      "${H[@]}" --confidence-threshold 0.5
glm python -m src.run_experiment --policy standard        "${H[@]}" --max-turns 8     # turn-budget ablation
```

- **Owner (reassigned 2026-11-26): all eight runs on Olivia's machine** —
  her wandb key is fixed and verified; Juliana's is still pending, so the
  two-machine split is off. If Juliana fixes her key mid-run, arms can be
  handed over with the same rules as step 4 (same code, same fingerprint) and
  resumed with `--resume`.
- Each run writes `results/<run_id>.jsonl` plus `summary_<run>.json`;
  `ls -t results/*.jsonl` lists them newest first.
- If a run stops with `run INVALID: 10 consecutive episodes truncated`, don't
  simply re-run it. Report it first.
- A wandb 401 was seen on 2026-11-23. Check the key before starting.

## Step 6 – Comparisons and Holm correction (free)

```sh
P=$A/heldout_pairs.jsonl
# one per policy, against the 15-turn standard run of the SAME model
python -m src.run_experiment --compare --pairs $P --compare-a results/<ds evidence>.jsonl        --compare-b results/<ds standard>.jsonl  --out results/compare/deepseek_evidence_vs_standard.json
python -m src.run_experiment --compare --pairs $P --compare-a results/<ds evidence_record>.jsonl --compare-b results/<ds standard>.jsonl  --out results/compare/deepseek_evidence_record_vs_standard.json
python -m src.run_experiment --compare --pairs $P --compare-a results/<glm evidence>.jsonl        --compare-b results/<glm standard>.jsonl --out results/compare/glm_evidence_vs_standard.json
python -m src.run_experiment --compare --pairs $P --compare-a results/<glm evidence_record>.jsonl --compare-b results/<glm standard>.jsonl --out results/compare/glm_evidence_record_vs_standard.json
python -m src.run_experiment --compare --pairs $P --compare-a results/<glm confidence>.jsonl      --compare-b results/<glm standard>.jsonl --out results/compare/glm_confidence_vs_standard.json
python -m src.eval.contrasts results/compare/deepseek_*_vs_standard.json --out results/contrasts/holm_deepseek.json
python -m src.eval.contrasts results/compare/glm_*_vs_standard.json      --out results/contrasts/holm_glm.json
```

The 8-turn run can't be compared this way, because `--compare` refuses runs
with different turn caps. It is reported descriptively in step 7. That makes
the Holm families 2 contrasts for DeepSeek and 3 for GLM, not the "4 and 4" in
the design doc. **To be confirmed by the team.**

## Step 7 – Analysis and spend (free)

```sh
python -m src.eval.analysis --results <all 8 held-out .jsonl files> --pairs $A/heldout_pairs.jsonl \
  --closed-book results/closed_book/<deepseek file>.jsonl results/closed_book/<glm file>.jsonl \
  --out results/analysis/heldout
python -m src.eval.cost results/*.jsonl results/pilot/calibration_*.jsonl results/closed_book/*.jsonl
```

The results docs, the `findings.md` update, the poster figures and the report
sections then come as docs PRs.

## Adaptations

- **2026-11-24.** Added `--resume` for every row-writing mode (see "If any run
  stops" under Setup). Why: a crash late in a calibration or held-out run used
  to mean paying for the whole run again.

- **2026-11-24.** The frozen production set (pairs, fingerprint,
  `CURRENT_AUDIT`) is now committed instead of shared out of band.
  - Why: two machines must run calibration on the identical set.
  - The repo is private.
  - The audit log, judge cache, review pages and manual-review labels stay
    local and gitignored.
