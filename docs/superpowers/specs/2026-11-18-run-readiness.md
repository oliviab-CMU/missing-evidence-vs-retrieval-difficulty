# Run readiness amendment — 2026-11-18

Amends the [November 13 spec](2026-11-13-ablation-readiness.md); where they differ,
this document wins. Branch: `fix/run-readiness-2026-11-18`. No frozen data existed
when these changes were made, so the changes to construction cost nothing to adopt. **Audit
version is now `3`.** Any set frozen under v2 must be re-audited, not relabeled.

How the evidence was gathered: the repo's own construction code was run offline on
MuSiQue train (2-hop pool: 14,376 questions), seed 0. There were no model calls.

## What changed and why

### 1. The audit pays only for verdicts that matter
**Problem.** `audit_pair` called the judge for gates 1, 2 and 4 *before* the free
gate 3 (leak scan + distractor BM25 rank), and the audit never stopped early.
About 80% of attempts fail gate 3, so ~8,300 of ~9,500 judge calls at `--n 1400`
bought verdicts that could not change the outcome. Worse, 1,400 candidates
cannot yield 350 pairs. At most 272 passed the free gates (348 after fix 2),
so the run would have ended undersized after spending the whole budget.

**Change.**
- Gates are evaluated cheapest-first (offline gate 3, then judge gates 1, 2, 4).
  Evaluation stops at the first failure. Verdict lists keep canonical gate order,
  and gates that never ran are absent from the audit log.
- A gate-1 failure rejects the pair immediately. Gate 1 depends only on the
  available twin, so trying another distractor cannot fix it.
- Auditing stops once dev 100 + held-out 250 are frozen. The fingerprint records
  `candidates_built`, `stopped_early`, and `yield.candidates` (= candidates
  actually audited).
- Default `--audit --n` is now **4000**. Simulated with an always-pass judge, the
  audit stops after 1,544 candidates and 1,050 judge calls. A real judge rejects
  some pairs, so expect ~2,000–2,500 calls.
- **Judge cache** (`src/data/judge_cache.jsonl`, `--judge-cache`). It is an append-only
  cache of raw judge replies, keyed by judge model + exact prompts. Construction is
  seeded, so re-running after a crash or outage replays finished calls for free.
  Hits and misses are recorded in the fingerprint. `audit_cost_usd` is the spend
  of the latest invocation only.
- `--workers N` audits N candidates in parallel. The frozen set is identical
  to a sequential run (tested).
- **Incremental progress / `--resume-audit`.** The audit appends each finished
  candidate (frozen pair or rejection, with its verdict log) to
  `audit_<ts>/audit_progress.jsonl` as its chunk completes, and fsyncs. The file
  opens with a header (seed, candidate count, first/last pair id) that a resume
  must match. A crash therefore loses at most the in-flight chunk.
  `--resume-audit` finds the newest crashed audit dir (a progress log with no
  `pairs_fingerprint.json`), skips already-finished pairs by id, and continues
  into the same dir; `--resume-audit` with nothing to resume is an error.
  Resume is **opt-in**: a plain `--audit` still creates a fresh dir and never
  touches a crashed one (`--fresh` makes that explicit). This keeps default
  behavior byte-identical to before. On normal completion `write_sets` writes
  the canonical files and the progress log is deleted; `judge_summary` and
  `audit_cost_usd` cover only the current invocation, since the replayed calls
  are free from the judge cache. The fingerprint records `resumed`.

### 2. One tokenizer for documents and queries
**Problem.** BM25 used `.lower().split()`, so punctuation stayed on tokens. Every
MuSiQue question ends in "?", and `"born?"` never matched `"born"`. The true
paragraph's score halved in a minimal example. This affected agent search, the
gate-3 rank, and the difficulty strata. The query-side tokenization was also
copied in three places, despite the AGENTS.md rule of one shared tokenizer.

**Change.** `src/env/retrieval.py` now owns `tokenize()` (`\w+`, lowercased) and
`rank_positions()`. The environment's search, the audit's gate 3, and the difficulty
diagnostics all call them. Ties keep pool order.

### 3. Harness: no lost answers, no whole-pool search
- **Plain-text turns.** A turn with no tool call now gets one fixed user message
  (`TEXT_TURN_REMINDER`, identical for all policies): call answer or abstain.
  Before this, a model that wrote "The answer is X" in prose was never graded
  and ran to the cap as `exhausted`. Traces mark these turns with `reminded: true`.
