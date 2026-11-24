# Full-context control: truncation no longer aborts the run (2026-11-24)

## Purpose
The GLM-5.3-Flash full-context dev control (`--full-context --split dev`, started
2026-11-23 19:38) crashed at call 107/200 after 35m44s with
`LLMTruncationError: completion truncated (finish_reason='length') on 2 attempts`.
`run_full_context` did not catch it, and rows were only written after the loop,
so every completed call was lost (about $0.048).

## Design
- `src/eval/full_context.py`: a twice-truncated completion is recorded as status
  `truncated` with its partial text in `raw_response` and the message in `error`.
  It is a **failure**: never `matched`, never leakage (even if the partial text
  contains gold). This follows the 2026-11-18 amendment, where truncated is a
  failure and not an infrastructure error. Any other `LLMError` is status `error`
  (infrastructure) and the run continues.
- Summary: per condition `n`, `n_scored`, `n_error`, and `matched/refused/wrong/
  truncated` rates over scored rows. Truncated rows stay in the denominator.
  Error rows are excluded and counted. Top level `n_error` and `valid`
  (`n_error == 0`). `leakage_rate` is unchanged in meaning.
- Scoring: lenient matching is now primary (`status`, `answered_with`,
  `leakage`, `matched_rate`, `leakage_rate`) and strict secondary
  (`strict_matched`, `strict_leakage`, `strict_matched_rate`,
  `strict_leakage_rate`). This applies the 2026-11-22 amendment, which already
  governed everything else. The control had been scored strict-only, which put
  DeepSeek's dev ceiling at 62% instead of 97% (see
  [controls-findings-2026-11-24.md](controls-findings-2026-11-24.md)).
- Each row records `episode_cost_usd` (delta of the client's running total,
  including retries), so `python -m src.eval.cost` works on full-context files.
  The rows had no cost field before, and the tool reported $0.
- `src/run_experiment.py`: full-context rows are written and flushed as each
  call finishes (`on_row`). The `.summary.json` is written only on completion.
  The CLI warns when `n_error > 0`. The progress line also tallies
  `truncated` and `errors`.

## Results
Offline only. Nine new regression tests (`tests/eval/test_full_context.py`,
`tests/test_run_experiment_tracking.py`) all fail on the previous code. The full
suite passes (678). No live run.

## Interpretation
The DeepSeek control from 2026-11-23 (`results/evidence_dev_deepseek-...-184918_825a700c_fullcontext*`)
completed without truncation, so its numbers are unaffected. It predates the new
summary fields (`truncated_rate`, `n_error`, `valid`). The GLM control must be
rerun. Its `truncated_rate` is itself informative, given the pilot's GLM
truncation concentration. The token budget (8192) is unchanged. Raising it is
a run-config decision, recorded in `run_config.max_tokens`.

## Spend
$0 (code change). The lost crashed run cost about $0.048.

## Adaptations
- Full-context rows gain `error`, `strict_matched`, `strict_leakage` and
  `episode_cost_usd`. `status`/`leakage` are now lenient (primary); results
  produced before this change are strict-only.
- Full-context rows gain an `error` field. `status` may be `truncated` or `error`.
- A `_fullcontext.jsonl` without a `.summary.json` is an incomplete run.
- A summary with `valid: false` must not be used as the control until the
  errored calls are rerun.
