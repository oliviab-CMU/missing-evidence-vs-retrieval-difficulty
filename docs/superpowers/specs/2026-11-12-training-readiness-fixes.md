> Historical specification. Mechanics and run procedures amended by [2026-11-13 ablation readiness](2026-11-13-ablation-readiness.md), which takes precedence where they differ.

# Training-Readiness Fixes — Design Spec

**Date:** 2026-11-12
**Status:** Approved (user chose recommended options for the two open forks: serve one
model per `modal serve`; judge enforcement as hard error with an override flag)
**Relation to prior specs:** Amends operational/CLI behavior only. Does not change
policy mechanics (§6 of the 11-09 spec) or the audit gates' definitions (§5); it adds
enforcement, an extra descriptive metric, and configuration plumbing.

## Problem

A pre-training review of the framework found no correctness bugs but eight issues that
would either stop a run, corrupt/overspend it, or undermine the writeup:

1. The Modal vLLM server disables tool calling (`enable_auto_tool_choice=False`,
   `tool_call_parser=None`), so a served model returns plain text and every episode
   ends `exhausted`. It reads as "the model cannot search" instead of a config error.
2. `--full-context` writes to the same path as a real episode run and executes before
   `resolve_tracking`, so it clobbers results and bypasses the untracked-run guard.
3. The model is never sent `temperature`, `max_tokens`, or `seed`; the `seed` in run
   names/traces only drives local RNG. Runs tagged `seed42` are not reproducible.
4. One bad response (e.g. a permanent context-length 400) aborts the entire multi-hour
   run with no summary; tool-result context grows unbounded.
5. Success is strict normalized exact-match; "Paris, France" ≠ "Paris" undercounts.
6. `--pilot`/`--calibrate` are documented to run "before the freeze" but read
   `src/data/dev_pairs.jsonl`, which only exists after `--audit`.
7. `--n` is silently ignored on the main path; the Modal runner defaults `n=20`, so a
   stray `modal run` runs a truncated set while looking like a full one.
8. Judge/agent separation is warn-only, so the circularity under study can slip through.

## Decision 1: model + tool-call parser registry (env, multiple entries)

Model names and parsers are configuration, not constants. Each provider gets one
comma-separated env var of `id[:parser]` entries:

```
MODAL_MODELS="Qwen/Qwen3.5-9B:hermes,Llama-3.1-8B:llama3_json"
```

The same `<PREFIX>_MODELS` form applies to `SAIL` and `FIREWORKS`.

New module `src/agents/model_registry.py`:

- `parse_models(raw: str) -> list[ModelSpec]` where `ModelSpec` is a dataclass
  `(id: str, parser: str)`. Empty entries ignored. An entry without a parser
  raises `ModelRegistryError` naming that entry (parsers are required — a tool-calling
  model served without a parser is exactly the silent failure being fixed).
- `models_from_env(prefix: str) -> list[ModelSpec]` reads `<PREFIX>_MODELS`.
- `resolve(prefix: str, model_id: str | None) -> ModelSpec`: explicit id must be a
  registry entry (error listing valid ids otherwise); `None` selects `<PREFIX>_MODEL`
  if set, else the first registry entry. Errors are actionable.

**Serving (`modal/serve_vllm.py`).** The `MODEL_ID` constant and the hand-built
`argparse.Namespace` stay, but `model`, `enable_auto_tool_choice=True`, and
`tool_call_parser=<parser>` are populated from the registry. A single `modal serve`
serves **one** model, selected by `MODAL_SERVE_MODEL` (default: first `MODAL_MODELS`
entry). The app is named `serve-<slug>` so multiple models can be served from
separate `modal serve` invocations without name collisions. This keeps one container
(one GPU) per serve session; serving all entries at once would start N containers and
spend N× the credits.

**Running.** The run side does not need the parser (the server parses responses), so
`LLMConfig` is unchanged in this respect; it continues to select the model via
`--model` / `<PREFIX>_MODEL`. When `<PREFIX>_MODELS` is set, `run_experiment.py`
validates that the selected model id is a registry entry and exits with an actionable
error otherwise — one source of truth for valid ids without threading the parser
through the client.