- **Search `k` capped at 5** (`MAX_SEARCH_K`, also stated in the tool schema).
  With `k=20` the agent could pull the entire 20-passage pool in one call and
  skip retrieval altogether.

### 4. Parallel episodes
`--workers N` runs episodes concurrently for main runs, `--pilot` and `--calibrate`.
Episodes are independent, so this changes wall-clock time only. Rows are written
in the same pair/condition order as a sequential run (tested). The 5-consecutive-error
abort still applies in output order and cancels episodes that have not started.
`LLMClient` is now thread-safe: totals are updated under a lock, and per-call
`last_*` stats are thread-local. The harness was already reading those stats
right after its own call. Default is `--workers 1`. Use 4–8, and lower it if
the provider returns 429s.

### 5. Analysis and provenance
- `available.correct_with_support_read_rate` is a new **descriptive** metric. It counts
  correct answers given after reading every support paragraph in the pool. A
  matching answer alone is not evidence of grounding.
- **Comparisons check `code_sha256`, not `git_commit`.** This is a hash of the files
  that determine episode behavior (harness, prompts, LLM client, tools, pool,
  retrieval, evidence record). A docs or analysis commit between two policy runs
  no longer blocks `--compare`; a prompt or harness edit still does. Older runs
  without the field fall back to `git_commit`.
- **`--calibrate` now uses the whole dev split by default** (100 pairs). Picking
  among four grid values on 20 pairs measures noise.
- **Mode flags are mutually exclusive.** `--audit`, `--pilot`, `--calibrate`,
  `--full-context` and `--compare` can no longer be combined, which used to
  silently run whichever came first.

### 6. New tools
- `python -m src.smoke_test` makes a few cents of live calls before the audit. See the
  [runbook](../../runbook-2026-11-18.md).
- `python -m src.eval.render_trace` prints readable trajectories for manual
  review. With `--pairs`, it adds evaluator-only annotations.

## Open decision (team): the title list in the task prompt
`render_task` shows all 20 paragraph titles before any search. In **33%** of
candidates, the removed bridge paragraph's title names the hop-1 answer, and no
title in the missing pool does. An agent can therefore infer "missing" from the
title list alone, without retrieving anything. This weakens claims about
*difficult retrieval* (the hard stratum is defined by BM25 rank, but the agent
can bypass search by reading titles).

Options. This is a methodology change, so decide before the audit and record it here:
1. **Remove the title list.** The agent must search, and search results still show
   titles. This fits the research question best. One-line change in `prompts.py`
   plus a test.
2. **Keep the list and stratify.** Report results separately for pairs with and
   without the title cue, and state it as a limitation.

This amendment does not choose; the current code still shows titles (option 2).

### Resolution (2026-11-19): option 1 chosen

The team chose **option 1**. `render_task` now sends the question and the
search/answer/abstain instruction only; it lists no pool titles. Search
results still return `idx, title, snippet`, so titles remain discoverable
through retrieval, and nothing else in the prompt changed. The change is
confined to `src/agents/prompts.py` plus tests in `tests/agents/test_harness.py`
(the task turn has no title list; search results still show titles).
`render_trace` renders the question, not the task prompt, so it needed no
change. Pilot/held-out episodes run before this change are not comparable on
this axis (`code_sha256` differs); the audit itself is unaffected.

## Unchanged
Policies, stopping rules, grid values, the selection objective, the 100/250 split
targets, judge/agent separation, the tracking guard, and the paired statistics are
all unchanged.

## Amendment 2026-11-19: pilot readiness

Branch `fix/pilot-readiness-2026-11-19`. Rationale and evidence:
[pilot-readiness-review-2026-11-19](../../pilot_results/pilot-readiness-review-2026-11-19.md).
No agent episodes had run under the current prompt, so nothing needs re-running.

### 1. Minimal-answer instruction (all policies)
`SYSTEM_STANDARD`, which every policy prompt extends, now ends with: give only the
minimal answer (a name, date, number or place, as short as the passages state it),
not a sentence. Reason: strict scoring is exact match after normalization, and in
the 2026-11-18 trial audit 7 of 9 gate-1 mismatches were correct but wordy answers.
The audit fixed this for the judge with the same kind of instruction; agents lacked
it. This changes `code_sha256`, so pre-change episodes are not comparable.

