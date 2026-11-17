> Historical specification. Mechanics and run procedures amended by [2026-11-13 ablation readiness](2026-11-13-ablation-readiness.md), which takes precedence where they differ.

# Experiment Tracking & Provider Scaffolding Design

Date: 2026-11-09
Status: Approved (user approved design sections 1–4; spec review waived)

## Goal

Scaffold experiment tracking (wandb, team `missing-evidence-vs-retrieval-difficulty`) and multi-provider model access (Sail, Modal, Fireworks) into the existing MuSiQue paired-evaluation framework, without spending credits: nothing in this work starts containers or calls paid APIs. All scaffolding lands on a `config` branch.

## Non-goals (deferred)

Risk-coverage/AURC curves, time-to-abstain curves, utility sweep, token F1, support/citation checking. These metrics from the v2 proposal are out of scope for this pass.

## 1. Environment & secrets

- **`.env_template`** (committed): documents every variable with comments on who reads it and where to get the key. Ships with `MODAL_SECRET_NAME=` left **empty** (no project/user-specific names in committed files).
- **`.env`** (gitignored): the user's real keys. `WANDB_ENTITY=missing-evidence-vs-retrieval-difficulty` is the team; all per-model projects live under it.
- **Loading:** a stdlib-only `load_dotenv()` helper (key=value parser, no python-dotenv dependency) called at the top of `run_experiment.main()`. Real environment variables always win over `.env` values.
- **Sail/Fireworks:** read via the existing `LLMConfig.from_env(prefix)` (`<PREFIX>_BASE_URL/_API_KEY/_MODEL`).
- **Modal secrets:** one-time user CLI step (`modal secret create <name> WANDB_API_KEY=<key>`; `--from-dotenv .env` also supported per Modal docs). Modal scripts reference the secret by the name in the user's `.env` via `MODAL_SECRET_NAME`, resolved at deploy time (locally, before any remote execution). Missing `MODAL_SECRET_NAME` → clear error message. Each user picks their own name; scripts are workspace-agnostic.
- **Fireworks:** `FIREWORKS_BASE_URL=https://api.fireworks.ai/inference/v1`, `FIREWORKS_API_KEY` empty until a key exists. No provider-specific code; activates when the key is filled in.

## 2. Provider abstraction

All providers use the same env-prefix convention; the runner switches via the existing `--model-config SAIL|MODAL|FIREWORKS` flag.

| Provider | Prefix | Endpoint |
|---|---|---|
| Sail | `SAIL_*` | Sail OpenAI-compatible inference API |
| Modal | `MODAL_*` | User's own Modal vLLM endpoint (typically `http://localhost:8000/v1` via `modal serve`) |
| Fireworks | `FIREWORKS_*` | Fireworks OpenAI-compatible API |

- `LLMConfig.from_env` gets a friendly error ("copy .env_template to .env and fill it in") instead of a bare `KeyError`.
- New optional `LLMConfig.price` field: `<PREFIX>_PRICE_IN` / `<PREFIX>_PRICE_OUT` ($/1M tokens), `None` default. Per-call cost = `tokens_in × price_in + tokens_out × price_out`; unset prices → `cost_usd = 0` with `cost_known=False` recorded in the run config.
- `modal/serve_vllm.py`: GPU app serving a self-hosted model via vLLM's OpenAI-compatible server (documentation-grade scaffold; never executed in this work).
- `modal/run_experiment_modal.py`: runs the whole experiment inside Modal (job-runner pattern), wandb logging from inside the container using the named secret; image installs from `requirements.txt`.
- `modal/README.md`: setup docs (workspace setup, secret creation, serve/run commands).

## 3. Run identity & wandb naming (`src/tracking/run_context.py`)

- **Project per model — automatic:** sanitize the model string (lowercase, non-alphanumerics → `-`, collapse, trim), project = `<WANDB_ENTITY>/<sanitized-model>`. wandb auto-creates the project on first run. Handled purely from `<PREFIX>_MODEL`.
- **Run name:** `<policy>_<split>_<variant-tags>_<timestamp>` where timestamp is local run start `YYYYMMDD-HHMMSS`. Variant tags are auto-generated from non-default parameters (key-abbreviated, sorted: `patience2`, `thresh0.5`, `maxturns20`, `seed42`, `fullcontext`), so names reflect what differs without manual renaming. Identical-config re-runs are grouped in wandb by filtering on config, not name.
- **Run metadata:** resolved config (model, provider, seed, params, prompt-system version, git commit), wandb project/run name, price table → `runs/<run_id>/meta.json` (v2 proposal convention) and wandb `config`.