## Decision 2: sampling parameters from env, tracked in wandb

`LLMConfig` gains `temperature: float = 0.0`, `max_tokens: int = 1024`,
`api_seed: int | None = None`, read from `<PREFIX>_TEMPERATURE`,
`<PREFIX>_MAX_TOKENS`, `<PREFIX>_SEED`. `LLMClient._raw_chat` always sends
`temperature` and `max_tokens` (they have concrete defaults) and sends the provider
seed only when configured. Defaults are chosen so a model is deterministic-ish and
completions are bounded; `max_tokens` also caps per-call cost.

Tracking: the three values are written into `ctx.config` unconditionally (so wandb
config records them even at default), and become run-name variant tags when non-default
(`temp0.7`, `maxtok2048`, `apiseed42`) so runs differing only in sampling are
distinguishable. `--seed` continues to seed local RNG (pair sampling, bootstrap); the
provider seed is sent best-effort from `<PREFIX>_SEED` because many providers ignore it.

## Decision 3: `--full-context` is guarded and cannot clobber episode results

The full-context branch moves **below** `resolve_tracking`, so it obeys the
untracked-run guard and the degraded-wandb re-check. Its output path is forced to
`results/<stem>_fullcontext.jsonl` (see Decision 9 for `<stem>`); `--out` still
overrides. It logs a summary
(`n`, `leakage_rate`, `refused_rate`) to wandb before finishing. It can never write to
the episode-results path.

## Decision 4: per-episode isolation and a tool-result size bound

`run_episodes` wraps each `harness.run_episode` call in `try/except Exception`. On
failure it synthesizes
`{"action": "error", "reason": str(e), "turns": 0, "trace": [], "engagement": None}`,
records the episode (so the JSONL row and the counter still exist), and continues.
`classify_episode` returns category `"error"` for `action == "error"`. A failed episode
counts as a non-success; the run completes and the summary shows how many errored.

`read` tool output is truncated to `MAX_TOOL_RESULT_CHARS` (env, default 8000) with an
explicit `[... truncated]` marker; `search` already truncates to 200 chars/snippet.
History trimming is **out of scope** (documented limitation); the bound plus
`max_tokens` keeps a turn's growth finite, but a very long episode can still approach
the context limit.

## Decision 5: lenient answer metric alongside strict

`answer_check.answers_match_lenient(prediction, gold, aliases) -> bool`: normalized
word-boundary containment in either direction, requiring the shorter normalized string
to have length ≥ 2 (mirrors the `gold_leak` guard against single-character aliases).

`classify_episode` computes both: `success` (strict, unchanged, primary) and
`success_lenient` (new field). `report.aggregate` adds `success_rate_lenient` per
condition; `cross_policy` can emit the same paired CI on `success_lenient` (labeled
descriptive). Strict remains the headline in all reporting. `full_context` leakage
stays **strict** (conservative: lenient matching would over-flag leakage).

## Decision 6: `--n` is honored on every path

`--n` slices the loaded pairs on main and `--full-context` paths (pilot/calibrate
already slice). Default `None` means "all pairs" for **main and full-context**;
`--audit` keeps its `1400` candidate default (it sizes pair *construction*, not a
results slice) and pilot/calibrate keep their `20`. A startup line prints
`running N of M pairs`. The Modal runner's `n` parameter defaults to `None` (all), so
a stray `modal run` cannot silently truncate.

## Decision 7: pilot ordering is audit → pilot → main

`_pilot`/`_calibrate` keep reading `--pairs` (default `src/data/dev_pairs.jsonl`,
which `--audit` writes). When the file is missing they exit with an actionable message:
"pairs file not found: run --audit first, or pass --pairs". README and AGENTS.md are
updated to state the audit-first order explicitly (audit is the data decision; the
pilot is an engagement check that spends agent credits).

## Decision 8: judge separation is enforced

