# Model-call performance: no greedy truncation re-ask, one retry layer, `--workers` for controls (2026-11-24)

## Purpose
Closed-book and full-context runs were slow: 73–88 min for 350 sequential
closed-book calls, and a GLM closed-book run at `SAIL_MAX_TOKENS=32768` was
still going after more than an hour. Review of the call path found four causes
in the implementation, on top of the run settings (budget, model):

1. **Wasted truncation re-ask.** After `finish_reason='length'`, `chat` re-sent
   the identical request. At temperature 0 this almost always truncates again,
   so every looping call cost two full-budget generations. GLM closed-book at
   8192 truncated on 22/350 calls. Those calls alone account for an estimated
   ~360k of ~0.6–1.0M output tokens (**estimated** from per-row cost at
   $0.22/M out; the first attempts were not recorded, see 4).
2. **Sequential controls.** Episodes and the audit had `--workers`; the
   closed-book and full-context controls made one call at a time.
3. **Nested retries.** The OpenAI SDK's own 2 retries (600 s read timeout) ran
   inside our 4-attempt loop, and timeouts count as transient, so one stalled
   call could take up to 4 × 3 × 600 s = 2 h.
4. **Under-counted spend.** Closed-book error rows recorded `last_cost_usd`
   (final attempt only), so a re-asked truncated call's first generation was
   not counted.

Not changed, but recorded: `reasoning_effort` (unset for GLM) bounds thinking,
but it changes model behavior. It is a run-config choice
(`<PREFIX>_REASONING_EFFORT`) and is now recorded in every `run_config`.

## Design
- `src/agents/llm.py`: `LLMConfig.truncation_retries` (None = automatic: 0 at
  temperature 0, else 1; env `<PREFIX>_TRUNCATION_RETRIES`) and `timeout_s`
  (env `<PREFIX>_TIMEOUT`, default 600). The client is built with
  `timeout=timeout_s, max_retries=0`. An explicit `chat(truncation_retries=)`
  still wins (the smoke test passes 0).
- `src/eval/parallel.py`: `map_in_order` (thread pool, input-order results,
  `on_result` serialized under a lock in completion order) and `call_cost`
  (per-thread spend).
- `src/eval/closed_book.py`: `--workers`. Per-row `cost_usd` is the
  per-thread delta across all attempts. `run_config` records `truncation_retries`,
  `timeout_s`, `reasoning_effort` and `workers`.
- `src/eval/full_context.py` + `src/run_experiment.py`: `--full-context
  --workers N` (the existing flag). Per-row `episode_cost_usd` is now a
  per-thread delta, so it stays correct under concurrency. `_run_config` adds
  `truncation_retries`, `timeout_s` and `reasoning_effort`. `--compare` refuses
  pairs of runs that differ in `truncation_retries` or `reasoning_effort`.
- Spec: amendment 2026-11-24 in `docs/superpowers/specs/2026-11-18-run-readiness.md`.

## Results
Offline only. 15 new regression tests (`tests/eval/test_parallel.py`,
`tests/agents/test_llm.py`, `tests/eval/test_closed_book.py`,
`tests/eval/test_full_context.py`, `tests/test_run_experiment_tracking.py`).
The 2 existing truncation-retry tests now set `temperature=None` explicitly (the
judge case they were written for). Of the new tests, 9 fail on the previous
code; the rest guard unchanged behavior or the new module. Full suite: 694
passed. No live run, so no wall-clock speedup is measured. Expected gains
(**projected**): roughly ÷N wall time for N workers, bounded by provider rate
limits (429s are retried, then become `error` rows), and at most half the
tokens on looping greedy calls.

## Interpretation
- With 0 re-asks at temperature 0, a call that would have truncated, been
  re-asked and then succeeded is now `truncated`. At temperature 0 that should be
  rare, but it is a behavior change for agent episodes too. Calibration and
  the held-out matrix have not run yet, so all primary runs will share the new
  default. Runs from before it (pilot, smoke) are not `--compare`-compatible
  with later runs (they were not already, by `code_sha256`).
- Use `--workers` with care for rate limits. Start with 4–8 and watch the
  `errors=` tally on the progress line. Any `error` row invalidates the
  control until rerun.

## Spend
$0 (code change).

## Adaptations
- Default truncation re-ask is now 0 at temperature 0 (was 1 everywhere).
- SDK-level retries disabled; `<PREFIX>_TIMEOUT` added.
- Closed-book and full-context accept `--workers`; JSONL rows are in completion
  order (the return value and summary are in input order).
- `run_config` gains `truncation_retries`, `timeout_s`, `reasoning_effort`
  (+ `workers` for closed-book). Closed-book error-row cost now includes all attempts.