### Tracking guard (credit protection)

- wandb key present and usable → live tracking, no prompt.
- Key missing, or wandb init/log fails → prominent warning (episodes will spend provider credits while logging only locally) + interactive prompt "Proceed without wandb tracking? [y/N]", default **N**.
- Non-interactive contexts (no TTY, CI, Modal remote job) refuse to start unless `ALLOW_UNTRACKED=1` is set or `--allow-untracked` is passed. `modal/README.md` documents the env-var path.
- Local, wandb-free work (tests, dry runs, `WANDB_MODE=disabled`) proceeds without prompting; the guard protects credit-spending episode runs only.

## 4. Metrics & plumbing

- **`LLMClient`:** capture `tokens_in`/`tokens_out` from response `usage`; add per-call `last_cost_usd` and cumulative ledger (`total_tokens_in`, `total_tokens_out`, `total_cost_usd`) alongside existing `total_tokens`.
- **`Harness` trace entries:** gain `tokens_in`, `tokens_out`, `cost_usd`, `timestamp`, `model`, `seed` (v2 `A3` schema). Episode records gain `episode_id`, `model`, `seed`, `search_steps` (count of `search` tool calls), `total_cost_usd`.
- **Run outputs:** `runs/<run_id>/meta.json`; existing `results/<split>_<policy>.jsonl` + summary JSON gain model/seed/run-id fields per line (self-describing artifacts).
- **wandb logging (`src/tracking/wandb_tracker.py`):**
  - `wandb.init(project=entity/sanitized-model, name=run_name, config=resolved_config, tags=[policy, split, provider])`
  - Per-episode running counts at episode-granularity steps.
  - Run summary: `paired_recognition_rate`, `answerable_accuracy`, `premature_abstention` (renamed from `premature_refusal` at the log boundary), `unsupported_answers`, `budget_exhaustion`, `both_decisions_rate`, `mean_turns` per condition, `paired_ci` (mean_diff/lo/hi), `total_cost_usd`, `total_tokens_in/out`, `n_pairs`; per-condition breakdowns prefixed `available/` and `missing/`.
  - Results JSONL + summary JSON attached as a wandb artifact at run end.
  - `NullTracker` no-op when `WANDB_API_KEY` absent; `WANDB_MODE=disabled` respected.

### Error handling

- wandb failure mid-run → warn once, degrade to local-only logging; never crash a run already spending credits.
- `runs/<run_id>/` write failure → hard error before any episodes start.

## 5. Testing

Mirror test file per new module: naming/sanitization logic, NullTracker no-op, tracking-guard behavior (interactive + non-interactive), tokens/cost extraction from fake responses, per-turn trace fields, `.env` loader precedence. All 110 existing tests keep passing.

## 6. File inventory

```
.env_template                      # committed
.env                               # gitignored, user keys
.gitignore                         # ensure .env ignored
src/tracking/__init__.py
src/tracking/run_context.py        # run id, names, meta, guard
src/tracking/wandb_tracker.py      # WandbTracker + NullTracker
src/tracking/dotenv.py             # stdlib load_dotenv
src/agents/llm.py                  # usage/cost ledger (edit)
src/agents/harness.py              # trace fields (edit)
src/run_experiment.py              # wire tracking + guard (edit)
modal/serve_vllm.py
modal/run_experiment_modal.py
modal/README.md
tests/tracking/test_run_context.py
tests/tracking/test_wandb_tracker.py
tests/tracking/test_dotenv.py
tests/agents/test_llm.py           # extend (edit)
tests/agents/test_harness.py       # extend (edit)
```

## 7. Workflow constraints (from the user)

- All work on a branch named `config`, committed at logical points.
- No containers or compute started in Modal/Sail/Fireworks during this work; provider documentation followed only.
- Subagents used for implementation and independent review passes, including a final general review.