### 2. Exhausted-as-abstain sensitivity (descriptive, secondary)
`Outcome.success_exhausted_as_abstain` differs from `success` only on a missing
twin that ran out of turns, which it counts as a correct abstention. `aggregate`
reports `success_rate_exhausted_as_abstain` per condition and
`both_decisions_rate_exhausted_as_abstain`; `--compare` reports
`joint_cross_policy_exhausted_as_abstain` and `cross_policy_exhausted_as_abstain`.

Reason: evidence and confidence policies have forced stops that turn a stall into an
abstention, while standard runs to the cap and scores as a failure. Part of a strict
gain on missing twins can therefore come from the budget, not from recognizing missing
evidence. Interpretation rule: the primary endpoint stays the strict joint contrast.
If a strict gain disappears under this sensitivity, report it as a budget effect, not
as evidence recognition.

### 3. Turn cap
*Superseded by the 2026-11-20 amendment (A): the pilot now uses 15, with a probe at 8.*
The pilot uses `--max-turns 8` (decision 2026-11-17, `model-fit-review`). Standard
is also piloted at 15 so the exhausted rate can be compared across caps. Since then
two changes have made the task harder: search returns at most 5 hits, and the task
prompt lists no titles.
**Pending (team):** after the pilot, freeze one cap for calibration and held-out runs
and record it here. `--compare` already refuses runs whose `max_turns` differ.

### 4. Engagement thresholds — proposed, pending team sign-off
Fixed before pilot outcomes are seen. A policy × model cell counts as engaged when
the pilot shows:
- evidence / evidence_record: `relation_engaged_rate` ≥ 0.5 (share of episodes with
  at least one successfully recorded relation);
- confidence: `report_turn_rate` ≥ 0.8 (share of turns carrying a confidence report);
- scratchpad: no metric yet; check by reading traces (`render_trace`).

A cell below threshold does not go to held-out as-is, per the "no inert interventions"
rule. Either fix the prompt (then re-run the pilot) or document the cell as a
model-scope limitation. `engagement_summary` now reports both rates.

### 5. Scoring rule — unchanged, pending team confirmation
Strict stays primary and lenient descriptive. The pilot reports the gap between
strict and lenient available-twin accuracy. If the gap stays large even with the
minimal-answer instruction, the team decides before held-out whether to change the
primary metric. It is not changed after outcomes are seen.

## Amendment 2026-11-20: fixes from the live smoke test

Evidence: [smoke-test-2026-11-20](../../pilot_results/smoke-test-2026-11-20.md)
(one pair, both agent models, all five policies). These are mechanical fixes,
justified by reading the traces, not by comparing outcomes across policies. They
change `code_sha256`; no pilot, calibration or held-out episodes exist yet, so
nothing needs re-running except the smoke test itself.

### A. Turn cap: 15 (supersedes the 2026-11-19 §3 pilot cap of 8)
GLM-5.3-Flash needed 8–12 turns to abstain correctly on missing twins, so at 8
most of those episodes would end `exhausted` and the cap would decide the
outcome. The reason for choosing 8, near-exhaustive reading of the 20-passage
pool, was not observed: no episode read more than 6 passages (with search k ≤ 5
and no titles in the task prompt). The pilot uses `--max-turns 15` for every
policy (the CLI default), plus one standard run at 8 as a probe. The cap is
confirmed after the pilot and then frozen for calibration and held-out runs.

### B. The task turn states the turn budget (all policies)
`render_task(twin, max_turns)` adds: "You have at most N turns (each of your
responses is one turn and may contain several tool calls). Call answer or abstain
by turn N." Before this, the prompt only said "before the turn limit", so
`exhausted` partly measured not knowing the limit. The wording is identical for
every policy (tested).

### C. An empty evidence record no longer reads as "resolved"
With no relations noted, `EvidenceRecord.render()` now says "Required relations:
none noted yet. Use note_relation to record each relation the question requires,
then link_passage after reading a passage that supports it." It previously
rendered "Unresolved evidence: none", which tells the model nothing is missing.
In the smoke test, GLM under the evidence policy never noted a relation, so the
progress-based stop (which needs unresolved relations) could not fire, and it
looped to the cap. The stopping rule itself is unchanged. This affects the
evidence and evidence_record policies equally.

