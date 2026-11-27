# Repository orientation

Research question: can search agents distinguish missing evidence from difficult
retrieval? A matched MuSiQue question has available/missing twins; both decisions
must succeed. Question pairs, not independent episodes, are the sampling unit.

Read README.md first. Documentation is exactly three files:

- **docs/METHODS.md**: the current specification and every accepted decision.
  Do not change methodology without updating it and the tests together.
- **docs/RESULTS.md**: findings summary, status and next steps, spend, and a
  dated log of every live run, review and fix.
- **docs/RUNBOOK.md**: exact commands for every live procedure and offline analysis.

Superseded dated specs, decision docs and per-run docs live in git history
(before branch chore/repo-cleanup). Do not recreate per-topic doc files.

## Hard constraints

1. Never spend model credits or start containers as part of code changes. All
   tests use fakes. Real runs are the users' decision.
2. Work on a branch; main stays for team-approved merges.
3. Run `python -m pytest tests/ -q` from the root before delivering changes.
4. Never commit .env or credentials. Real environment overrides .env.
5. Preserve the main-run tracking guard. Pilot/calibration are explicit untracked
   diagnostics; normal runs require tracking or explicit --allow-untracked.
6. Every changed behavior needs a meaningful regression test in the matching
   tests directory. No network calls in tests.
7. Pair all policy comparisons by question. Never silently pool conditions or
   sampling seeds. Comparisons validate complete twins and compatible provenance.
8. Keep env and audit BM25 tokenization identical via src/env/retrieval.py.
9. **Shut down what you start.** After running any tests, a live endpoint, a
   Modal container, or any other sandbox/dev-server process, confirm it has
   actually stopped before ending the work session — don't leave containers,
   `modal serve`/`vllm serve` processes, or GPU instances sitting open and
   billing. Containers and served endpoints accrue cost by wall-clock time,
   not by usage.

## Working conventions

**Update docs after major work.** After a feature, experiment-logic fix,
audit/pipeline change, or decision, append a dated entry to the Log in
`docs/RESULTS.md` (purpose, design, results, interpretation, spend, and
**Adaptations** for convention changes) and update its Summary and Status.
New or changed live procedures go in `docs/RUNBOOK.md`; methodology changes go
in `docs/METHODS.md`. One-off helper scripts go in `scripts/`. Results are
artifacts (see Layout) — regenerate them, never hand-edit.

**Dispatch subagents for well-scoped work.** Prefer focused subagents for
independent investigations, tests, and isolated feature branches, keeping the
main session's context for coordination. Give each a self-contained prompt
with specific scope, constraints, and the expected return format.

**Ask clarifying questions.** When a request is ambiguous or the decision is
genuinely the user's, ask rather than guess — in the main session or a
subagent. Decisions with a conventional default, or that the code verifies,
should be made and stated, not offloaded.

**Ground every claim; label assumptions.** Verify claims against code, logs,
docs, or command output before asserting them. Label anything unverified as
"assumed", "estimated", or "projected" rather than stating it as fact.

## Mechanics

Policies: standard, confidence, evidence, evidence_record (no forced stopping),
scratchpad (conversation notes only). All share base instructions and task tools.
Evidence stopping is PROGRESS-based, not activity-based. A first read grants the
next model response an opportunity to link evidence; repeated reads do not. Only
new relation IDs and unique relation/passage links reset progress. Links require
reads. The agent's terminal action takes precedence over a forced stop.
The task turn states the turn budget. An empty evidence record asks for relations
(it never reads as resolved). Confidence reports ride on every task call's
`confidence` argument. A repeated identical search gets a neutral note. See the
2026-11-20 amendment.

Scoring uses `src/eval/pair_annotations.json`, a reviewed list
(never a heuristic), matched on musique_id AND gold: hop-1 answers are never
credited (`annotations.answer_matches`); degenerate pairs stay in
primary results with a sensitivity block (2026-11-23 amendment).

Log full tool calls/results/errors, confidence, snapshots, attempted and successful
mutations, usage, and actual calls. A correct answer is not proof of grounding;
evaluation-only support-read telemetry must never enter the prompt.

Construction uses distinct external replacements, preferring intermediate-entity
matches. No same-pool fallback. Gate 1 independently answers without gold and
requires a matching answer. Ground #N references before ranking bridge queries.
Keep raw audit attempts and judge provenance. Old datasets require a new audit
under the changed construction contract; do not silently relabel old data.

CLI: --audit, --pilot, --calibrate, episodes, --full-context, --compare (mutually
exclusive), plus --workers for parallel episodes/audit. --resume <file|calibration
stem> continues an interrupted run (also on src.eval.closed_book; the audit uses
--resume-audit): kept rows are never re-bought, error rows are re-run, and the
recorded run_config must match (src/eval/resume.py). `python -m src.smoke_test`
is the live pre-audit check (spends cents); `python -m src.eval.render_trace`
renders trajectories for manual review. Audit gates run cheapest-first and stop
at the first failure; judge replies are cached in src/data/judge_cache.jsonl.
Calibration supports confidence thresholds or evidence patience, on dev only.
Run spend: `python -m src.eval.cost <results.jsonl...>`. Each row's
`episode_cost_usd` is that episode's own spend; `total_cost_usd` is a running total and
must never be summed.
`python -m src.eval.closed_book --pairs <frozen files>` is the per-pair
closed-book memorization covariate (explicit untracked diagnostic; spends cents).
`python -m src.eval.analysis --results <runs...> --pairs <frozen files> [--closed-book <files>]`
writes the offline E5.1 error taxonomy and E5.2 feature-outcome tables (descriptive).
`python -m src.eval.failure_mode diagnose|verdict` is the pre-registered
failure-mode → better-gate rule (2026-11-26 amendment; offline).
`python -m src.pairs.inspect` is an offline duplicate/difficulty/manual-review aid.
It does not perform the human audit or demonstrate model capability.

Every run has a unique ID and default paths; explicit existing --out is refused.
Store dataset hashes and configuration in result rows and run metadata. --seed
is not the API seed; <PREFIX>_SEED supplies provider sampling randomness.
Infrastructure errors invalidate comparison/calibration rather than becoming a
scientific finding. Do not remove engagement or cost telemetry.

## Layout

- src/pairs: schema, source loading, distractors, audit, freeze, inspection.
- src/agents and src/env: shared loop, prompts, provider client, tools and record.
- src/eval: strict/lenient answer matching, joint/per-condition paired CIs, controls.
- src/tracking: local metadata, wandb with separate project/entity arguments.
- src/run_experiment.py: CLI orchestration and experiment validation.
- modal: optional cloud execution; no live verification during code work.
- tests: offline mirror tests and FakeLLM utilities.
- scripts: one-off helper scripts referenced from docs/RUNBOOK.md.
- docs: METHODS.md, RESULTS.md, RUNBOOK.md; docs/course holds proposal/presentation files.
- results, src/data: tracked run artifacts and the frozen pair set.

Joint cross-policy CI and per-condition CIs evaluate the research hypothesis.
Since 2026-11-22 lenient answer matching is primary and strict is secondary,
reported everywhere; support-read is a separate evaluation-only axis. Truncated
episodes are failures, not infrastructure errors; forced abstentions on
available twins are their own category (spec amendment 2026-11-22).
Within-condition CI is descriptive. Historical category
premature_refusal is renamed premature_abstention at the tracker boundary.
Data and results are artifacts: regenerate through the documented pipeline,
not by hand-editing frozen files. Read docs/METHODS.md for manual review,
difficulty strata, calibrated selection objective, and outstanding live checks.
