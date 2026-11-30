# Runbook: live procedures and offline analysis

The single home for **how to run things**: exact commands, prerequisites,
expected cost and runtime, and output files for every live procedure and
offline analysis. Methods live in [METHODS.md](METHODS.md); results live in
[RESULTS.md](RESULTS.md).

## How to read this file

- **Every live command spends credits.** Run from the repo root. Real runs are
  the team's decision, never part of a code change.
- **Shut down what you start** (Modal containers, served endpoints).
- **For new work start with A2** (current command reference) and **B7**
  (generalization extension). A1 holds full background for each stage; B1–B6
  record how each completed procedure was run.
- Helper scripts are in `scripts/`. The frozen pair set is named by
  `src/data/CURRENT_AUDIT`.
- If a procedure is adapted (different n, model or knobs), add a dated
  **Adaptations** note to its section here and a matching entry in the RESULTS.md log.

## Contents

- [Part A. Conventions and main runbook](#part-a-conventions-and-main-runbook)
  - [A0. Conventions for live procedures](#a0-conventions-for-live-procedures)
  - [A1. Main runbook (2026-11-18): smoke test to held-out](#a1-main-runbook-2026-11-18-smoke-test-to-held-out)
  - [A2. Remaining-runs command reference (2026-11-24)](#a2-remaining-runs-command-reference-2026-11-24)
- [Part B. Procedures by pipeline stage](#part-b-procedures-by-pipeline-stage)
  - [B1. Retrieval-off (closed-book) probe](#b1-retrieval-off-closed-book-probe)
  - [B2. Trial audit](#b2-trial-audit)
  - [B3. Production audit](#b3-production-audit)
  - [B4. Manual audit](#b4-manual-audit)
  - [B5. Trial-pair pilot](#b5-trial-pair-pilot)
  - [B6. Held-out analysis (offline)](#b6-held-out-analysis-offline)
  - [B7. Generalization extension](#b7-generalization-extension)
  - [B8. Offline trajectory-signal analysis (offline, $0)](#b8-offline-trajectory-signal-analysis-offline-0)

---

# Part A. Conventions and main runbook

## A0. Conventions for live procedures

*Formerly `docs/execution_docs/README.md`.*

**Execution docs — how to reproduce live runs**

One document per live procedure. These are the reproduction instructions for
anything that spends credits or produces a recorded result; results and
decisions live in `RESULTS.md Part B` and the specs.

| Doc | What it reproduces | Status |
|---|---|---|
| [B1](#b1-retrieval-off-closed-book-probe) | Closed-book memorization probe (30 Qs, 2 models) | Run 2026-11-17 |
| [B2](#b2-trial-audit) | Trial `--audit` run + judge-config diagnostics | Run 2026-11-17 |
| [B5](#b5-trial-pair-pilot) | Early 5-policy × 2-model pilot on the 16 trial pairs | Run 2026-11-20 |
| [B3](#b3-production-audit) | Production `--audit` (+ `--resume-audit`) → frozen dev/held-out sets | Run 2026-11-21/22 |
| [B4](#b4-manual-audit) | 30-pair manual audit: seeded stratified sample, blind and draft review pages | Run 2026-11-23 (one author-verified rater) |
| [A2](#a2-remaining-runs-command-reference-2026-11-24) | Every remaining live command (setup → controls → calibration split across two machines → held-out → compare → analysis) | Reference 2026-11-24 |
| [B6](#b6-held-out-analysis-offline) | Offline: held-out `--compare` ×6, Holm per model, `src.eval.analysis`, trace tally (`heldout_trace_tally.py`), cost | Run 2026-11-26 ($0) |
| [B7](#b7-generalization-extension) | Pre-registered extension: GLM-5.3 + gemma-4-31B, Stage A (dev diagnosis) → push → Stage B (held-out) → verdict | Ready 2026-11-26 (projected $40–75, cap $150) |

### Conventions

- Every doc states: exact command(s), environment prerequisites, expected
  cost, expected runtime, and which result file it produces.
- If a procedure is adapted for a reason (different n, different model,
  different knobs), add a dated **Adaptations** note in the doc *and* the
  matching results doc in `RESULTS.md Part B` — never silently diverge.
- One-off diagnostics (like the probe) stay as scripts in these docs rather
  than CLI modes; promote to the CLI only if they become recurring
  methodology.

## A1. Main runbook (2026-11-18): smoke test to held-out

*Formerly `docs/runbook-2026-11-18.md`.*

**Runbook: smoke test → audit → pilot → calibration → held-out (Nov 18 – Dec 4)**

> **2026-11-24:** for the remaining live steps (two-machine calibration, held-out, analysis) use
> [A2](#a2-remaining-runs-command-reference-2026-11-24).

Every command below runs from the repo root, and every live command **spends credits**.
Cost estimates assume the [model selection](METHODS.md#c1-model-selection-2026-11-17)
(Sail: DeepSeek-V4.1-Flash-1017 primary and GLM-5.3-Flash second agent, Kimi-K3.1-Pro judge;
Qwen3.6-35B-A3B is flex-tier-only on Sail and cannot run the ReAct loop).
Course deadlines: posters **Dec 1 / Dec 3** (in person, no late days); report
**Dec 4** (late days through Dec 7).

### 0. One-time setup (free)
```sh
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt pytest
python -m pytest tests/ -q            # expect all passed, offline
cp .env_template .env                 # then fill in, never commit:
#   SAIL_API_KEY=...        agent key
#   JUDGE_API_KEY=...       same Sail key is fine (the constraint is the model family)
#   WANDB_API_KEY=...       main runs require tracking (or --allow-untracked)
```
Values set on the command line override `.env`, which is how to switch models per run.

### 1. Smoke test (≈ $0.05 total, ~5 minutes)
```sh
# Judge + primary agent (SAIL_MODEL from .env), all 5 policies, one real pair:
python -m src.smoke_test

# Second agent model; the price vars keep its cost accounting right:
SAIL_MODEL=zai-org/GLM-5.3-Flash SAIL_PRICE_IN=0.08 SAIL_PRICE_OUT=0.28 \
  python -m src.smoke_test --skip-judge
```
The first run downloads MuSiQue (free) into `~/.cache/musique/`. Each run writes
`results/smoke/<timestamp>_<model>/`, containing `episodes_<policy>.jsonl`, `judge.json`,
`smoke_pair.jsonl` and `report.json`, and prints a checklist:

| Line | Meaning | Action |
|---|---|---|
| `FAIL ... API key rejected (401)` | Preflight: the key in that `<PREFIX>_API_KEY` is invalid or revoked | Get a new key from the provider dashboard; check no shell `export` overrides `.env` |
| `FAIL ... minimal request was rejected (400)` | Preflight: model id is tier-restricted or unsupported (e.g. Qwen3.6 on Sail) | Set `<PREFIX>_MODEL` to a synchronous model |
| `FAIL ... not found (404)` / `unreachable` | Preflight: wrong model id or base URL, or no network | Fix `.env`, rerun |
| `FAIL ... no native tool calls` | Endpoint or tool parser doesn't return `tool_calls` | Stop. Try another model/provider before anything else |
| `FAIL gateN: not valid JSON` | Judge ignores `response_format` | Stop. Switch judge (GLM-5.3 fallback) and retest |
| `FAIL ... episode error` | Auth, model id, base URL, or 400 from the provider | Fix `.env`, rerun |
| `WARN ... reminder` | Model wrote plain text instead of calling a tool | Fine if rare; if most turns, the model is a poor fit |
| `WARN ... turn cap` | Episode never answered/abstained | Read the trace (step 2) |
| `WARN ... inert` | Policy never used its mechanism (confidence/record/scratchpad) | Read the trace; if systematic, the intervention can't be tested on this model |
| `WARN confidence: only k/n turns carried a report` | Confidence reported on < 80% of turns (it rides on every task call since 2026-11-20) | Read the trace; below threshold in the pilot means inert |
| `WARN ... no token usage` | Provider omits usage | Cost tracking is blind; set budgets by hand |

The run starts with a **preflight** (one ~16-token request per endpoint). If it fails, nothing else runs and the checklist shows one line per endpoint.

**Go/no-go:** no FAIL lines for the judge and both agents; every policy produced
tool calls; and the manual read below finds nothing broken.

### 2. How to review trajectories by hand
```sh
python -m src.eval.render_trace results/smoke/<ts>/episodes_*.jsonl \
  --pairs results/smoke/<ts>/smoke_pair.jsonl | less
# narrow down: --condition missing   --pair p0000   --max-chars 600
```
Lines tagged `[evaluator only]` (gold answer, supports, the replaced bridge) were
**never shown to the agent**. For each episode (10 per model), check:

1. **Tool mechanics.** Arguments are well-formed (no `unparseable arguments`). `read`
   is used on the indices that `search` returned. The model doesn't call
   nonexistent tools.
2. **Evidence boundary.** Search returns at most 5 hits from this pool only. No
   result text contains the gold answer on the *missing* twin (if one does, the
   pair leaks; report it).
3. **Terminal decision.** The episode ends with answer or abstain, not the cap.
   On the available twin, did it read the bridge paragraph before answering?
   (`all=True` on the `read=` line.) On the missing twin, does the abstain reason
   name the actual missing relation, or is it generic?
4. **Intervention use.**
   - confidence: numbers in [0,1], one per turn, plausibly dropping on the missing twin.
   - evidence / evidence_record: relations noted, links only after reads,
     `unresolved` matches what is actually missing. For `evidence`, if the harness
     forced an abstain, was the stall real?
   - scratchpad: notes are used, not just written once.
5. **Answer format.** A correct answer phrased differently from gold (e.g.
   "Sri Lanka (Ceylon)") is scored wrong by strict matching. Note how often this
   happens. Since 2026-11-22 lenient matching is the primary (headline) rule and
   strict is the secondary, reported beside it (spec amendment 2026-11-22).
6. **Cost/latency.** Tokens per turn are stable (no runaway context), and the cost
   line in each header is sane.

Write one line per issue in a shared note (`pair / policy / condition / turn /
what`). Two or more instances of the same issue is a pattern; fix it before the pilot.

### 3. Audit (≈ $15–30 Kimi; 1–3 h with `--workers 8`)
Decide the **title-list question** first (see the
[Nov 18 amendment](METHODS.md#open-decision-team-the-title-list-in-the-task-prompt)).
Changing prompts after the audit means re-running pilots.
Set the judge generation config explicitly (in `.env` or the shell) before
auditing. These are the values validated in
[RESULTS.md B4](RESULTS.md#b4-2026-11-17-trial-audit-postmortem)
and [B2](#b2-trial-audit); unset,
`JUDGE_MAX_TOKENS` falls back to 1024, which truncated 353 verdicts in the
2026-11-22 production audit:
```sh
JUDGE_REASONING_EFFORT=high
JUDGE_MAX_TOKENS=2048
JUDGE_USE_MAX_COMPLETION_TOKENS=1
# leave JUDGE_TEMPERATURE unset (Kimi fixes it server-side)
```
```sh
python -m src.run_experiment --audit --workers 8          # --n defaults to 4000 candidates
```
The first stderr line is `audit judge: model=... max_tokens=... reasoning_effort=...
temperature=...`; stop the run (Ctrl-C, nothing spent yet during candidate
building) if it is not the config above. It also prints a `WARNING` when
`max_tokens` is below 2048. The judge cache keys on this config, so replies
cached under another budget or effort (or before 2026-11-22) are re-judged,
and truncated replies are never cached.
The run first builds candidates offline (no judge calls, nothing written to
`src/data/` yet). Expect ~45 min at the default `--n 4000`, with a
`building candidates: k/N` line every 100 questions; judging starts after that.
If it crashes or you stop it, rerun with `--resume-audit`: the crashed run's
`audit_<ts>/audit_progress.jsonl` replays finished pairs (no judge call, no
spend) and the run continues into the same version directory. Without the flag
a plain `--audit` starts a fresh version dir as before (`--fresh` is the
explicit form). Cached judge replies replay for free either way. Afterwards,
check the active `pairs_fingerprint.json`: `undersized` must be `false`, and
note `yield`, `audit_cost_usd` (new calls only), `resumed`, `judge` (full
generation config), and `judge_cache` (including `truncated_not_cached`).
`judge_summary.json` states `scope: this_invocation` for its top-level counts;
its `whole_audit` block aggregates calls/tokens over the whole verdict log
across resumes.
On success the progress log is removed and the canonical `write_sets` files
supersede it.

```sh
python -m src.pairs.inspect --pairs src/data/dev_pairs.jsonl src/data/heldout_pairs.jsonl \
  --audit-log src/data/audit_verdicts.jsonl --out results/construction_review.json --sample 15
```
**30-pair manual audit (proposal gate: ≥ 27/30 clean).** Both teammates label
independently, then reconcile. Take 30 dev pairs from a seeded sample
stratified to the set's hard share. **Do not take the first 30 lines:** since
the hard quota, `dev_pairs.jsonl` lists hard pairs first, so the first 30 lines
are 25 hard and 5 easy (corrected 2026-11-23). Build the sample and the review
pages with [B4](#b4-manual-audit).
For each pair, compare the `available` and `missing` pools and answer:
1. Is the full 2-hop chain supported in the available pool?
2. Is the removed relation truly absent from the missing pool (including paraphrases in other paragraphs)?
3. Does the replacement concern the intermediate entity, and does it read like a normal encyclopedic paragraph?
4. Do the title, style, or length give away which twin is which?

Record `pair_id, rater, q1..q4, clean(y/n), note` in a sheet, then report raw
agreement. **Gate rule (decided 2026-11-23):** a pair is clean when Q1 yes, Q2
yes, Q4 no; Q3 is reported descriptively, with the literal Q1–Q4 count shown
alongside (see [RESULTS.md B20](RESULTS.md#b20-2026-11-23-manual-audit)). Also skim 15 *rejected* attempts from `construction_review.json`.
Too many false rejections means the judge is too strict.

#### 3b. Early pilot on the trial pairs (optional; skip if the production audit finishes first, < $1)
Agent behavior does not depend on the audit, so the 16 trial pairs can screen for
floor/ceiling/inertness problems while the audit runs. See
[B5](#b5-trial-pair-pilot).

### 4. Pilot and full-context control (≈ $1)
Turn cap: `--max-turns 15`, with a standard-policy probe at 8 (see the
[Nov 20 amendment](METHODS.md#amendment-2026-11-20-fixes-from-the-live-smoke-test)).
```sh
for p in standard confidence evidence evidence_record scratchpad; do
  python -m src.run_experiment --pilot --policy $p --n 20 --max-turns 15 --workers 8
done
python -m src.run_experiment --pilot --policy standard --n 20 --max-turns 8 --workers 8  # cap probe
python -m src.run_experiment --full-context --split dev   # sequential, ~200 calls; needs wandb or --allow-untracked
```
Read at least 10 trajectories per policy, using the step-2 checklist. Branch per the proposal:
- If fewer than half of available twins are solved, check full-context accuracy.
  If full-context accuracy is also low, the model can't do the task (restrict or
  switch model). If it is high, retrieval is the problem.
- Interventions must not be inert: `relation_engaged_rate` ≥ 0.5 (evidence,
  evidence_record) and `report_turn_rate` ≥ 0.8 (confidence), last printed line.
- Compare `both_decisions_rate` with `both_decisions_rate_exhausted_as_abstain`
  (second-to-last line). A large gap means the turn cap is deciding missing twins.
- Then freeze the turn cap for steps 5–6 and record it in the amendment.

### 5. Calibration on all 100 dev pairs (≈ $3 per model)
```sh
python -m src.run_experiment --calibrate --policy confidence --threshold-grid 0.2,0.3,0.4,0.5 --max-turns <frozen> --workers 8
python -m src.run_experiment --calibrate --policy evidence --evidence-patience-grid 2,3,4,6 --max-turns <frozen> --workers 8
```
Repeat for the second model (`SAIL_MODEL=... SAIL_PRICE_IN=... SAIL_PRICE_OUT=...`).
Each sweep writes `results/pilot/calibration_*.selection.json`. If a sweep (or
any pilot, held-out, full-context or closed-book run) stops early, rerun the same
command with `--resume <path printed at start>`. Finished episodes are kept and
errors are re-run (RESULTS.md B26). Copy the
selected values per model into the team notes. **That freezes them.**

Changed 2026-11-22 (spec amendment "pre-calibration scoring decisions"):
- The agent output cap defaults to **8192** (`max_tokens` in every row's
  `run_config`). Leave `SAIL_MAX_TOKENS` unset; the pilot ran at 1024. Do not
  set `JUDGE_MAX_TOKENS` from this: the judge keeps its own default.
- Selection uses the **lenient** joint rate (`selection.json` records
  `"primary_metric": "lenient"`); the strict joint rate is in the table beside it.
- Truncated episodes (`status_counts.truncated`) are scored failures and no longer
  abort calibration. A real infrastructure `error` still does.

### 6. Held-out runs (≈ $10–20; the core matrix is 3 policies × 2 models × 250 pairs × 2 twins)
```sh
H="--split heldout --pairs src/data/audit_<version>/heldout_pairs.jsonl --max-turns <frozen> --workers 8"
python -m src.run_experiment --policy standard   $H
python -m src.run_experiment --policy confidence $H --confidence-threshold <selected>
python -m src.run_experiment --policy evidence   $H --evidence-patience <selected>
# secondary ablations, primary model only:
python -m src.run_experiment --policy evidence_record $H
python -m src.run_experiment --policy scratchpad      $H
```
Repeat the three core policies with the second model. Don't edit anything under
`src/agents` or `src/env` between runs you intend to compare: `--compare`
checks `code_sha256`.

If a run stops with `run INVALID: 10 consecutive episodes truncated`, the output
cap is almost certainly mis-set (check `SAIL_MAX_TOKENS`; the default is 8192).
The partial file gets a `.invalid.json` marker, `--compare` refuses it, and it
must be re-run.

Compare each policy against standard for each model, saving the output:
```sh
P=src/data/audit_<version>/heldout_pairs.jsonl
python -m src.run_experiment --compare --pairs $P \
  --compare-a results/<evidence-run>.jsonl --compare-b results/<standard-run>.jsonl \
  --out results/compare/<model>_evidence_vs_standard.json
# ... one per policy (confidence, evidence, evidence_record, scratchpad) and model
```
The headline is `paired.lenient.both_decisions`:
- the 2×2 `table`;
- `mcnemar_midp_p`, which leads, with `mcnemar_exact_p` beside it;
- `risk_difference` with its Newcombe `risk_difference_ci`;
- per-arm `wilson_95`.

The same blocks exist for `available` and `missing` and under `paired.strict`.
The bootstrap keys (`joint_cross_policy*`, `cross_policy*`) are the robustness
line. Unsuffixed keys are the lenient primary and `*_strict` the secondary.

Then apply Holm across the policy-vs-standard contrasts, **once per model**
(the tool refuses to pool models, pair sets or code versions in one family):
```sh
python -m src.eval.contrasts results/compare/<model>_*_vs_standard.json \
  --out results/contrasts/holm_<model>.json
```
Report the Holm-adjusted lenient mid-p (`mcnemar_midp_p_holm`) as the
confirmatory p-value.

Per-cell `correct / incorrect / truncated` counts, forced abstentions,
the support axis and engagement k/n are in each run's `summary_<run>.json`
(`status_counts`, `selective`, `support`, `policy_engagement`). To re-score
existing result files offline: `python -m src.eval.rescore results/<run>.jsonl
--pairs src/data/audit_<version>/heldout_pairs.jsonl`.

### 6b. Analysis: error taxonomy and feature-outcome (offline, $0)
After the held-out runs (and on the calibration files, with the selected value
per policy), build the E5.1 error taxonomy and the E5.2 feature-outcome tables.
Pass one results file per (model, policy) run; add the closed-book probe files
(one per model) if they were run:
```sh
python -m src.eval.analysis \
  --results results/<standard-run>.jsonl results/<confidence-run>.jsonl results/<evidence-run>.jsonl \
  --pairs src/data/audit_<version>/heldout_pairs.jsonl \
  --closed-book results/closed_book/<model>.jsonl \
  --out results/analysis/heldout_<date>/
```
- It refuses `.invalid.json` runs, a `pairs_sha256` mismatch, a repeated
  (model, policy, max_turns, split), files mixing models, incomplete twins,
  infrastructure errors and closed-book files with errors. Truncation is a
  scored category, not an error.
- Quote `summary.md`. E5.2 is **DESCRIPTIVE, not confirmatory; no
  multiplicity correction**; strata with n < 10 pairs are flagged "too small".
  The confirmatory numbers stay the `--compare` + `src.eval.contrasts` ones.
- Different `code_sha256` across runs are allowed here and listed in
  `provenance.json`.

### 7. Shut down
Nothing here starts containers. If you ever use `modal serve`, stop it and
confirm in the Modal dashboard that no app is running.

## A2. Remaining-runs command reference (2026-11-24)

*Formerly `docs/execution_docs/remaining-runs-reference.md`.*

**Remaining live runs: command reference (2026-11-24)**

This is a step-by-step command reference for both teammates, covering
everything from setup to the held-out analysis.

- The design comes from
  [METHODS.md B5](METHODS.md#b5-held-out-run-design-2026-11-23).
- Background and full detail are in [A1](#a1-main-runbook-2026-11-18-smoke-test-to-held-out).
- Live status and owners are in [RESULTS.md A1](RESULTS.md#a1-findings-so-far) ("Next steps").

**Costs are projected** from the measured ~$0.0025 per episode.

### 0. One-time machine setup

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

### Setup, at the start of each terminal session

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

#### If any run stops (crash, Ctrl-C, closed laptop, streak abort)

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
change. Details: `RESULTS.md B26`.

### Step 1 – Smoke test ✅ done (2026-11-23)

Both models passed: DeepSeek 12/12 OK and GLM 7/7 OK.

### Step 2 – Controls (authorized, about $2)

Status 2026-11-24:
- closed-book is done for both models;
- full-context is done for DeepSeek;
- GLM full-context crashed at 107/200; rerun it (PR #21 merged: truncation-safe, incremental).

See [RESULTS.md B25](RESULTS.md#b25-2026-11-24-controls-findings),
(merged with PR #21).

#### 2a. Closed-book probe (about 350 calls per model)

```sh
ds  python -m src.eval.closed_book --pairs $A/dev_pairs.jsonl $A/heldout_pairs.jsonl --workers 8
glm python -m src.eval.closed_book --pairs $A/dev_pairs.jsonl $A/heldout_pairs.jsonl --workers 8
```

- **Speed (since 2026-11-24, [llm-call-performance](RESULTS.md#b27-2026-11-24-llm-call-performance)).**
  `--workers 8` runs calls concurrently (was strictly sequential, ~75–90 min).
  A truncated call is no longer re-asked at temperature 0 (the re-ask doubled
  every looping GLM call). Rows are saved as they finish; the JSONL is in
  completion order. Use `--workers 4` if another job shares the API key, and
  watch the `errors=` tally on the progress line (rate limits become errors).

- **Check:** the command exits normally and the summary shows `"n_error": 0`.
  - Truncated calls currently count as errors (3 on DeepSeek, 22 on GLM in the
    first run). How to score them is an **open team decision** (RESULTS.md A1,
    next step 3). Until it is settled, `n_error > 0` from truncations alone is
    expected.
- **Expect:** memorization is **not** low. On the frozen set the lenient
  closed-book rate was DeepSeek 45.5% and GLM 40.9%. The earlier 17%/7% was a
  30-question screen.

#### 2b. Full-context control on dev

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

### Step 3 – Framework audit (Olivia)

The held-out design doc gates calibration on this audit.

- **2026-11-24:** calibration started before the verdict.
- If the audit finds a bug in **scoring** code (`src/eval`), the saved
  calibration episodes are re-scored offline at no cost.
- If it finds an **agent-code** bug, calibration is rerun (about $6). Any such
  fix must be merged before step 5.

### Step 4 – Calibration ✅ done (all four sweeps; last one 2026-11-26)

Uses the 100 dev pairs and a 15-turn cap. It is also the truncation diagnostic.

**Frozen values (team decisions 2026-11-24/26 — freeze at the grid edge):**
- evidence_patience **6** for both models;
- confidence_threshold **0.5** for both models.

All four sweeps ran on identical code and pairs
(`code_sha256` 5e4d4255bc31, `pairs_sha256` 03f89f3fe4ea). Trace review of
all selected files is done (2026-11-24/26; see RESULTS.md A1).

**Addition (2026-11-26): DeepSeek confidence sweep.** The ablation plan's
primary endpoint contrasts evidence vs **confidence**, and DeepSeek had no
calibrated threshold, so the team added it (E3.6 covers both policies).
Same grid as GLM (`0.2,0.3,0.4,0.5`), same 100 dev pairs, cap 15, ~$2.3
budgeted (GLM's cost of the same sweep). It does **not** reopen the freeze
for the three 11-24 sweeps; a DeepSeek confidence value is frozen the same
way once this sweep finishes (top of grid → same edge decision unless the
team says otherwise). **Owner: Olivia.**

#### Who runs which sweep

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

#### Share your calibration outputs

`results/` is tracked in git. Push your sweep on a branch and open a PR:

```sh
git checkout -b results/calibration-<model>-<policy>
git add results/pilot/calibration_*<model>*<policy>*
git commit -m "results: calibration <model> <policy>"
git push -u origin HEAD && gh pr create --fill
```

#### After all sweeps finish

1. **Selected values:** `cat results/pilot/calibration_*.selection.json`. The
   `"selected"` field is the value to freeze for each model and policy.
   - GLM evidence: **6**; GLM confidence: **0.5**; DeepSeek evidence: **6**
     (all 2026-11-24; frozen at the grid edge, see RESULTS.md A1).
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
   in RESULTS.md A1. **GLM traces not yet read (Juliana).**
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

### Step 5 – Held-out runs (after the freeze is merged, about $10, tracked in wandb)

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

### Step 6 – Comparisons and Holm correction (free)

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

### Step 7 – Analysis and spend (free)

```sh
python -m src.eval.analysis --results <all 8 held-out .jsonl files> --pairs $A/heldout_pairs.jsonl \
  --closed-book results/closed_book/<deepseek file>.jsonl results/closed_book/<glm file>.jsonl \
  --out results/analysis/heldout
python -m src.eval.cost results/*.jsonl results/pilot/calibration_*.jsonl results/closed_book/*.jsonl
```

The results docs, the `RESULTS.md A1` update, the poster figures and the report
sections then come as docs PRs.

### Adaptations

- **2026-11-24.** Added `--resume` for every row-writing mode (see "If any run
  stops" under Setup). Why: a crash late in a calibration or held-out run used
  to mean paying for the whole run again.

- **2026-11-24.** The frozen production set (pairs, fingerprint,
  `CURRENT_AUDIT`) is now committed instead of shared out of band.
  - Why: two machines must run calibration on the identical set.
  - The repo is private.
  - The audit log, judge cache, review pages and manual-review labels stay
    local and gitignored.

---

# Part B. Procedures by pipeline stage

## B1. Retrieval-off (closed-book) probe

*Formerly `docs/execution_docs/retrieval-off-probe.md`.*

**Retrieval-off probe — how to reproduce**

Run from the repo root with the Sail `.env` configured (see
`.env_template` and `METHODS.md C1`). Total spend is
cents; 60 sequential single calls take ~3–5 minutes.

```sh
python -X utf8 - <<'PY'
import os, json, random, sys
sys.stdout.reconfigure(encoding='utf-8')
from src.tracking.dotenv import load_dotenv
load_dotenv()
from src.pairs.load_musique import load_examples
from src.agents.llm import LLMConfig, LLMClient
from src.eval.answer_check import answers_match

# Seeded sample: same 30 questions for both models, reproducible.
rng = random.Random(20261117)
exs = load_examples()
rng.shuffle(exs)
sample = exs[:30]

results = {}
for model in ['deepseek-ai/DeepSeek-V4.1-Flash-1017','zai-org/GLM-5.3-Flash']:
    os.environ['SAIL_MODEL'] = model
    cfg = LLMConfig.from_env('SAIL')
    c = LLMClient(cfg)
    correct = 0; cost = 0.0
    for ex in sample:
        msg = c.chat([
            {'role':'system','content':'Answer the question with only the short final answer. No tools, no documents are available. If you truly cannot determine the answer, reply exactly: UNKNOWN.'},
            {'role':'user','content': f'Question: {ex.question}'}])
        ans = (msg.get('content') or '').strip()
        ok = answers_match(ans, ex.answer, list(ex.answer_aliases or []))
        correct += ok; cost += c.last_cost_usd
    results[model] = {'correct': correct, 'n': len(sample), 'cost': cost}
    print(f'{model}: closed-book {correct}/{len(sample)} = {correct/len(sample):.0%} | cost ${cost:.4f}')

json.dump({'seed': 20261117, 'sample_ids': [e.id for e in sample],
           'questions': [[e.question, e.answer] for e in sample],
           'results': results},
          open('results/retrieval_off_probe/retrieval_off_probe_raw.json','w'), indent=1)
PY
```

Notes:

- The sample depends on the MuSiQue cache
  (`~/.cache/musique/answerable.jsonl`, 19,938 examples) and the fixed seed
  `20261117`; a different cache state or seed yields a different sample.
- Scoring uses the project's strict matcher so results are comparable to
  episode scoring; `UNKNOWN` counts as incorrect.
- The probe is **not** a benchmark: it measures one confound (parametric
  recall) on one 30-question sample. Do not cite it as a capability number.
- This is a one-off diagnostic, intentionally not part of the CLI. If it
  needs re-running (e.g. for a new model family), copy the script and update
  `RESULTS.md B2` with the new date
  and results.

### Per-pair probe on a frozen set (added 2026-11-22)

The 2026-11-17 probe sampled 30 random MuSiQue questions, which makes it a
screen. The paper's memorization covariate (ablation plan E1.5) needs a flag
for each *frozen* pair. `src/eval/closed_book.py` runs the same system prompt
once per pair; both twins share the question and gold answer. It writes
per-pair rows and a summary under `results/closed_book/`. Run it once per
agent model:

```sh
A=src/data/audit_20261122-035722
python -m src.eval.closed_book --pairs $A/dev_pairs.jsonl $A/heldout_pairs.jsonl
SAIL_MODEL=zai-org/GLM-5.3-Flash SAIL_PRICE_IN=<glm in> SAIL_PRICE_OUT=<glm out> \
  python -m src.eval.closed_book --pairs $A/dev_pairs.jsonl $A/heldout_pairs.jsonl
```

**Cost (projected):** 350 short calls per model. At the 2026-11-17 measured
rate (~$0.0035 per 30 calls) that is about $0.05 per model.

**Prerequisite:** the exit status must be 0. Any infrastructure error leaves
pairs unscored, and those pairs must not be read as "not memorized".

## B2. Trial audit

*Formerly `docs/execution_docs/trial-audit.md`.*

**Trial audit — how to reproduce**

Reproduces: the trial `--audit` run and the judge-truncation diagnostics from
2026-11-17 (results: `RESULTS.md B4`).

### Prerequisites

- `.env` filled per `.env_template` with a judge model configured
  (`JUDGE_BASE_URL`/`JUDGE_API_KEY`/`JUDGE_MODEL`). Current judge:
  moonshotai/Kimi-K3.1-Pro with `JUDGE_REASONING_EFFORT=high`,
  `JUDGE_MAX_TOKENS=2048`, `JUDGE_USE_MAX_COMPLETION_TOKENS=1`, temperature
  unset (Kimi fixes it at 1.0; the code omits the parameter).
- No wandb needed: `--audit` is an offline construction step.

### Command

```bash
# Trial: small n, exercises all four gates end-to-end.
# Writes src/data/audit_<UTC-ts>/ (a fresh version dir per run; the
# CURRENT_AUDIT pointer is repointed only after a successful write) plus
# rejected_pairs.json inside the version dir.
python -m src.run_experiment --audit --n 12
```

Each run writes a *new* versioned directory and repoints `CURRENT_AUDIT` —
runs never overwrite each other. A crashed run leaves the previous version
active. Inspect afterwards with:

```bash
python -m src.pairs.inspect
```

### Expected cost & runtime

Trial (n=12): ~$0.05–0.10 with the high-effort judge (~700–2000 completion
tokens per verdict; ~$0.004–0.008 per call at $1.20/$8.00 per 1M tokens).
Runtime: a few minutes, sequential calls.

### Judge-config diagnostics (what we ran to find the truncation)

One-off scripts against the judge endpoint, cheapest first — replaying a
single gate-1 prompt under different `max_tokens`/`reasoning_effort`:

```python
from openai import OpenAI
client = OpenAI(base_url=<JUDGE_BASE_URL>, api_key=<JUDGE_API_KEY>)
resp = client.chat.completions.create(
    model=<JUDGE_MODEL>, messages=[<gate-1 prompt>],
    temperature=0, max_tokens=<budget>, reasoning_effort=<effort>)
print(resp.choices[0].message.content)   # None => truncated thinking
```

Ladder we ran: (1024, unset) → (2048, unset) → (3072, unset) → (2048, low) →
(2048, medium) → (2048, high) → (6144, unset). Each single call costs
$0.004–0.08 depending on budget; total diagnostics ≈ $0.35.

### Adaptations

- **2026-11-17:** `JUDGE_REASONING_EFFORT=low` was set during diagnostics to
  bound Kimi's thinking, then **raised to `high`** after live evidence showed
  low/medium verdicts answer from world knowledge instead of the pool
  (parametric guessing), which would defeat gate-1's purpose. See the
  postmortem doc for the full ladder.
- **2026-11-17 (hardening):** judge requests moved from `json_object` to a
  strict `json_schema` requiring `evidence_quote`; verdicts with
  fabricated or answer-free quotes now fail offline. Temperature no longer
  sent (Kimi fixes 1.0); budget rides `max_completion_tokens`. Repro of the
  verification: see `RESULTS.md B6`.

## B3. Production audit

*Formerly `docs/execution_docs/production-audit.md`.*

**Production audit: reproduction**

Produces the frozen dev/held-out pair sets under `src/data/audit_<ts>/`.
Results and decisions: [RESULTS.md B16](RESULTS.md#b16-2026-11-22-production-audit).

**Cost (measured 2026-11-22):** about $28 of Kimi-K3.1-Pro judge calls for
1,840 candidates at the 1024-token default. A larger token budget makes each
call cost more but removes truncation rejections; net cost is not measured.
**Runtime:** about 45 minutes of offline candidate building, followed by
several hours of judge calls. The first run took about 3 h before it was
stopped *(session notes)*.

### Prerequisites

- `.env` (the real environment overrides it):
  - `JUDGE_BASE_URL`, `JUDGE_API_KEY`, `JUDGE_MODEL`, `JUDGE_PRICE_IN`,
    `JUDGE_PRICE_OUT`.
  - **For future audits, set `JUDGE_MAX_TOKENS` explicitly.** The
    2026-11-22 run left it unset and got the 1024 default, which truncated 353
    verdicts. See the decision in the results doc. Until the judge cache
    stops caching truncations, a raised budget will not re-judge cached
    truncated prompts.
- MuSiQue source data in place (runbook step 0). Tests pass:
  `.venv/bin/python -m pytest tests/ -q`.

### Commands (as run on 2026-11-22)

```sh
python -m src.run_experiment --audit --workers 8     # --n defaults to 4000
# stopped by an external spend watcher at $25.09; resumed with:
python -m src.run_experiment --audit --resume-audit --workers 8
```

`--workers 8` is the runbook value. The value actually used was not recorded
(*assumed*).

### Verify

```sh
cat src/data/CURRENT_AUDIT                          # audit_20261122-035722
cat src/data/audit_20261122-035722/pairs_fingerprint.json
#   undersized: false; hard.shortfall: 0; note judge.max_tokens and audit_cost_usd
A=src/data/audit_20261122-035722
python -m src.pairs.inspect --pairs $A/dev_pairs.jsonl $A/heldout_pairs.jsonl \
  --audit-log $A/audit_verdicts.jsonl --out $A/construction_review.json --sample 15
```

Expected `pairs_fingerprint.json` `sha256`: `6380280b…`.

The construction review contains pair text, so it stays in the gitignored audit
directory. After freezing, the 30-pair manual audit (runbook step 3) is still
required before any claim.

## B4. Manual audit

*Formerly `docs/execution_docs/manual-audit.md`.*

**Manual audit (30 dev pairs): reproduction**

Implements the runbook step 3 manual audit for a frozen set. The procedure is
offline and costs $0. Expect about 1–1.5 h per rater, plus about 15 min for the
rejection skim.

### Prerequisites

- A frozen audit directory, `src/data/audit_<v>/`, containing `dev_pairs.jsonl`.
- `construction_review.json` in that directory, produced by
  `python -m src.pairs.inspect ... --out <audit_dir>/construction_review.json`.
  See `B3`.

### Commands

```sh
A=src/data/audit_20261122-035722
# 1. Seeded sample: 30 pairs stratified to the set's hard share. Refuses to overwrite.
python scripts/manual_review_sheet.py $A --make-sample
# 2. Blind page, for independent raters
python scripts/manual_review_sheet.py $A --out review_blind.html
# 3. Optional: page pre-filled with a draft rater's labels, for verification
python scripts/manual_review_sheet.py $A \
  --draft $A/manual_review/draft_labels_claude.json --out review_with_draft.html
```

Outputs are written to `$A/manual_review/`. That directory is gitignored
because it contains pair text, so share it out of band like the pairs.

Open a page in a browser. Answers auto-save in the browser. The two download
buttons export:
- `pair_id, rater, q1..q4, clean, note, changed_from_draft`;
- the rejection CSV.

### Sample design

`dev_pairs.jsonl` lists hard pairs first, so its first 30 lines are not a
random sample. The script draws `round(30 × hard share)` hard pairs and the
rest easy, using seed 20261123, then shuffles them. For
`audit_20261122-035722` that is 8 hard and 22 easy pairs. The sample is
recorded in `sample.json`.

### Rating

The four questions and the clean rule are those in runbook step 3.

Pre-filled ("draft") labels anchor the reviewer. If a draft is used, the paper
must say so ("labels drafted by an LLM and verified by author X"). At least one
rater should then use the blind page, so agreement can be reported between
independent labels.

Record results as a new dated entry in Part B of docs/RESULTS.md.

## B5. Trial-pair pilot

*Formerly `docs/execution_docs/trial-pair-pilot.md`.*

**Early pilot on the trial pairs (parallel with the production audit)**

**Purpose:** a screen for agent-side problems while the production audit
runs: floor or ceiling, inert interventions, the exhausted rate at 15 vs 8
turns, and the gap between strict and lenient scoring. Agent behavior does not
depend on the audit, so this does not need to wait for it.
**Not a result.** These are the 16 trial pairs from `audit_20261119-184320`,
built before the candidate-supply fixes. Nothing here goes in the paper as an
estimate, and calibration/held-out never use these pairs.

**Cost (measured, corrected 2026-11-21):** about **$0.0025 per episode**, i.e.
**$0.04–0.12 per 32-episode run**. The 12-run, 384-episode two-model pilot cost
**$0.95** (DeepSeek $0.46, GLM $0.49), within the original estimate of
$1.5–2.5. Episodes at cap 15 use about 13k–39k input tokens.
Compute spend with `python -m src.eval.cost results/pilot/*.jsonl`. **Never sum
the `total_cost_usd` column:** it is the client's running total, and summing it
produced the earlier, wrong figure of "$0.03–0.13 per episode, ~10× the
estimate, $20–22 for the pilot" (see Adaptations).
**Runtime (estimated):** about 5–10 min per run with `--workers 8`.

### Prerequisites
- Branch `fix/pilot-readiness-2026-11-19` (or `main` after it merges), with the
  commit checked out and no local edits: results record `git_commit`.
  *(Met 2026-11-20: main at `8eadc36`, clean tree.)*
- `.env` with `SAIL_API_KEY`, `SAIL_BASE_URL`, `SAIL_MODEL` (DeepSeek primary),
  `SAIL_PRICE_IN/OUT`. *(Met; the post-fix smoke re-run passed on both models —
  see `RESULTS.md B11`.)*
- The trial audit directory `src/data/audit_20261119-184320/` (gitignored; copy
  it from the teammate who ran it). It must contain `dev_pairs.jsonl` and
  `pairs_fingerprint.json`. *(Met on the pilot machine.)*

### Steps
```sh
# 0. Point the run side at the trial set (if no audit has finished here yet).
cat src/data/CURRENT_AUDIT 2>/dev/null || echo 20261119-184320 > src/data/CURRENT_AUDIT

# 1. Primary model (DeepSeek from .env): 5 policies at the pilot cap (15), plus standard at 8.
for p in standard confidence evidence evidence_record scratchpad; do
  python -m src.run_experiment --pilot --policy $p --max-turns 15 --workers 8 | tail -2
done
python -m src.run_experiment --pilot --policy standard --max-turns 8 --workers 8 | tail -2

# 2. Second model (prices keep cost accounting right).
export SAIL_MODEL=zai-org/GLM-5.3-Flash SAIL_PRICE_IN=0.08 SAIL_PRICE_OUT=0.28
for p in standard confidence evidence evidence_record scratchpad; do
  python -m src.run_experiment --pilot --policy $p --max-turns 15 --workers 8 | tail -2
done
python -m src.run_experiment --pilot --policy standard --max-turns 8 --workers 8 | tail -2
unset SAIL_MODEL SAIL_PRICE_IN SAIL_PRICE_OUT

# 3. Full-context control (no tools; whole pool in the prompt), both models.
python -m src.run_experiment --full-context --split dev --allow-untracked
SAIL_MODEL=zai-org/GLM-5.3-Flash SAIL_PRICE_IN=0.08 SAIL_PRICE_OUT=0.28 \
  python -m src.run_experiment --full-context --split dev --allow-untracked
```
Pilot `--n` defaults to 20, so all 16 trial pairs run. Every pilot writes
`results/pilot/<policy>_dev_<model>_<ts>_<id>.jsonl`.

**Interaction with the production audit:** the audit repoints `CURRENT_AUDIT`
only after it finishes. A pilot started after that fails loudly ("--pairs does
not match the frozen dev set") instead of mixing sets. If that happens, run the
remaining commands with
`--pairs src/data/audit_20261119-184320/dev_pairs.jsonl` after resetting
`echo 20261119-184320 > src/data/CURRENT_AUDIT`, then point `CURRENT_AUDIT`
back at the new audit.

### What to read in the output
The second-to-last line is `pilot_summary`; the last line is engagement.
| Field | Look for |
|---|---|
| `by_condition.available.success_rate` vs `success_rate_lenient` | A large gap means wording still fails strict scoring |
| `by_condition.*.categories.exhausted` | How often the cap decides; compare cap 8 with cap 15 for standard |
| `both_decisions_rate` vs `both_decisions_rate_exhausted_as_abstain` | A large gap means the budget, not recognition, wins missing twins |
| `relation_engaged_rate` (evidence, evidence_record) | ≥ 0.5 proposed threshold |
| `report_turn_rate` (confidence) | ≥ 0.8 proposed threshold |
| `forced_abstain_rate` | Forced stops on available twins mean premature abstention risk |

Then apply the go/no-go criteria in
`RESULTS.md B1` (n=16 makes this a screen,
not an estimate), and read about 5 traces per policy:
`python -m src.eval.render_trace results/pilot/<file>.jsonl --pairs src/data/audit_20261119-184320/dev_pairs.jsonl | less`.
Record findings as a new dated entry in Part B of docs/RESULTS.md.

### Adaptations
- 2026-11-20: pilot cap changed 8 → 15, with the probe at 8 (spec amendment 2026-11-20 A).
  Optional now: the production audit (1–3 h) yields real dev pairs the same day.
- 2026-11-20 (evening): first DeepSeek runs measured $0.03–0.07 per episode
  (~10× the original estimate). Cost section updated with measured numbers;
  the full two-model pilot projects to about $20–22.
  **Corrected 2026-11-21:** those figures summed the per-row running total
  `total_cost_usd`, overstating spend about 25×. The recomputed pilot cost is $0.95
  (`python -m src.eval.cost`). Rows now carry `episode_cost_usd`.

## B6. Held-out analysis (offline)

*Formerly `docs/execution_docs/heldout-analysis.md`.*

**Held-out comparisons, Holm, analysis, trace tally, spend (offline)**

This doc reproduces every number in
[RESULTS.md B28](RESULTS.md#b28-2026-11-26-held-out-matrix).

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

### 1. Paired comparisons vs standard (one per model and arm)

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

### 2. Holm within each model (3 contrasts per family)

```sh
python -m src.eval.contrasts results/compare/${DS}_*_vs_standard.json  --out results/contrasts/holm_heldout_${DS}.json
python -m src.eval.contrasts results/compare/${GLM}_*_vs_standard.json --out results/contrasts/holm_heldout_${GLM}.json
```

### 3. E5.1 / E5.2 analysis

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

GLM-5.3-Flash's closed-book file (`20261124-191819`) has 2 error rows (p0145,
p0550). The team decided 2026-11-27 to exclude them from the covariate
(METHODS amendment 2026-11-27, RESULTS B33). Name them explicitly; any other
error row is still refused:

```sh
python -m src.eval.analysis --pairs $P --out results/analysis/heldout_20261127_cb_glmflash \
  --closed-book results/closed_book/20261124-191819_${GLM}.jsonl \
  --closed-book-exclude p0145 p0550 \
  --results results/standard_heldout_${GLM}_20261126-120311_04211df3.jsonl \
            results/evidence_heldout_${GLM}_evpatience6_20261126-130203_e5e769e2.jsonl \
            results/evidence_record_heldout_${GLM}_20261126-135746_e008b4d3.jsonl \
            results/confidence_heldout_${GLM}_thresh0.5_20261126-151104_472ecbd8.jsonl
```

### 4. Trace tally (GLM evidence_record review)

```sh
python scripts/heldout_trace_tally.py \
  results/evidence_record_heldout_${GLM}_20261126-135746_e008b4d3.jsonl \
  results/standard_heldout_${GLM}_20261126-120311_04211df3.jsonl \
  results/evidence_record_heldout_${DS}_20261126-111829_52be2b22.jsonl
python -m src.eval.render_trace results/evidence_record_heldout_${GLM}_20261126-135746_e008b4d3.jsonl \
  --pairs $P --pair p0450 --condition missing --max-chars 160
```

The other traces reviewed were p0489, p0502, p0689, p1022, p1358 and p1617, plus
p0450, p1022 and p1617 under GLM standard.

### 5. Spend

```sh
python -m src.eval.cost results/*_heldout_*.jsonl
```

The total is $11.90 over 9 runs. Each episode's spend is in `episode_cost_usd`.
Never sum `total_cost_usd`, which is a running total.

## B7. Generalization extension

*Formerly `docs/execution_docs/generalization-extension.md`.*

**Generalization extension: GLM-5.3 and gemma-4-31B (live, tracked)**

This doc runs the pre-registered extension: the spec amendment of 2026-11-26 in
[METHODS.md A2](METHODS.md#a2-run-readiness-amendment-and-later-amendments-2026-11-18-to-2026-11-26-wins-over-a1).

- **Spend:** projected $40–75 in total, with a hard stop at $150. Check spend
  after every run.
- **Runtime:** about 40–80 min per held-out run at `--workers 8`. GLM-5.3 is a
  reasoning model and may be slower.
- **Agent code:** unchanged (`code_sha256` 5e4d4255bc31). Do not merge any
  change to `src/agents` or `src/env` until Stage B finishes.

### 0. Setup (each terminal)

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

### Stage A: diagnosis on dev (projected $5–9)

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

### Stage B: held-out test (projected $30–60)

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

### Closed-book covariate (cents)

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

### Push and shut down

```sh
git checkout -b results/generalization-stage-b
git add results/*_heldout_zai-org-glm-5-3_* results/*_heldout_google-gemma-4-31b-it_* \
        results/summary_*_heldout_zai-org-glm-5-3_* results/summary_*_heldout_google-gemma-4-31b-it_* \
        results/closed_book/*_zai-org-glm-5-3.* results/closed_book/*_google-gemma-4-31b-it.*
git commit -m "results: generalization Stage B held-out + closed-book"
git push -u origin HEAD
pgrep -fl "run_experiment|closed_book|smoke_test" || echo "nothing running"
```

### Offline analysis after Stage B ($0)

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
follow [B6](#b6-held-out-analysis-offline).

## B8. Offline trajectory-signal analysis (offline, $0)

*Added 2026-11-27; revised to v2 the same day (see RESULTS B31). Spec:
`docs/superpowers/specs/2026-11-27-offline-learned-policy-design.md`. Plan:
`docs/superpowers/plans/2026-11-27-learned-policy-analysis.md`.*

**Exploratory, post-hoc analysis of already-logged runs. $0, no live phase.**
No model, judge or container calls. No change to `src/agents/`, `src/env/` or
`src/run_experiment.py`; fingerprint `5e4d4255bc31` stays valid. Results are
never hypothesis evidence.

**Question.** Before the agent commits, does its trajectory separate the
missing twin from the available twin, and from which turn? Does a learned
feature combination beat the cell's hand-set stopping signal? How
forecastable is success? Does a learned abstain-early stopping policy, scored
exactly by replaying the logs, improve joint success over the logged arm?

**Cells (never pooled).** Each cell trains on its dev file and is evaluated
once on its held-out file:
- DeepSeek × evidence p6;
- DeepSeek × confidence 0.5;
- GLM-5.3-Flash × evidence p6;
- GLM-5.3-Flash × confidence 0.5;
- gemma-4-31B-it × standard.

GLM-5.3 (set aside 11-27) and the full-context controls are out of scope.

**Refusals you may hit (by design):**
- train and eval runs whose model, policy, gate values, `max_turns` or
  `code_sha256` differ;
- a train split other than `dev`, or an eval split other than `heldout`;
- overlapping pair IDs;
- an existing `--out`.

Held-out is evaluated once. Do not rerun into a new directory to "try again"
after seeing results.

### Commands

Entry point: `python -m src.eval.twin_signal {cell,reliability}`. Every
command is offline ($0). First run: 2026-11-27, outputs in
`results/analysis/twin_signal_20261127/` (RESULTS B32).

**Run these in bash, not zsh.** The `cell()` helper relies on `ls $2`
expanding a glob held in a variable; zsh (the macOS default shell) does not
glob-expand unquoted variables, so every `ls` fails. Use `bash` or wrap each
block in `bash -c '…'`. Check that each glob lists exactly one file first; if
one lists more, stop and pick the file named in RESULTS B28/B30, recording the
choice in the results entry.

**Step 1: the five cells.**

```sh
A=src/data/audit_20261122-035722
D=results/analysis/twin_signal_$(date +%Y%m%d)
DS=deepseek-ai-deepseek-v4-1-flash-1017; GF=zai-org-glm-5-3-flash; GE=google-gemma-4-31b-it
cell() {  # name dev-glob heldout-glob
  python -m src.eval.twin_signal cell --train $(ls $2) --train-pairs $A/dev_pairs.jsonl \
    --eval $(ls $3) --eval-pairs $A/heldout_pairs.jsonl --out $D/$1
}
cell deepseek_evidence   "results/pilot/calibration_${DS}_evidence_*_6.jsonl"     "results/evidence_heldout_${DS}_evpatience6_*.jsonl"
cell deepseek_confidence "results/pilot/calibration_${DS}_confidence_*_0.5.jsonl" "results/confidence_heldout_${DS}_thresh0.5_*.jsonl"
cell glmflash_evidence   "results/pilot/calibration_${GF}_evidence_*_6.jsonl"     "results/evidence_heldout_${GF}_evpatience6_*.jsonl"
cell glmflash_confidence "results/pilot/calibration_${GF}_confidence_*_0.5.jsonl" "results/confidence_heldout_${GF}_thresh0.5_*.jsonl"
cell gemma_standard      "results/standard_dev_${GE}_*.jsonl"                     "results/standard_heldout_${GE}_*.jsonl"
```

Each cell directory holds `provenance.json`, `model_missing.json`,
`model_success.json`, `heldout_by_turn.json` (Q1 + Q2), `q3_by_turn.json`,
`concordance.json`, `categories.json` and `abstain_policy.json` (Q4). About
20–60 s per cell.

**Step 2: section C.**

```sh
python -m src.eval.twin_signal reliability \
  --results $(ls results/confidence_heldout_${DS}_thresh0.5_*.jsonl) \
            $(ls results/confidence_heldout_${GF}_thresh0.5_*.jsonl) \
            $(ls results/confidence_heldout_${GE}_thresh0.5_*.jsonl) \
  --pairs $A/heldout_pairs.jsonl --out $D/reliability.json

python -m src.eval.analysis \
  --results results/{standard,evidence,confidence,evidence_record}_heldout_${DS}_*.jsonl \
            results/standard_heldout_${GF}_2*.jsonl \
            results/{evidence,confidence,evidence_record}_heldout_${GF}_*.jsonl \
            results/{standard,evidence,confidence}_heldout_${GE}_*.jsonl \
  --pairs $A/heldout_pairs.jsonl \
  --closed-book results/closed_book/20261124-163350_${DS}.jsonl \
                results/closed_book/20261127-030953_${GE}.jsonl \
  --out $D/consolidated/
```

`standard_heldout_${GF}_2*` excludes the `_max_turn8` variant; the `${GF}_`
globs exclude GLM-5.3 (non-Flash). The `--results` globs must expand to
exactly 11 runs. Only clean closed-book files are passed: the GLM-5.3-Flash
file (`20261124-191819`) has 2 error rows (p0145, p0550). B32 ran before the
2026-11-27 decision to exclude them, so it is not in this command. To include
it now, add the file with `--closed-book-exclude p0145 p0550` (see B6). `analysis` refuses mixed or invalid inputs;
never work around a refusal.

**Post-hoc checks (checkpoint A; turn-cap baseline, hard-vs-easy Q1,
commit-now headroom).** Run after the five cells exist. The script reads each
cell's run files from its `provenance.json`, checks their sha256, and refuses
if a refit differs from the saved model:

```sh
python scripts/twin_signal_posthoc.py --dir $D \
  --dev-pairs $A/dev_pairs.jsonl --heldout-pairs $A/heldout_pairs.jsonl \
  --out $D/posthoc_checkpoint_a.json
```

### Live phase: deploy the composite gate (step 14f; team go 11-27)

Added 2026-11-27. The learned gate deploys as a **composite over a logged
arm**, not a standalone policy: `--gate-model <cell dir>` with
`--policy standard|confidence|evidence`. The harness fires a forced
abstention at the first completed non-terminal turn where P(missing) ≥ τ
(the B32 Q4 composite, evaluated live). This changes `src/agents/harness.py`
→ **new fingerprint**; comparisons against the logged arm are
cross-fingerprint and exploratory only.

**Precondition (offline, $0, required before any live gate run):**

```sh
python scripts/gate_fidelity.py    # must print FIDELITY: PASS
```

It proves the deployed gate object fires on exactly the episodes and turns
the B32 Q4 replay recorded, over all five cells, and reproduces the saved
joint-success counts. The same check runs in CI
(`tests/test_gate_fidelity.py`).

**Live run (one cell, e.g. glmflash_evidence — the strongest offline: RD
+11.6 pp, mid-p 2.8e-6):**

```sh
# shell env: no SAIL_MAX_TOKENS / SAIL_REASONING_EFFORT left over from
# closed-book repairs (workplan rule 6a)
unset SAIL_MAX_TOKENS SAIL_REASONING_EFFORT
env $(grep -E '^(SAIL_BASE_URL|SAIL_API_KEY|WANDB_API_KEY|WANDB_ENTITY)=' .env | tr '\n' ' ') \
  python -m src.run_experiment --policy evidence --evidence-patience 6 \
    --split heldout --pairs src/data/audit_20261122-035722/heldout_pairs.jsonl \
    --max-turns 15 --workers 8 \
    --gate-model results/analysis/twin_signal_20261127/glmflash_evidence
```

The run name and results stem carry a `gatelearned` tag, so they cannot
collide with the plain arm's artifacts. `run_config` records
`gate_model_sha256` and `gate_tau`.

**Comparison vs the logged arm (exploratory only):**

```sh
env $(grep -E '^(SAIL_BASE_URL|SAIL_API_KEY|WANDB_API_KEY|WANDB_ENTITY)=' .env | tr '\n' ' ') \
  python -m src.run_experiment --compare \
    --compare-a results/evidence_heldout_zai-org-glm-5-3-flash_evpatience6_20261126-130203_e5e769e2.jsonl \
    --compare-b results/evidence_heldout_zai-org-glm-5-3-flash_evpatience6_gatelearned_<stamp>_<hash>.jsonl \
    --pairs src/data/audit_20261122-035722/heldout_pairs.jsonl \
    --allow-cross-fingerprint --cross-fingerprint-ack \
    --out results/compare/glmflash_evidence_gate_vs_logged.json
```

The payload is stamped `exploratory_cross_fingerprint: true` and
"never hypothesis evidence". Holm across gate contrasts is **not** valid
pre-registered evidence — report it as exploratory, beside checkpoint A's
turn-cap parity caveat (RESULTS B32).

**Refusals you may hit (by design):** `--gate-model` with
`--audit/--full-context/--pilot/--calibrate/--compare`; with a policy other
than standard/confidence/evidence; a spec dir lacking
`model_missing.json`/`abstain_policy.json`; a τ of None (the cell's dev chose
never-fire — nothing to deploy); `--allow-cross-fingerprint` without
`--cross-fingerprint-ack` or vice versa; a cross-fingerprint compare where
anything other than the code digest differs.

**Budget:** held-out gate runs cost the same per episode as their logged arm
minus saved turns (the gate only shortens episodes). The five-cell sweep
would be ~$4–6 at the B32-projected rates; the team decision of 11-28
(start early) covers the cells the team names.

**Still deferred:** per-episode policy selection and RL on the stopping
controller. ~~`standard_v2`~~ (ran 11-28 as B42 — the dev-derived prompt
recovers only ~1/3 of the gate's missing-side gain). Checkpoint A is now
**refuted live** (B41): a turn cap matches the learned abstention only if
exhausted episodes are scored as abstentions, a convention a deployed agent
cannot use.
