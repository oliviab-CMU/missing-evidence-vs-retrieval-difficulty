# Judge cache + provenance fix — 2026-11-22

## Purpose

This doc implements the follow-ups listed in `production-audit-2026-11-22.md`
(on the unmerged branch `docs/production-audit-2026-11-22`). The production
audit `src/data/audit_20261122-035722` ran the judge (Kimi-K3.1-Pro) with
`JUDGE_MAX_TOKENS` unset. The code then used its 1024-token default. 353 judge
replies were truncated and failed closed as `llm_truncated`. The audit exposed
four defects:

1. `CachedJudge` cached the truncation marker. A re-run with a larger budget
   would therefore replay the truncation instead of judging the prompt again.
2. The cache key was `sha256([model, system, user])`, with no generation
   config. A reply produced at `max_tokens=1024` would be replayed at 2048.
3. Provenance gaps:
   - The fingerprint `judge` block lacked `reasoning_effort` and
     `use_max_completion_tokens`.
   - `judge_summary.json` said `"model": null, "config": {}` because
     `CachedJudge` did not forward `cfg` or `total_tokens`.
   - After `--resume-audit`, the summary counted only the resumed invocation
     (471 calls) and did not say so.
4. `--audit` did not show the effective judge config, so the 1024 default went
   unnoticed.

## Design

- **Truncation is never cached** (`src/pairs/judge_cache.py`). A truncated
  reply is still returned, so the gate fails closed as before. It is counted
  in `truncated_not_cached` and is not written to disk or kept in memory.
  Truncated records already on disk are skipped at load and counted in
  `skipped_truncated` (`skipped_truncated_on_load` in the fingerprint).
- **The cache key includes the generation config.**
  - The key is now `sha256([model, sorted(config), system, user])`, with
    config fields `temperature`, `max_tokens`, `api_seed`,
    `reasoning_effort` and `use_max_completion_tokens`.
  - The key leaves out the credentials and `base_url`, the prices (they only
    affect accounting) and `service_tier` (it changes latency and price, not
    the model).
  - Each new record also stores its `config`.
  - Entries written under the old scheme stay in `src/data/judge_cache.jsonl`,
    which is append-only and was not modified. They no longer match any key.
    This is intended, because they carry no record of the config that
    produced them.
- **Provenance.**
  - `CachedJudge` forwards `cfg` and `total_tokens`.
  - The fingerprint `judge` block now records `reasoning_effort` and
    `use_max_completion_tokens`.
  - `judge_cache` in the fingerprint now carries the truncation counters.
  - `judge_summary.json` gains `scope: "this_invocation"` and `resumed`, plus
    a `whole_audit` block. That block aggregates per-gate `verdicts`,
    `billed_calls` (verdicts that carry usage) and `total_tokens` over the
    full verdict log, including entries replayed from a resume.
  - In `whole_audit`, gate 1 is counted once per `pair_id`, because retried
    distractor attempts replay the gate-1 verdict together with its usage.
  - Candidates in flight at a crash never reach the log, so `whole_audit` is a
    lower bound.
- **Operational.**
  - `--audit` prints `audit judge: model=… max_tokens=… reasoning_effort=…
    temperature=… use_max_completion_tokens=…` to stderr before any spend. It
    never prints keys or the base URL.
  - It warns when `max_tokens < 2048`.
  - The runbook (step 3) and `.env_template` now set the validated config
    explicitly: `JUDGE_REASONING_EFFORT=high`, `JUDGE_MAX_TOKENS=2048` and
    `JUDGE_USE_MAX_COMPLETION_TOKENS=1`, with temperature unset. These values
    come from `trial-audit-postmortem-2026-11-17.md` and
    `execution_docs/trial-audit.md`.

## Results (offline tests only)

The full suite passes: 481 tests, all offline with fakes.

New regression tests:

- `tests/pairs/test_judge_cache.py`:
  - truncation is returned but not cached, and the next call judges the
    prompt again;
  - truncated records on disk are skipped and counted;
  - the key covers each generation-config field;
  - the config is read off `cfg` without credentials;
  - old-scheme entries miss.
- `tests/pairs/test_freeze.py`:
  - the summary records the model and config through `CachedJudge`;
  - a resumed summary states its scope and aggregates the whole audit;
  - a replayed gate-1 verdict is counted once per pair.
- `tests/test_run_experiment_tracking.py`:
  - the fingerprint records the full judge config and cache counters;
  - the runner keys the cache on the judge config;
  - the config line is printed, and the budget warning appears at 1024 but not
    at 2048.

I also ran a read-only check against the production set
(`audit_20261122-035722`, unchanged):

- The dev split (100 pairs) and the heldout split (250 pairs) still pass
  `_verify_frozen_pairs`.
- `whole_audit` over its verdict log gives 4,362 judge verdicts, of which
  4,009 were billed calls, for 10.30M tokens. By gate, billed calls were 1,543
  for gate 1, 1,471 for gate 2 and 995 for gate 4. This matches the "~4,000
  calls" estimate, against the 471 calls the resumed summary reported.

## Interpretation

The fixes do not touch the gates, the prompts or construction. The frozen set
and its digests are unchanged, and a future audit freezes the same pairs given
the same verdicts. The next audit will judge again every prompt that the
production run truncated or cached under the old key. It will cost more than a
fully cached re-run, but its verdicts will carry config provenance.

## Spend

$0. No API calls, no containers.

## Adaptations

- Judge-cache key scheme v2 (model + generation config + prompts). Old-scheme
  entries are retained on disk but never hit.
- Truncated judge replies are never persisted to the cache.
- `judge_summary.json` adds `scope`, `resumed` and `whole_audit`. Its
  top-level counts keep their old per-invocation meaning.
- The fingerprint `judge` block adds `reasoning_effort` and
  `use_max_completion_tokens`. The `judge_cache` block adds
  `truncated_not_cached` and `skipped_truncated_on_load`.
- `--audit` prints the effective judge config and warns when `max_tokens` is
  below 2048 (`MIN_JUDGE_MAX_TOKENS`).