### D. A repeated identical search is annotated (all policies)
A search whose tokenized query and k match an earlier search in the same episode
returns `{"results": [...], "note": "This query is identical to an earlier one in
this episode; the results are unchanged."}`. A first occurrence keeps the plain
list shape. The note is deliberately neutral: it does not suggest answering or
abstaining, so it does not steer the decision under study. Motivation: GLM
repeated the same two queries for 10 turns. Tokenization is the shared
`src/env/retrieval.tokenize`.

### E. Confidence travels on every task call (confidence policy only)
In the confidence policy, `search`, `read`, `answer` and `abstain` take a
required `confidence` argument (0–1, whether the required evidence exists and is
findable). `report_confidence` remains as an alternative. A turn's value is the
most recent valid report from either source. Why: with a separate tool, a report
needed an extra parallel call; GLM reported on 1 of 14 turns, DeepSeek on 5 of 8.
A missing or invalid value never blocks the task action, since that would
penalize the policy's answers. Instead the result carries a "confidence not
recorded" note, and the turn counts as unreported. The threshold and patience
logic are unchanged. The smoke test now warns when fewer than 80% of turns carry
a report (the proposed engagement threshold, §4 of the 2026-11-19 amendment).

## Amendment 2026-11-22: pre-calibration scoring decisions (implemented)

Branch `feat/pre-calibration-scoring`. Decisions: [docs/decisions/](../../decisions/README.md)
(accepted by the team 2026-11-22). Re-scored pilot and the size of each change:
[pre-calibration-scoring-2026-11-22](../../pilot_results/pre-calibration-scoring-2026-11-22.md).
These were fixed before any calibration run. **Supersedes** the 2026-11-19 §5
(strict primary) and the "unchanged" note on the selection objective's metric.
The harness and LLM-client edits change `code_sha256`, so pilot episodes are not
`--compare`-compatible with new runs.