`--audit` exits with an error when `JUDGE_*` is unset/incomplete **or** when the
resolved judge model names the same model as the agent, unless
`--allow-shared-judge` is passed. Model identity is compared **after
normalization** (`_same_model`): case, separator style, whitespace, and a provider
path prefix are ignored, so `Qwen/Qwen3.5-9B` and `qwen3_5_9b` are the same model.
A raw string comparison would let a same-family judge through while looking
configured. With the flag it proceeds, prints the existing warning, and records
`judge_shared: true` (plus the model string) in the fingerprint so the frozen
set's provenance is honest. This prevents auditing a frozen set with the same
blindspots the study is about.

## Decision 9: run-integrity gates (follow-up review)

A second pre-training survey found six ways a run could silently produce a
usable-looking but wrong artifact. All are refusal-or-label fixes; none change
policy mechanics.

**Artifacts carry policy, split, model, and non-default params.** Two runs that
differ only in model or in a stopping/sampling parameter must not share a
results path. `RunContext.artifact_stem` is
`<policy>_<split>_<model-slug>_<variant tags>`, and default output paths are
`results/<stem>.jsonl` / `results/<stem>_fullcontext.jsonl` /
`results/summary_<stem>.json`. `run_id` is `<stem>_<timestamp>`; the wandb
`run_name` stays model-free because the wandb project is already per-model.
`runs/<run_id>/meta.json` is disambiguated with a numeric suffix if a same-second
launch would collide. `--pilot`/`--calibrate` filenames embed the model slug for
the same reason.

**`--split` and `--pairs` must agree.** `--pairs` defaults to the dev file
regardless of `--split`, so a heldout run could silently evaluate dev pairs and
label the output heldout. Every pair's `split` field must equal `--split`;
otherwise the run exits before any episode starts.

**The frozen digest is verified before episodes.** `pairs_fingerprint.json`
carries per-split sha256 digests (`split_sha256`) computed over the unsliced
frozen lists, order-independent. `--pairs` must match the digest for `--split`;
a mismatch exits and suggests re-running `--audit` (which spends judge credits)
or pointing `--pairs` at the frozen file. Fingerprints written before per-split
digests existed are still accepted (the split-field check alone applies), so no
one is forced into a re-audit. The digest is checked **before** `--n` slicing:
`--n` is a view of the frozen set, not a new one.

**A streak of episode errors aborts the run.** Per-episode isolation
(Decision 4) means a wrong key or an unloaded model turns *every* episode into a
recorded error. Reporting that as 0% success would launder an operational
failure into a finding. After `max_consecutive_errors` (default 5) consecutive
`action == "error"` episodes, `run_episodes` raises `EpisodeErrorStreak`; the
CLI prints an actionable message to stderr and exits 2 (pilot/calibrate: nonzero
`SystemExit`), and the tracker still finishes in the `finally` so the wandb run
closes. Rows written before the abort stay on disk for diagnosis. The streak
resets on any non-error episode, so occasional transient failures still pass.

**The evidence record replaces its previous message.** The record is current
environment state, not conversation history. Injecting it with `messages.append`
each turn left one stale copy per turn in the context. The harness now keeps
exactly one record message, at the end of the context immediately before each
model call, replacing the previous render in place. Earlier turns therefore never
accumulate outdated records, and the model always sees the current state.

## Non-goals

- No changes to policy mechanics, audit gate definitions, pair construction, or the
  twin schema.
- No history trimming / summarization of the ReAct transcript.
- No AURC curves or multi-seed batch orchestration.
- No real API calls, container starts, or credit spend in this work.

## Testing

Mirror test file per module touched, FakeLLM doubles only, no network. New tests:
registry parsing/resolution/errors (single, multiple, missing parser, unknown id);
sampling params reach `_raw_chat` and appear in config/run-name tags; full-context
path is guarded, writes the `_fullcontext` path, and never the episode path;
per-episode error isolation (one failing episode does not abort the loop and is
counted as `error`); `read` truncation; lenient vs strict matching incl. single-char
guard; `--n` slicing on main and full-context; pilot missing-pairs error; judge
enforcement (unset / same-model error, `--allow-shared-judge` proceeds + fingerprint
flag). Existing 220 tests keep passing.
