# Closed-book probe: incremental writes (2026-11-23)

## Purpose
The first full closed-book run (350 pairs, DeepSeek V4.1 Flash, sequential)
ran for more than an hour, and it kept every row in memory until the end. A
crash or kill would have lost every completed (paid) call.

## Design
`src/eval/closed_book.py`: `run_closed_book` takes an optional `on_row(row)`
callback. The CLI opens the output file (still exclusive-create, so an existing
`--out` is still refused) before the first call, and writes and flushes each row
as it finishes. Live progress comes from the shared `ProgressCounter` (#20). The
`.summary.json` is still written only after all pairs finish. Row contents,
prompt and `run_config` provenance are unchanged. The full-context control gets
the same treatment in #21.

## Results
Offline only. 2 new regression tests in `tests/eval/test_closed_book.py`
(callback order including errors; an interrupted CLI run keeps completed rows
and writes no summary). The full suite passes. No live run.

## Interpretation
A partial file from an interrupted run is a record of what was spent, not a
covariate. Use the covariate only from a complete run with `n_error == 0`.

## Spend
$0.

## Adaptations
- Closed-book output JSONL is now written incrementally. A file without a
  matching `.summary.json` is an incomplete run.