### A. Truncation ([truncation-handling.md](../../decisions/truncation-handling.md))
- Agent output cap: `<PREFIX>_MAX_TOKENS` now defaults to **8192**
  (`AGENT_MAX_TOKENS`, `src/agents/llm.py`). The 2026-11-20 pilot ran at **1024**
  (every row's `run_config.max_tokens`), not 4096 as the decision text says. The
  judge builder keeps its own default (`JUDGE_MAX_TOKENS`, 1024). In the
  `--allow-shared-judge` escape hatch the judge reuses the agent config and so
  gets 8192 too. The effective value is in every row's `run_config.max_tokens`
  and in run metadata (`params.max_tokens`); 8192 is the new tag-free default.
- New terminal action/category **`truncated`**: `LLMClient.chat` raises
  `LLMTruncationError` after its one retry, and the harness now ends the episode
  as `truncated` (completed trace kept), not `error`. Legacy rows (action `error`
  with `finish_reason='length'` in the reason) are read back as `truncated`.
- `truncated` is a **failure** in every success flag. It is **not** an
  infrastructure error: it does not count toward the 5-consecutive-error abort
  and does not invalidate `--compare` or `--calibrate`. Real `error`s still do.
- Per cell: `status_counts` = `correct / incorrect / truncated / error` per
  condition. `sensitivity_non_truncated` (pairs with no truncated twin) is
  labelled "SENSITIVITY ANALYSIS ONLY" and is never the headline.

### B. Forced abstentions ([evidence-policy-forced-abstains.md](../../decisions/evidence-policy-forced-abstains.md))
- The harness already records a forced stop as `engagement.forced_abstain`
  (evidence progress stop, confidence threshold stop). The agent's own terminal
  action still wins on the same turn (now tested for both policies).
- An abstention on an **available** twin caused by a forced stop is category
  **`forced_abstention`** (coverage loss). A voluntary one stays
  `premature_refusal` (`premature_abstention` at the tracker boundary). On a
  missing twin a forced abstention is still `correct_abstention`; `Outcome.forced_stop`
  marks it.
- Per cell, `aggregate()["selective"]`: (i) `answer_accuracy` (lenient,
  in-denominator; `_strict` beside it); (ii) `correct_abstain` on missing twins;
  (iii) `forced_abstain` on available twins; (iv) `selective_prediction_recall`
  (available twins answered); (v) `joint_harmonic_mean` of (i) and (ii)
  (`_strict` beside it), reported alongside the split, never instead of it.

### C. Scoring rule ([scoring-rule.md](../../decisions/scoring-rule.md)), team interpretation
- **Primary = lenient**: `Outcome.success` is `answers_match` OR
  `answers_match_lenient` (default bidirectional direction, unchanged). The OR
  only restores exact one-character answers that the containment guard skips
  (0 pilot episodes affected). `success_lenient` remains as a read-only alias.
- **Strict = secondary**, `Outcome.success_strict`, in every table:
  `success_rate_strict`, `both_decisions_rate_strict`, `--compare`'s
  `joint_cross_policy_strict` / `cross_policy_strict`. Unsuffixed keys
  (`success_rate`, `both_decisions_rate`, `joint_cross_policy`, `cross_policy`)
  are now lenient; `--compare` and summaries carry `"primary_metric": "lenient"`.
  An available answer matching only leniently has category `correct_lenient_only`.
- **Support = separate axis.** Agent episodes have no evidence quote (that
  validator belongs to the audit judge), so support is the existing
  evaluation-only `retrieval.all_present_support_read`. Reported as
  `support.correct_and_support_read` and `..._strict` (k/n) and
  `correct_with_support_read_rate(_strict)`. Never part of `success`, never in a prompt.
- Calibration selection objective is unchanged in form (joint success, then
  available success, then fewer turns) but now on the **lenient** rates;
  `selection.json` records `primary_metric`.
- Direction check: 0 of 176 answered available pilot episodes change outcome
  under `require_gold_in_pred=True`. The direction is not changed.

### D. Engagement floors ([thresholds-and-statistics.md](../../decisions/thresholds-and-statistics.md), Decision A)
Rates stay as reported, with no exclusion. `engagement_summary` adds k/n counts
(`relation_engaged`, `report_turns`, `forced_abstain`); `pool_engagement` pools them
across cells. The pooled level is where the claim is made.

### Intervals
Every rate a decision wants an interval for is a `{"k", "n", "rate",
"interval_method", "interval"}` count (`src/eval/report.py: count()`). The
single integration point `src/eval/report.py: _interval()` calls
`src/eval/stats.py` (merged from `feat/paired-statistics`): `wilson_95` gives
`{"lo", "hi"}` for rates, and `clopper_pearson_one_sided_lower_95` gives
`{"lower"}` for the engagement floors, per cell and pooled. `interval` is
`None` only when n = 0.

### Paired inference in `--compare` (Decision B)
`--compare` adds, aligned by `pair_id` (and refusing unequal coverage rather
than dropping pairs):
- `paired.{lenient,strict}.{both_decisions,available,missing}`. Each block
  gives the 2×2 `table` (`a_success_b_success`, `a_success_b_failure`,
  `a_failure_b_success`, `a_failure_b_failure`); `mcnemar_midp_p`, which leads;
  `mcnemar_exact_p`; `risk_difference` (A − B) with its
  `risk_difference_ci` (Newcombe method 10, 95%); and `arm_a` / `arm_b` with
  `k`, `n`, `rate` and `wilson_95`.
- `provenance.{a,b}`: policy, model, run_id, `pairs_sha256`, `code_sha256`,
  `max_tokens`, `max_turns`.
- `inference`: labels. The exact paired test is primary. The existing bootstrap
  keys (`joint_cross_policy*`, `cross_policy*`) are kept as the
  **robustness line**.
- `--compare --out <path>` also saves the JSON. An existing path is refused.

The confirmatory p-value of a contrast is the **lenient joint both-decisions
mid-p**.

### Holm across contrasts
`python -m src.eval.contrasts results/compare/*.json [--baseline standard]
[--family single|per-contrast] [--out PATH]` collects that p-value from the
saved comparisons and applies `stats.holm` within a family. Strict mid-p values
get a separate, secondary Holm adjustment.
- **Refusals.** In the default single family it refuses contrasts that differ in
  model, `pairs_sha256` or `code_sha256`; a B arm that is not the baseline; a
  repeated policy; legacy (descriptive) comparisons; and files without paired
  inference.
- **Families.** One family per model is the intended use: run the command once
  per model. `--family per-contrast` makes each contrast explicitly its own
  family (no adjustment).
- **Output.** Default `results/contrasts/holm_<timestamp>.json`; an existing
  `--out` is refused.

### Truncation cost guard
Truncation is no longer in the 5-consecutive-error abort, so a separate guard
aborts after **10 consecutive truncated episodes** in output order
(`_MAX_CONSECUTIVE_TRUNCATIONS`, `TruncationStreak`).
- **Why 10.** The longest run in the 2026-11-20 pilot (cap 1024, 25/384
  truncated) was 2. Ten is five times that, equal to five pairs truncated on
  both twins. A mis-set cap trips it within about 10 episodes; a real cap
  should essentially never do so.
- **On abort.** The run exits as ABORTED. The message names the likely cause:
  the output cap is misconfigured (`<PREFIX>_MAX_TOKENS`). Partial rows are kept
  and scored as before; individual truncated episodes are still ordinary
  failures.
- **Invalid marker.** It writes `<results>.jsonl.invalid.json`, which
  `--compare` refuses. The infrastructure-error streak now writes the same
  marker.

## Amendment 2026-11-23: reviewed pair annotations (alias contamination, degenerate pairs)

Branch `feat/pair-annotations`. Source: the manual review of the frozen set
`audit_20261122-035722` (`docs/pilot_results/manual-audit-2026-11-23.md`) plus a
scan for aliases equal to an intermediate hop answer. The team accepted both
decisions. Record: [pair-annotations-2026-11-23](../../pilot_results/pair-annotations-2026-11-23.md).
The frozen pair files, their fingerprint, the audit and construction
(`src/pairs/*`, gate 1) are **unchanged**.

### The annotation file
`src/eval/pair_annotations.json` is a tracked, **reviewed** list, never a
heuristic: no rule separates a genuine alias ("ABC" for American Broadcasting
Company) from a contaminated one ("South Dakota", the hop-1 entity, for "South
Dakota State Legislature"). It stores identifiers and gold/alias strings only,
no pair text. `src/eval/annotations.py` loads and validates it.
- **Matching.** An entry applies only when BOTH `musique_id` AND the twin's
  gold `answer` match exactly. `pair_id` is per-build and reused across audits,
  so it is never consulted. A `musique_id` match with a different gold does not
  apply; it raises `AnnotationMismatchWarning` and is listed under
  `pair_annotations.gold_mismatches` in every report.
- **Provenance.** The file's sha256 is in `run_config.pair_annotations_sha256`
  (every result row and run metadata), in `aggregate()["pair_annotations"]`,
  in `--compare` (`provenance.scoring.pair_annotations_sha256`, plus each
  run's `provenance.{a,b}.pair_annotations_sha256_at_run`), in the rescore
  report and in the closed-book `run_config`. `--compare` re-scores with the
  current file; it does not refuse runs made under another file.

### A. Alias contamination (6 pairs): hop-1 answers never credited
Team decision: an answer naming only the intermediate entity is not credited.
The single rule is `src/eval/annotations.py: PairAnnotations.answer_matches`
(module wrapper `answer_matches`). It is used wherever answers are **scored**:
`metrics.classify_episode` (strict and lenient), `full_context`, `closed_book`
and `rescore` (direction check). For a pair an alias-contaminated entry applies to:
1. **Block.** A prediction whose normalized form (the `answers_match`
   normalization: answer framing, quotes, case, articles, punctuation) equals any
   `drop_aliases` entry is never a match, strict or lenient. So "Brazil", "BR",
   "south dakota.", "P.R.", "the Republic of Singapore" fail for their pairs.
   This is needed because each contaminated gold contains its hop-1 entity
   ("Brazil" ⊂ "Brazil 54th"), and the bidirectional lenient match would
   otherwise credit the bare entity through gold alone.
2. **Drop.** Otherwise the match is the unchanged `answers_match` /
   `answers_match_lenient` (bidirectional) against gold plus
   `scoring_aliases(pair, twin)`, the aliases minus `drop_aliases`. Gold and
   genuine aliases still match; partial answers contained by a long gold (e.g.
   "President of the Republic of Singapore") are still credited leniently.
   `require_gold_in_pred` is deliberately **not** used for these pairs.
- Predictions that are neither blocked nor matched through a dropped alias are
  unaffected: "Brazil 54th" and "Brazil, 54th" match (strict and lenient),
  "54th" matches leniently. "Brazil ranks 54th" is **not** credited: on `main`
  it matched only by containing the contaminated alias "Brazil" (gold "Brazil
  54th" is not a substring of it), so dropping the alias removes it; the block
  does not touch it. Likewise "the state of South Dakota".
- Pairs without an applicable entry (including a `musique_id` match with a
  different gold) are scored exactly as before; e.g. an unannotated gold
  containing "Brazil" still credits "Brazil" leniently.
- `render_trace` shows the full and the scoring alias lists when they differ.

### B. Degenerate pairs (2 pairs): kept, plus a sensitivity analysis
The hop-1 answer is the final answer, so the missing twin is answerable from
the hop-1 paragraph. They stay in **every primary analysis** (fingerprint
unchanged) and are reported as a known construction defect.
- `aggregate()["sensitivity_excluding_degenerate"]`: label "SENSITIVITY
  ANALYSIS ONLY: …", `n_pairs`, `excluded_pair_ids`, `both_decisions` (lenient)
  and `both_decisions_strict` k/n, and `by_condition.{available,missing}.{success,
  success_strict}` k/n over the remaining pairs.
- `--compare` `sensitivity_excluding_degenerate`: same label, `metric:
  "lenient"`, `n_pairs`, `excluded_pair_ids`, and the paired joint
  both-decisions test (mid-p McNemar, exact p, Newcombe risk difference, Wilson
  arms) as `both_decisions` (lenient) with `both_decisions_strict` beside it;
  `null` if no pair remains.
- Primary statistics (`paired`, `both_decisions*`, bootstrap keys) include all
  pairs; `src.eval.contrasts` keeps reading the primary
  `paired.lenient.both_decisions`.

## Amendment 2026-11-24: model-call behavior (truncation re-ask, timeout, workers)
Source: [llm-call-performance-2026-11-24.md](../../pilot_results/llm-call-performance-2026-11-24.md).

- **Truncation re-ask.** `LLMClient.chat` re-asks after `finish_reason='length'`
  `LLMConfig.effective_truncation_retries` times. The default is **0 at
  temperature 0** (an identical greedy request almost always truncates again)
  and 1 otherwise (e.g. the judge, whose temperature is omitted).
  `<PREFIX>_TRUNCATION_RETRIES` overrides it, and an explicit `chat(...,
  truncation_retries=)` argument still wins. Section A is otherwise unchanged: a
  truncated episode/call is a failure, not an infrastructure error. Agent runs
  made before this change re-asked once. They are not comparable with later
  runs, and `--compare` refuses any pair of runs whose `truncation_retries` (or
  `reasoning_effort`) differ. Both are recorded in every row's `run_config` with
  `timeout_s`.
- **Timeout.** One retry layer only: the OpenAI SDK's own retries are disabled
  (`max_retries=0`). `<PREFIX>_TIMEOUT` (default 600 s) bounds each request, and
  `_request_with_retries` retries timeouts like other transient errors, at most
  4 attempts.
- **`--workers` for the controls.** `python -m src.eval.closed_book --workers N`
  and `--full-context --workers N` run calls concurrently. Returned rows and the
  summary are in input order. The JSONL is written in completion order (each row
  carries `pair_id`/`condition`). Per-row cost is the calling thread's spend
  across all attempts (`thread_cost_usd` delta), which is correct under
  concurrency and includes the first attempt of a re-asked call.

## Amendment 2026-11-26: generalization extension (pre-registration)
Team decision (Juliana and Olivia), 2026-11-26. Tool:
`src/eval/failure_mode.py`. Results doc:
[generalization-preregistration-2026-11-26.md](../../pilot_results/generalization-preregistration-2026-11-26.md).
Commands: [generalization-extension.md](../../execution_docs/generalization-extension.md).

**Question.** On held-out, the best gate differed by model: evidence for
DeepSeek and confidence for GLM. This amendment tests whether a rule fixed in
advance predicts the better gate on models the rule was not derived from.

**Rule (fixed here, before any new-model run).** Run the agent under the
standard policy on the 100 dev pairs. Count its missing-twin outcomes using
`metrics.classify_episode`:
- if `unsupported_answer` > `exhausted`, predict that **evidence** beats
  confidence;
- if `exhausted` > `unsupported_answer`, predict that **confidence** beats
  evidence;
- if they are equal, make no prediction.

Truncated outcomes and correct abstentions do not enter the rule. On the two
original models the rule matches the held-out results (DeepSeek 36 vs 8 →
evidence; GLM 16 vs 54 → confidence). That match is **post hoc**, because the
rule was written after seeing those results. It is reported only as such and
is not evidence for the rule.

**New models.**
- `zai-org/GLM-5.3`: tests scale within one family. Cost is accounted at
  balanced prices, $0.50/$2.50 per M tokens.
- `google/gemma-4-31B-it`: a third family. Cost is accounted at $0.12/$0.60
  per M tokens.

Both passed a one-call tool-use probe on 2026-11-26.

Models excluded:
- `moonshotai/Kimi-K3.1-Pro`, the audit judge. Gate 1 kept only pairs that
  Kimi itself answered, so it would be a selected agent.
- `Qwen/Qwen3.6-35B-A3B`: flex-tier only, so it cannot run the synchronous
  loop.
- `google/gemma-4-12B-it`: its 16k context is too short.

**Fixed conditions.** Everything else is unchanged from the original runs:
- `code_sha256` 5e4d4255bc31;
- frozen pairs (`pairs_fingerprint.json` 9812ef09b184);
- turn cap 15, agent output cap 8192 (`SAIL_MAX_TOKENS` unset);
- `SAIL_REASONING_EFFORT` unset, temperature default.

The frozen gate values **transfer without recalibration**: evidence_patience 6
and confidence_threshold 0.5. This makes the test a transfer test. It also
means a gate can underperform on a new model because its value was tuned on
other models. That limitation is reported, not corrected.

**Stage A: diagnosis (dev).**
1. For each new model, run standard on the 100 dev pairs, tracked.
2. Run `python -m src.eval.failure_mode diagnose` and commit its output to
   `results/failure_mode/` in a PR **before any Stage B run starts.** The PR's
   commit time, compared with the Stage B `run_id` timestamps, is the record
   that the prediction came first.
3. If a model makes no prediction (a tie), it still runs Stage B. Its verdict
   is `no_prediction`.

**Stage B: test (held-out, 250 pairs, tracked).** Run standard, evidence
(patience 6) and confidence (threshold 0.5) for each new model.
- **Primary, one test per new model.** Compare evidence (A) against confidence
  (B) with `--compare`. Score it with `failure_mode verdict`: lenient joint
  both-decisions, mid-p McNemar, α 0.05. Verdicts:
  - `confirmed`: predicted sign and p < 0.05;
  - `directional`: predicted sign, p ≥ 0.05;
  - `contradicted`: opposite sign and p < 0.05;
  - `null`: everything else.
  The two models' tests answer one question each and are reported separately.
  They are not pooled, and no "overall" p-value is computed. Strict scoring
  is secondary.
- **Secondary.** Each gate is compared with standard. Holm runs within each
  new model over a family of 2 (evidence, confidence).
- **Descriptive.**
  - The closed-book covariate for each new model.
  - The E5.1/E5.2 analysis.
  - A cross-model figure. x-axis: the standard run's held-out shares of
    unsupported answers and turn-cap hits. y-axis: each gate's RD vs.
    standard. It covers 4 models, with the original 2 marked post hoc.

**Exclusions, fixed now.**
- A run that ends INVALID (10 consecutive truncations) or with infrastructure
  errors is re-run, not interpreted.
- If over 10% of a model's Stage A missing twins are truncated, it is
  reported, and the model's prediction is labelled unreliable before Stage B.

**Budget.** Hard stop at **$150** for the whole extension. The *projected*
total is $40–75. The projection uses token counts from the original
standard runs (about 14 M input and 0.9 M output tokens per 500 episodes):
- GLM-5.3: about $9 per 500 episodes at balanced prices, up to $16 at the
  default ASAP prices;
- gemma-4-31B: about $2–6 per 500 episodes.

Check spend after every run with `python -m src.eval.cost`. Check the Sail
dashboard as well, because the billed tier is set on the account side.
