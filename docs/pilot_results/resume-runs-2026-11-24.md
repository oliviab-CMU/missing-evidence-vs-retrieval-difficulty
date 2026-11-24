# Crash-resume for every live run (`--resume`), 2026-11-24

## Purpose

Any interrupted run should be continued, not restarted. Before this change only
`--audit` could resume (`--resume-audit`). The episode modes (main run,
`--pilot`, `--calibrate`), `--full-context` and the closed-book probe all
flushed each finished call to disk, but a rerun started from zero and paid for
every call again. A 100-pair calibration sweep or a 250-pair held-out run that
dies at 80% would have repeated the whole spend.

A second, smaller gap: with `--workers > 1`, episode rows are written in
pair order. When a run stopped early (Ctrl-C, crash, or a streak-guard abort),
episodes that had already finished out of order were paid for and then thrown
away.

## Design

One flag, `--resume <file>`, on every mode that writes result rows:

| Mode | What to pass |
|---|---|
| main episode run | `results/<run_id>.jsonl` |
| `--pilot` | `results/pilot/<...>.jsonl` |
| `--calibrate` | the calibration stem `results/pilot/calibration_<...>` (any of its files also works) |
| `--full-context` | `results/<run_id>_fullcontext.jsonl` |
| `python -m src.eval.closed_book` | `results/closed_book/<...>.jsonl` |
| `--audit` | unchanged: `--resume-audit` |

Every run now prints its own resume command on stderr at start
(`results: <path> (resume with --resume <path>)`).

Rules (`src/eval/resume.py`):

1. **Rows on disk are kept, and their calls are not made again.** Rows are keyed by
   `(pair_id, condition)` (by `pair_id` for closed-book), so their order in the
   file does not matter.
2. **Infrastructure-error rows are re-run.** An error is not a scientific result.
   `--compare` and calibration already refuse files that contain one, so
   repairing them is the only way the file becomes usable. The replaced rows are
   moved to `<file>.superseded.jsonl` (not deleted), so the raw error log is
   preserved. A streak-abort marker (`.invalid.json`) is renamed to
   `.invalid.json.resumed-<ts>`, because the rows that set it off are being re-run.
3. **Truncated episodes are kept.** They are scored failures (2026-11-22
   amendment). Re-running them would resample only the outcomes we did not like.
4. **The configuration must match.** The current invocation's `run_config` is
   compared with the file's. Any difference is refused before anything is written, and the
   error lists each differing key (`n`, `max_turns`, model, `pairs_sha256`,
   `code_sha256`, ...). The only exception is `git_commit`, because a docs-only commit between
   sessions is harmless and `code_sha256` still guards the episode code.
   Closed-book also ignores `workers`. New rows reuse the recorded config
   **verbatim**, so a resumed file has one configuration, like an
   uninterrupted run, and `--compare` accepts it. New rows also reuse the original
   `run_id`.
5. **A torn last line is dropped.** A process killed mid-write can leave a partial final row.
   It is moved to `.superseded.jsonl`. A corrupt line anywhere else is refused.
6. **Finished runs are refused.** A run counts as finished when its summary exists: `summary_<run_id>.json`,
   `<file>.summary.json`, or `<stem>.selection.json` for calibration.
7. **Every resume is logged** to `<file>.resume.json` (time, rows kept, rows
   re-run, torn line). A tracked main run opens a new wandb run and `meta.json`
   for the resumed session, with `resumed_from` in its config.
8. **Cost.** Each row's `episode_cost_usd` is its own spend, so
   `python -m src.eval.cost <file>` gives the all-session total. To include the
   spend on errored rows that were replaced, pass `<file>.superseded.jsonl` too. The main-run summary
   and the pilot printout add `resume.cost_usd_all_sessions` next to this
   session's client total.

Calibration resumes each grid value separately. Values whose file is complete
are replayed for free, a partial file is continued, and a missing file is run
fresh. If any calibration file on disk belongs to a grid value that is not in the
current `--threshold-grid` / `--evidence-patience-grid`, the resume is refused.

Out-of-order rows: in a normal run, rows are still written in pair order. When the run
exits early, the executor finishes the episodes already running, and every
finished episode not yet written is appended on the way out. Only a hard kill
(SIGKILL, power loss) can still lose finished-but-unwritten episodes, and at most
about `--workers` of them.

## Results

Offline only. 718 tests pass (694 before), all with fakes, with no network and no spend.
New tests:

- `tests/eval/test_resume.py`: keep/re-run split, atomic rewrite with
  superseded archive, torn last line, corrupt middle line refused, config
  mismatch names the key, `git_commit` allowed to differ, code change refused,
  duplicate/mixed-config/legacy files refused.
- `tests/test_run_experiment_resume.py`: `run_episodes` skips resumed rows
  and returns all outcomes in pair order; Ctrl-C with `--workers 4` keeps every
  finished episode; pilot resume (only unfinished episodes run, one run_config,
  original run_id, resume log); pilot resume with a different `--max-turns`
  refused with no file touched; main-run resume re-runs only the errored and
  unstarted episodes, writes the summary, and records `resumed_from`, after
  which a second resume is refused; streak marker archived; `--resume` with
  `--out`/`--audit`/`--compare` rejected; calibration resume of a partial grid
  and refusal of a changed grid; full-context resume re-runs errors only.
- `tests/eval/test_closed_book.py`, `tests/eval/test_full_context.py`: CLI
  resume (errored and unfinished pairs only; `--workers` may change) and
  `done_rows` merge in input order.

## Interpretation

Resuming changes only which calls are made, never how a finished row is scored.
A resumed file is row-for-row the file an uninterrupted run would have produced,
except that infrastructure errors were repaired (the same thing a manual rerun would
do) and rows may be in a different order. Provider sampling is not replayed. At
temperature 0 that difference is negligible. At other temperatures the re-run
episodes are fresh samples, exactly as a full rerun would be.

## Spend

$0. No live calls and no containers.

## Adaptations

- **2026-11-24.** `test_parallel_error_streak_still_aborts` previously
  required exactly 5 rows after a streak abort with `--workers 3`. Episodes that
  finish before the abort are now kept (they were paid for, and `--resume` re-runs
  them because they are errors), so the test requires at least 5 unique error rows.
- **2026-11-24.** Episode files are no longer strictly in pair order after an
  early exit. Nothing reads them by position: `--compare`, `src.eval.cost`,
  `src.eval.analysis`, and resume all key rows by pair/condition.
