# Methods: specification and decisions

The single home for **how the study works**: pair construction and audit,
agent policies, scoring, controls, calibration, statistics, and every accepted
decision with its rationale and citations. Results live in
[RESULTS.md](RESULTS.md); commands live in [RUNBOOK.md](RUNBOOK.md).

## How to read this file

- **Part A is the specification.** A2 amends A1; **where they differ, A2 wins.**
  A2 carries dated amendments through 2026-11-26; a later amendment wins over an
  earlier one.
- **Part B holds the accepted decisions** (2026-11-22 onward) that A2 implements,
  with literature support. B0 indexes them.
- **Part C is background**: model selection, the experiment plan, and course
  constraints. Where C differs from A or B, A and B are current.
- The November 9–12 design specs were superseded by A1 and are not reproduced;
  they remain in git history.

**Changing methodology:** update this file and the tests together, and add a
dated entry to the RESULTS.md log.

## Contents

- [Part A. Specification](#part-a-specification)
  - [A1. Base specification (2026-11-13)](#a1-base-specification-2026-11-13)
  - [A2. Run-readiness amendment and later amendments (2026-11-18 to 2026-11-26; wins over A1)](#a2-run-readiness-amendment-and-later-amendments-2026-11-18-to-2026-11-26-wins-over-a1)
- [Part B. Accepted decisions](#part-b-accepted-decisions)
  - [B0. Decision index](#b0-decision-index)
  - [B1. Truncation handling](#b1-truncation-handling)
  - [B2. Scoring rule](#b2-scoring-rule)
  - [B3. Evidence policy and forced abstentions](#b3-evidence-policy-and-forced-abstentions)
  - [B4. Thresholds and statistics](#b4-thresholds-and-statistics)
  - [B5. Held-out run design (2026-11-23)](#b5-held-out-run-design-2026-11-23)
- [Part C. Background and planning](#part-c-background-and-planning)
  - [C1. Model selection (2026-11-17)](#c1-model-selection-2026-11-17)
  - [C2. Ablation and experiment plan (2026-11-19)](#c2-ablation-and-experiment-plan-2026-11-19)
  - [C3. Course requirements](#c3-course-requirements)

---

# Part A. Specification

## A1. Base specification (2026-11-13)

*Formerly `docs/superpowers/specs/2026-11-13-ablation-readiness.md`.*

**Ablation readiness and analysis plan — 2026-11-13**

This specification supersedes the mechanics, artifact paths, audit details, and
calibration procedures in the November 9–12 specifications where they differ.
It implements the November 13 repository review. Live data/model validation is
still required; offline passing tests are not evidence of experimental validity.

### Interventions

All policies share the same base task instructions and four task tools.

| Policy | Additional mechanism | Forced stopping |
|---|---|---|
| standard | None | No |
| confidence | report_confidence | Consecutive low reports |
| evidence | Harness-owned evidence record, reinjected each turn | Progress stall |
| evidence_record | Same record/actions, reinjected each turn | No |
| scratchpad | write_scratchpad: structured notes retained in conversation | No |

The scratchpad is an ordinary conversation-memory control, not a perfectly
matched action-space control: it uses one free-text tool instead of three
record tools. Interpret contrasts accordingly. Evidence versus evidence_record
isolates the stopping package (including telling the model that stopping is
active); it does not isolate the executable rule from knowledge of that rule.

Evidence stopping remains progress-based. Only a new relation ID or a new
relation/passage link resets the clock. An existing read must precede linking;
passage semantics are NOT checked by an oracle. Duplicate links do not reset
progress or clear a reflagged gap. On a turn returning a first read of a passage,
forced evidence abstention is deferred, allowing the next model response to
incorporate that result. Rereads, failed reads, and repeated searches grant no
grace. Each distinct new read can grant one such opportunity; the turn cap still
applies. The agent's terminal answer/abstain takes precedence over forced stops.

Shared budgets: max_turns defaults 15, max_tokens defaults 1024 per completion,
MAX_TOOL_RESULT_CHARS defaults 8000 per read. Turns are not identical work across
policies; report actual tool calls, search calls, tokens, and known costs too.
Model/context capacity and parser compatibility need a real endpoint smoke test.

### Construction and audit

Same-pool fallback is removed: every replacement must be distinct from every
original pool passage by (title, text). Prefer intermediate-entity matches;
otherwise use an external non-supporting paragraph. Never use final-answer
aliases as intermediate-entity aliases. Preserve source/rationale in each pair.
If no external candidate exists, skip that example, rather than manufacture a
duplicate. Report source breakdown and inspect external fallbacks separately.

Ground #N references in decomposition queries using the corresponding answers.
Gate 1 sees no gold answer and must return a nonempty gold/alias-matching answer.
Gates 2–4 otherwise retain their previous definitions. The lexical leak screen
remains conservative; it is not a proof of answerability/unanswerability, and its
hop-1 exemption remains a known limitation requiring manual review.

Save each attempted candidate and every raw gate verdict in audit_verdicts.jsonl,
including rejected attempts and cached gate-1 verdicts. Accepted pair metadata
includes zero-based support ranks for the original question and grounded
subquestions, plus distractor rank. Fingerprints include judge model, endpoint,
sampling parameters, audit version, yield, costs, and split hashes. No credentials
are written. Re-audit with this version: old sets do not satisfy the new
construction contract, and adding metadata changes their serialized hashes.

Run `python -m src.pairs.inspect` to produce an offline report of duplicates,
cross-split question overlap, shared original passages, source counts, difficulty,
and a seeded sample of accepted/rejected audit attempts. Shared documents do not
alone prove leakage, but overlapping questions must be investigated before
claiming held-out generalization. Manually verify chains, missing relations,
style/title shortcuts, and false audit rejections; record review decisions.
Do not interpret a correct missing-twin model answer alone as proof of pool
leakage: prior knowledge is another explanation.

### Dev calibration and held-out analysis

1. Audit candidates; inspect yield and manual samples before accepting the set.
   The default target remains 100 dev + 250 held-out pairs. An undersized set is
   flagged; do not present it as the target sample size.
2. Run full-context control on all dev twins and a preselected held-out subset.
   Log matched/refused/wrong rates by condition. Leakage-rate denominator is the
   number of missing twins. Full-context capability does not prove retrieval
   difficulty. Check for title-only shortcuts during manual review.
3. Run all five policies on the same small dev subset and model configuration.
   Check errors, confidence reporting, successful links/relations (not attempts),
   read-grace behavior, support retrieval, and cost. Do not launch held-out runs
   with inert interventions or unresolved endpoint failures.
4. Sweep confidence thresholds 0.2/0.3/0.4/0.5 and evidence patience 2/3/4/6 on dev.
   Selection objective is BOTH-twin success, then available success, then fewer
   mean turns across conditions. Exact ties favor the lower sorted grid value.
   Save all raw trajectories and the chosen configuration. Any infrastructure
   error invalidates calibration selection. Freeze selected knobs before held-out.
5. Primary comparisons: evidence versus standard and versus confidence, paired by
   question. Report both-decisions-rate difference/95% paired bootstrap CI plus
   per-condition differences (available accuracy, missing abstention). Component
   comparisons with evidence_record and scratchpad are secondary. Lenient answer
   matching and within-condition gaps remain descriptive.
6. Difficulty strata are defined before evaluation: outside grounded top-5 if any
   available support ranks >=5 (zero-based) for its grounded subquestion; otherwise
   within top-5. Also report original-question ranks. These are retrieval proxies,
   not guarantees of agent difficulty; report counts and avoid claims about hard
   retrieval if the difficult stratum is absent or too small. Analyze source types
   separately to expose fallback-specific artifacts. Do not tune strata on outcomes.
7. Use identical dataset, model, sampling, context/read limits, and turn budget
   within comparisons. CLI --seed is the construction/run label; provider sampling
   seed comes from <PREFIX>_SEED. Do not label runs with changed CLI seeds as model
   replications. For multiple genuine sampling seeds, compare within seed and use
   a question-clustered analysis across replications; do not concatenate JSONL files
   (the comparator rejects duplicate pair/condition rows).

The comparator requires complete identical twin coverage, compatible provenance,
and no infrastructure-error outcomes. Hash mismatches and duplicate rows fail.
Legacy files require --allow-legacy-results and are marked descriptive. Joint CI
resamples questions, keeping both twins together. No multiple-comparison-adjusted
significance claim is implemented; report estimates/CIs and label secondary tests.
A budget/power decision and exact model list remain empirical preregistration items.

### Artifacts and execution

Each run gets a unique ID; default result filenames use it. Explicit existing
--out files fail rather than truncate. Every episode stores dataset digest,
configuration, raw assistant/tool calls, arguments, responses/errors, confidence,
record state, successful mutations, usage, and actual tool counts. Evaluation-only
support-read IDs never enter the agent prompt. Infrastructure failures remain
visible. Full-context and calibration save separate artifacts; tracking receives
full-context summaries and run metadata. Audit/data artifacts are not generated
by code tests.

Modal starts the complete `vllm serve` process behind `modal.web_server`, using
the printed HTTPS endpoint plus /v1 (not localhost port forwarding). The runner
forwards pairs, max turns, and stopping parameters and sets /root as its working
directory. vLLM defaults to 0.21.0, configurable via VLLM_VERSION. Actual model,
parser, memory capacity, remote tracking, and serving are unverified until a user
runs a live pilot. No containers or paid calls are part of this implementation.

## A2. Run-readiness amendment and later amendments (2026-11-18 to 2026-11-26; wins over A1)

*Formerly `docs/superpowers/specs/2026-11-18-run-readiness.md`.*

**Run readiness amendment — 2026-11-18**

Amends the [November 13 spec](#a1-base-specification-2026-11-13); where they differ,
this document wins. Branch: `fix/run-readiness-2026-11-18`. No frozen data existed
when these changes were made, so the changes to construction cost nothing to adopt. **Audit
version is now `3`.** Any set frozen under v2 must be re-audited, not relabeled.

How the evidence was gathered: the repo's own construction code was run offline on
MuSiQue train (2-hop pool: 14,376 questions), seed 0. There were no model calls.

### What changed and why

#### 1. The audit pays only for verdicts that matter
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

#### 2. One tokenizer for documents and queries
**Problem.** BM25 used `.lower().split()`, so punctuation stayed on tokens. Every
MuSiQue question ends in "?", and `"born?"` never matched `"born"`. The true
paragraph's score halved in a minimal example. This affected agent search, the
gate-3 rank, and the difficulty strata. The query-side tokenization was also
copied in three places, despite the AGENTS.md rule of one shared tokenizer.

**Change.** `src/env/retrieval.py` now owns `tokenize()` (`\w+`, lowercased) and
`rank_positions()`. The environment's search, the audit's gate 3, and the difficulty
diagnostics all call them. Ties keep pool order.

#### 3. Harness: no lost answers, no whole-pool search
- **Plain-text turns.** A turn with no tool call now gets one fixed user message
  (`TEXT_TURN_REMINDER`, identical for all policies): call answer or abstain.
  Before this, a model that wrote "The answer is X" in prose was never graded
  and ran to the cap as `exhausted`. Traces mark these turns with `reminded: true`.
- **Search `k` capped at 5** (`MAX_SEARCH_K`, also stated in the tool schema).
  With `k=20` the agent could pull the entire 20-passage pool in one call and
  skip retrieval altogether.

#### 4. Parallel episodes
`--workers N` runs episodes concurrently for main runs, `--pilot` and `--calibrate`.
Episodes are independent, so this changes wall-clock time only. Rows are written
in the same pair/condition order as a sequential run (tested). The 5-consecutive-error
abort still applies in output order and cancels episodes that have not started.
`LLMClient` is now thread-safe: totals are updated under a lock, and per-call
`last_*` stats are thread-local. The harness was already reading those stats
right after its own call. Default is `--workers 1`. Use 4–8, and lower it if
the provider returns 429s.

#### 5. Analysis and provenance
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

#### 6. New tools
- `python -m src.smoke_test` makes a few cents of live calls before the audit. See the
  [runbook](RUNBOOK.md#a1-main-runbook-2026-11-18-smoke-test-to-held-out).
- `python -m src.eval.render_trace` prints readable trajectories for manual
  review. With `--pairs`, it adds evaluator-only annotations.

### Open decision (team): the title list in the task prompt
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

#### Resolution (2026-11-19): option 1 chosen

The team chose **option 1**. `render_task` now sends the question and the
search/answer/abstain instruction only; it lists no pool titles. Search
results still return `idx, title, snippet`, so titles remain discoverable
through retrieval, and nothing else in the prompt changed. The change is
confined to `src/agents/prompts.py` plus tests in `tests/agents/test_harness.py`
(the task turn has no title list; search results still show titles).
`render_trace` renders the question, not the task prompt, so it needed no
change. Pilot/held-out episodes run before this change are not comparable on
this axis (`code_sha256` differs); the audit itself is unaffected.

### Unchanged
Policies, stopping rules, grid values, the selection objective, the 100/250 split
targets, judge/agent separation, the tracking guard, and the paired statistics are
all unchanged.

### Amendment 2026-11-19: pilot readiness

Branch `fix/pilot-readiness-2026-11-19`. Rationale and evidence:
[RESULTS.md B10](RESULTS.md#b10-2026-11-19-pilot-readiness-review).
No agent episodes had run under the current prompt, so nothing needs re-running.

#### 1. Minimal-answer instruction (all policies)
`SYSTEM_STANDARD`, which every policy prompt extends, now ends with: give only the
minimal answer (a name, date, number or place, as short as the passages state it),
not a sentence. Reason: strict scoring is exact match after normalization, and in
the 2026-11-18 trial audit 7 of 9 gate-1 mismatches were correct but wordy answers.
The audit fixed this for the judge with the same kind of instruction; agents lacked
it. This changes `code_sha256`, so pre-change episodes are not comparable.

#### 2. Exhausted-as-abstain sensitivity (descriptive, secondary)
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

#### 3. Turn cap
*Superseded by the 2026-11-20 amendment (A): the pilot now uses 15, with a probe at 8.*
The pilot uses `--max-turns 8` (decision 2026-11-17, `model-fit-review`). Standard
is also piloted at 15 so the exhausted rate can be compared across caps. Since then
two changes have made the task harder: search returns at most 5 hits, and the task
prompt lists no titles.
**Pending (team):** after the pilot, freeze one cap for calibration and held-out runs
and record it here. `--compare` already refuses runs whose `max_turns` differ.

#### 4. Engagement thresholds — proposed, pending team sign-off
Fixed before pilot outcomes are seen. A policy × model cell counts as engaged when
the pilot shows:
- evidence / evidence_record: `relation_engaged_rate` ≥ 0.5 (share of episodes with
  at least one successfully recorded relation);
- confidence: `report_turn_rate` ≥ 0.8 (share of turns carrying a confidence report);
- scratchpad: no metric yet; check by reading traces (`render_trace`).

A cell below threshold does not go to held-out as-is, per the "no inert interventions"
rule. Either fix the prompt (then re-run the pilot) or document the cell as a
model-scope limitation. `engagement_summary` now reports both rates.

#### 5. Scoring rule — unchanged, pending team confirmation
Strict stays primary and lenient descriptive. The pilot reports the gap between
strict and lenient available-twin accuracy. If the gap stays large even with the
minimal-answer instruction, the team decides before held-out whether to change the
primary metric. It is not changed after outcomes are seen.

### Amendment 2026-11-20: fixes from the live smoke test

Evidence: [RESULTS.md B11](RESULTS.md#b11-2026-11-20-smoke-test)
(one pair, both agent models, all five policies). These are mechanical fixes,
justified by reading the traces, not by comparing outcomes across policies. They
change `code_sha256`; no pilot, calibration or held-out episodes exist yet, so
nothing needs re-running except the smoke test itself.

#### A. Turn cap: 15 (supersedes the 2026-11-19 §3 pilot cap of 8)
GLM-5.3-Flash needed 8–12 turns to abstain correctly on missing twins, so at 8
most of those episodes would end `exhausted` and the cap would decide the
outcome. The reason for choosing 8, near-exhaustive reading of the 20-passage
pool, was not observed: no episode read more than 6 passages (with search k ≤ 5
and no titles in the task prompt). The pilot uses `--max-turns 15` for every
policy (the CLI default), plus one standard run at 8 as a probe. The cap is
confirmed after the pilot and then frozen for calibration and held-out runs.

#### B. The task turn states the turn budget (all policies)
`render_task(twin, max_turns)` adds: "You have at most N turns (each of your
responses is one turn and may contain several tool calls). Call answer or abstain
by turn N." Before this, the prompt only said "before the turn limit", so
`exhausted` partly measured not knowing the limit. The wording is identical for
every policy (tested).

#### C. An empty evidence record no longer reads as "resolved"
With no relations noted, `EvidenceRecord.render()` now says "Required relations:
none noted yet. Use note_relation to record each relation the question requires,
then link_passage after reading a passage that supports it." It previously
rendered "Unresolved evidence: none", which tells the model nothing is missing.
In the smoke test, GLM under the evidence policy never noted a relation, so the
progress-based stop (which needs unresolved relations) could not fire, and it
looped to the cap. The stopping rule itself is unchanged. This affects the
evidence and evidence_record policies equally.

#### D. A repeated identical search is annotated (all policies)
A search whose tokenized query and k match an earlier search in the same episode
returns `{"results": [...], "note": "This query is identical to an earlier one in
this episode; the results are unchanged."}`. A first occurrence keeps the plain
list shape. The note is deliberately neutral: it does not suggest answering or
abstaining, so it does not steer the decision under study. Motivation: GLM
repeated the same two queries for 10 turns. Tokenization is the shared
`src/env/retrieval.tokenize`.

#### E. Confidence travels on every task call (confidence policy only)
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

### Amendment 2026-11-22: pre-calibration scoring decisions (implemented)

Branch `feat/pre-calibration-scoring`. Decisions: [METHODS.md Part B](#b0-decision-index)
(accepted by the team 2026-11-22). Re-scored pilot and the size of each change:
[RESULTS.md B19](RESULTS.md#b19-2026-11-22-pre-calibration-scoring).
These were fixed before any calibration run. **Supersedes** the 2026-11-19 §5
(strict primary) and the "unchanged" note on the selection objective's metric.
The harness and LLM-client edits change `code_sha256`, so pilot episodes are not
`--compare`-compatible with new runs.

#### A. Truncation ([B1](#b1-truncation-handling))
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

#### B. Forced abstentions ([B3](#b3-evidence-policy-and-forced-abstentions))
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

#### C. Scoring rule ([B2](#b2-scoring-rule)), team interpretation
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

#### D. Engagement floors ([B4](#b4-thresholds-and-statistics), Decision A)
Rates stay as reported, with no exclusion. `engagement_summary` adds k/n counts
(`relation_engaged`, `report_turns`, `forced_abstain`); `pool_engagement` pools them
across cells. The pooled level is where the claim is made.

#### Intervals
Every rate a decision wants an interval for is a `{"k", "n", "rate",
"interval_method", "interval"}` count (`src/eval/report.py: count()`). The
single integration point `src/eval/report.py: _interval()` calls
`src/eval/stats.py` (merged from `feat/paired-statistics`): `wilson_95` gives
`{"lo", "hi"}` for rates, and `clopper_pearson_one_sided_lower_95` gives
`{"lower"}` for the engagement floors, per cell and pooled. `interval` is
`None` only when n = 0.

#### Paired inference in `--compare` (Decision B)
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

#### Holm across contrasts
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

#### Truncation cost guard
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

### Amendment 2026-11-23: reviewed pair annotations (alias contamination, degenerate pairs)

Branch `feat/pair-annotations`. Source: the manual review of the frozen set
`audit_20261122-035722` (`RESULTS.md B20`) plus a
scan for aliases equal to an intermediate hop answer. The team accepted both
decisions. Record: [RESULTS.md B21](RESULTS.md#b21-2026-11-23-pair-annotations).
The frozen pair files, their fingerprint, the audit and construction
(`src/pairs/*`, gate 1) are **unchanged**.

#### The annotation file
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

#### A. Alias contamination (6 pairs): hop-1 answers never credited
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

#### B. Degenerate pairs (2 pairs): kept, plus a sensitivity analysis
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

### Amendment 2026-11-24: model-call behavior (truncation re-ask, timeout, workers)
Source: [RESULTS.md B27](RESULTS.md#b27-2026-11-24-llm-call-performance).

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

### Amendment 2026-11-26: generalization extension (pre-registration)
Team decision (Juliana and Olivia), 2026-11-26. Tool:
`src/eval/failure_mode.py`. Results doc:
[RESULTS.md B29](RESULTS.md#b29-2026-11-26-generalization-pre-registration).
Commands: [RUNBOOK.md B7](RUNBOOK.md#b7-generalization-extension).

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

### Amendment 2026-11-27: closed-book error rows and lenient-match edge cases

*Team decisions on findings steps 3 and 4 (RESULTS A1), recorded by Juliana
2026-11-27. Log: [RESULTS B33](RESULTS.md#b33-2026-11-27-closed-book-exclusion-and-scoring-edge-cases).*

**1. Closed-book error rows (step 3): exclude, never relabel.**
- **What:** the GLM-5.3-Flash closed-book probe keeps 2 truncation errors
  (p0145 dev, p0550 held-out) after the medium-effort rerun. They are
  **excluded from the memorization covariate**: those pairs fall in the
  `not_probed` stratum and stay in every outcome table, so the covariate
  is n = 348.
- **Rejected alternative:** scoring them "not answered from memory". A
  truncated probe is no evidence either way.
- **Implementation:** `src.eval.analysis --closed-book-exclude <pair_id> ...`.
  - Only the named *error* rows are dropped, and provenance records them per
    file.
  - Any other error row is still refused, and so is a named pair that is an
    error row in no file. The flag therefore cannot drop valid probe rows.
- **Scope:** the same rule applies to any later closed-book file. Each
  exclusion is named explicitly on the command line and reported.

**2. p0060 lenient false credit (step 4): known limitation, no annotation edit.**
- **The issue:** gold "Catawba County" has the alias "Catawba County, North
  Carolina", so bidirectional lenient containment credits the state "North
  Carolina".
- **Measured impact, across every stored run (2026-11-27):** 1 episode, a
  gemma-4-31B standard *dev* available twin
  (`standard_dev_google-gemma-4-31b-it_20261126-180539_b8d1c686`). p0060 is a
  dev pair, so no held-out result is affected. Strict scoring never credits
  it.
- **Why not edit `pair_annotations.json`:** it would change the annotation
  hash every stored result is scored against, and retroactively re-score the
  pre-registered Stage A dev counts (B29/B30) for a one-episode effect. It
  is reported as a limitation instead.
- **The same reasoning covers the two lenient *misses*** found in the trace
  review: p0064 '1931–1934' vs 'between 1931 and 1934'; p0075 'Portland,
  Jamaica' vs 'parish of Portland'. These are under-credits, and also dev.
- **Revisit after Dec 4:** a future audit version should add p0060 to the
  reviewed list.

**3. p0089 / p0213 (step 4 check): not duplicates; shared final hops are
pervasive.**
- `src.pairs.inspect` reports no duplicate pair IDs, pools or question
  overlap. The two pairs ask different hop-1 questions (Shai Hills / Korle
  Gonno → Ghana) and share the final hop (MuSiQue 55584, Ghana's Speaker of
  Parliament).
- This is common across the frozen set: **71 final-hop IDs are shared by 160
  of the 350 pairs**. Pairs are therefore not fully independent at the
  sub-question level. Pair-level CIs treat them as independent, and this is
  reported as a limitation.
- Both pairs stay in the set.

---

# Part B. Accepted decisions

## B0. Decision index

*Formerly `docs/decisions/README.md`.*

**Pre-calibration decisions — 2026-11-22**

Four team decisions were pending after the trial-pair pilot
(`RESULTS.md B12`, Next section). On 2026-11-22 we ran a
literature review per decision (four parallel research agents), then an
independent verification agent re-checked every claim against its cited source
before anything here was frozen. Course constraints
(`C3`): workshop-level scope, report due Dec 4 2026.

| Doc | Decision | Status |
|---|---|---|
| [B1](#b1-truncation-handling) | Raise output cap to 8192; truncated episodes stay failures with a `truncated` status column | Accepted 2026-11-22; implemented (see Implementation note) |
| [B2](#b2-scoring-rule) | Lenient primary + strict secondary; support (all supporting paragraphs read) reported as a separate axis, never folded into the headline | Accepted 2026-11-22; implemented (see Implementation note) |
| [B3](#b3-evidence-policy-and-forced-abstentions) | Keep evidence/evidence_record contrast; report forced-abstain rate as its own axis; re-run render-controlled before attribution | Accepted 2026-11-22; implemented (see Implementation note) |
| [RESULTS.md B16](RESULTS.md#decision-keep-the-frozen-set-recommended-2026-11-22) | Keep `audit_20261122-035722` despite 1024-token judge truncation; report selection effect; fix cache/config before any future audit | Accepted 2026-11-22 |
| [RESULTS.md B20](RESULTS.md#decisions-accepted-2026-11-23) | Manual-audit gate on validity (Q1, Q2, Q4); Q3 descriptive; ignore reviewed contaminated aliases at scoring; keep degenerate pairs + sensitivity analysis | Accepted 2026-11-23 |
| [B4](#b4-thresholds-and-statistics) | Keep 0.5/0.8 engagement floors, reframed as pre-registered bounds (claim at pooled level); Wilson CIs, mid-p McNemar on twin pairs, Holm correction, stated MDE | Accepted 2026-11-22; implemented (see Implementation note) |
| [B5](#b5-held-out-run-design-2026-11-23) | Holm per model (2 families of 4); GLM primary model; core = standard/evidence/evidence_record, ablations = confidence + cap 8 on GLM; truncation diagnostic folded into calibration; controls now, calibration gated on audit; second rater before report | Accepted 2026-11-23 |

Each doc records the decision, the rationale, the citations it rests on, and
which citations could not be verified. Sources marked **[preprint]** were not
peer-reviewed at verification time; none of the decisions rests on a preprint
alone.

**Process note (for the report's method section).** The review was run before
looking at new pilot data (preregistration rationale: Nosek et al. 2018,
https://doi.org/10.1073/pnas.1708274114), and the scoring/threshold decisions
were frozen before calibration runs, so the held-out evaluation has no
researcher degrees of freedom in these choices (Simmons et al. 2011,
https://doi.org/10.1177/0956797611417632).

## B1. Truncation handling

*Formerly `docs/decisions/truncation-handling.md`.*

**Decision: truncation handling — 2026-11-22**

**Status:** frozen; accepted by the team 2026-11-22 (see Implementation note)
**Question.** All 25 `error` episodes in the pilot are
`finish_reason='length'` on both attempts, concentrated in GLM's long
missing-twin episodes (mean 12.6 turns). Options were (a) bump the per-call
output cap (4096 → 8192), (b) score truncated episodes as neutral/excluded,
(c) keep scoring them as failures.

### Decision

**(a) + (c): raise the cap to 8192 and keep truncated episodes counted as
failures in the headline success rate.** Add an explicit `truncated` terminal
status beside `correct`/`incorrect` and report per cell
`correct / incorrect / truncated (output-cap)`. Any cap-free number on the
non-truncated subset is a clearly labelled sensitivity analysis only.

Treat the cap bump as a **diagnostic, not a presumed fix**: the replication
literature on output-cap artifacts finds caps explain only part of apparent
"reasoning failures," so after re-running we report whether the truncated
episodes vanished (capacity artifact) or merely lengthened (genuine behavior,
now measurable).

### Rationale

- **(b) is the wrong direction for this field.** Every benchmark checked that
  faces this problem keeps failed attempts inside the denominator and adds a
  cause-specific rate beside the success metric: AgentBench reports Context
  Limit Exceeded / Task Limit Exceeded as separate terminal states (Liu et al.,
  ICLR 2024, arXiv:2308.03688); OSWorld awards 0 only when the goal is
  neither achieved nor infeasibility correctly predicted — partial credit
  exists below full completion (Xie et al., 2024, arXiv:2404.07972); WebArena reports unachievable tasks as
  their own column (Zhou et al., 2023, arXiv:2307.13854); SWE-bench scores
  failed patches 0 and only excludes at dataset construction (Jimenez et al.,
  ICLR 2024, arXiv:2310.06770); MuSiQue itself gives a pair 0 points if either
  sufficiency call is wrong — no exclusion path (Trivedi et al., TACL 2022,
  arXiv:2108.00573). HopRefusalBench names our exact failure mode
  ("Search-Exhausted Halting", SEH) and publishes per-model rates rather
  than excluding it
  (Xie et al., 2026, arXiv:2608.01358 **[preprint]**).
- **Legitimate exclusions are of defective tasks, applied uniformly** — HAL
  excluded a whole scaffold after finding a bug (Kapoor et al., 2025,
  arXiv:2510.11977 **[preprint]**), and log-analysis work excluded flawed
  benchmark tasks (Kirgis et al., 2026, arXiv:2605.08545 **[preprint]**).
  Excluding one model's cap-limited episodes is structurally different and
  asymmetrically favors the long-episode cell.
- **The field's documented sin is over-leniency** — the Agentic Benchmark
  Checklist found benchmarks counting "an agent that does nothing" as
  successful (Zhu et al., 2025, arXiv:2507.02825 **[preprint]**); moving
  errored episodes out of the denominator pushes the same way.
- **(a) is well supported:** 4096 is below every provider default for these
  models (DeepSeek defaults 8K non-thinking; GLM allows up to 128K output;
  vendor docs prescribe raising `max_tokens` over retrying at the same cap —
  DeepSeek https://api-docs.deepseek.com/api/create-chat-completion, Anthropic
  stop-reasons docs). Budget-constrained-search results show multi-hop
  synthesis specifically benefits from 4k→16k completion budgets (McCleary &
  Ghawaly, 2026, arXiv:2603.08877 **[preprint]**).
- **But caps are contested as a full explanation:** Lawsen's comment on *The
  Illusion of Thinking* shows a low cap manufacturing spurious failures
  (arXiv:2506.09250 **[preprint]**); the follow-up replication finds output
  constraints explain only part of the collapse (Dellibarda Varela et al.,
  2025, arXiv:2507.01231 **[preprint]**). Hence: raise, re-run, observe.
- **Reporting template:** a structured count per failure category, as the
  benchmark-disclosure audit demands (Moghadasi & Ghaderi, 2026,
  arXiv:2605.21404 **[preprint]**); exclusions, if any, disclosed per-arm with
  reasons, CONSORT-style (Schulz et al., BMJ 2010,
  https://doi.org/10.1136/bmj.c332). At n=16 per cell, 25 episodes
  concentrated in one model's missing twins is too large a share for a
  re-scored headline to survive scrutiny.

### Not verified / caveats

- No verified numeric convention exists for output caps in ReAct harnesses;
  defaults observed range widely (smolagents 2048–4096, vendor defaults 8K+).
- AgentBoard's per-task turn caps are verified, but an explicit exclusion
  policy in it is **not** — do not cite AgentBoard for episode handling.
- GAIA exists but no step-limit or error-handling policy could be verified in
  it; do not cite GAIA for this decision.
- Whether GLM's long episodes are *caused* by the 4096 cap or merely
  correlated is empirically undetermined by any source read; only the
  diagnostic re-run can answer it.

### Implementation note 2026-11-22

Accepted by the team and implemented on `feat/pre-calibration-scoring` (spec
amendment 2026-11-22 §A).
- **Correction to the question above:** the pilot ran at **1024** output tokens
  (`run_config.max_tokens` in every `results/pilot/*.jsonl` row; `SAIL_MAX_TOKENS`
  was unset and the code default was 1024), not 4096. The bump is 1024 → 8192.
- `AGENT_MAX_TOKENS = 8192` in `src/agents/llm.py` is the default for
  `LLMConfig` and `<PREFIX>_MAX_TOKENS`; the judge builder keeps its own default.
  The value is recorded in `run_config.max_tokens` and run metadata.
- The harness ends an episode whose completion is cut off twice
  (`LLMTruncationError`) with action `truncated`. `classify_episode` scores it
  as category/status `truncated`, a failure under every rule, and reads legacy
  `error` rows with a `finish_reason='length'` reason the same way.
- It is not an infrastructure error: no abort streak, and `--compare` /
  `--calibrate` accept it. Real `error`s are still refused.
- A separate cost guard aborts a run after 10 consecutive truncated episodes
  (pilot maximum: 2), as a likely misconfigured cap. It writes
  `<results>.jsonl.invalid.json`, which `--compare` refuses. Individual
  truncated episodes are scored the same either way.
- Per cell: `status_counts` (`correct / incorrect / truncated / error`).
  The non-truncated subset is `sensitivity_non_truncated`, labelled as a
  sensitivity analysis.
- Re-scored pilot: 25 truncated episodes (22 on missing twins, 3 on available
  twins). See `RESULTS.md B19`.

## B2. Scoring rule

*Formerly `docs/decisions/scoring-rule.md`.*

**Decision: scoring rule (strict vs lenient) — 2026-11-22**

**Status:** frozen; accepted by the team 2026-11-22 (see Implementation note)
**Question.** Freeze the scoring rule before calibration. The pilot found a
strict-vs-lenient gap on available (answerable) twins only for GLM (~19% in
3 of 5 policies; `unsupported_answer` 2–3 per run), while DeepSeek is ≤6% in
4 of 5. No gap on missing twins (abstain is abstain).

### Decision

**Lenient (semantic equivalence) as the primary headline; strict as a
secondary reported everywhere; and the evidence-quote validator mandatory
under BOTH rules, so `unsupported_answer` still fails.**

Correctness and support are scored as **separate axes**:
- primary: correct answer (lenient/semantic equivalence);
- secondary (every table): strict/wording-exact score;
- support gate: the answer must be backed by the judge-validated evidence
  quote regardless of rule — a right answer with unsupported wording is a
  *support* failure, reported as such, not silently passed or failed.

### Rationale

- **A pure wording-strictness penalty is not the standard.** The
  answer-equivalence literature is convergent that strict lexical matching
  under-scores semantically correct answers: Bulian et al. (EMNLP 2022,
  arXiv:2202.07654) show token-level EM/F1 "do not distinguish between
  significant and insignificant span differences" and define an asymmetric
  equivalence (equivalent-or-better passes; *extra irrelevant* content
  fails); SAS (Risch et al., MRQA 2021, arXiv:2108.06130) — lexical metrics
  cause "treating correct answers as false"; Si et al. (EMNLP 2021,
  arXiv:2109.05289) — alias expansion raises exact match on all datasets;
  PEDANTS (Li et al., Findings EMNLP 2024, arXiv:2402.11161) — trained
  matchers beat EM and stay interpretable. MuSiQue itself scores answer
  **F1**, not EM (Trivedi et al., TACL 2022, arXiv:2108.00573).
- **But "correct yet unsupported" is a real, separately-scored failure in
  the field** — lenient scoring must not erase it. GAIA grades by
  deterministic normalized quasi-exact match (Mialon et al., 2023,
  arXiv:2311.12983 **[preprint]**); τ-bench's reward hard-requires
  "all necessary information" (Yao et al., 2024, arXiv:2406.12045
  **[preprint]**); Agent-as-a-Judge uses "explicit, binary" per-requirement
  rubrics (Zhuge et al., 2024, arXiv:2410.10934 **[preprint]**); and the
  support-verification line scores support as its own axis — ALCE citation
  recall/precision (Gao et al., EMNLP 2023, arXiv:2305.14627), FActScore
  (Min et al., EMNLP 2023, arXiv:2305.14251), Ragas faithfulness (Es et al.,
  2023, arXiv:2309.15217 **[preprint]**). **GLM's `unsupported_answer`
  pattern is exactly this axis** — the pilot's signal survives under this
  decision instead of being scored away.
- **Judge-bias literature cuts against both pure poles.** Lenient judges are
  inflated by verbosity and adversarial persuasion (Zheng et al., NeurIPS
  2023, arXiv:2306.05685; Hwang et al., 2025, arXiv:2508.07805
  **[preprint]**) and by confident hedging; judges show "a notable lack of
  robustness in the presence of epistemic markers" (Lee et al., NAACL 2025,
  arXiv:2410.20774) — wording alone is a noisy signal under either rule.
  Documented leniency is a known judge failure mode (Thakur et al., GEM²/ACL
  2025, arXiv:2406.12624). This is why correctness and support are separate
  axes rather than one blended judgment.
- **Dual reporting is the expected shape.** SQuAD EM+F1 (Rajpurkar et al.,
  EMNLP 2016, arXiv:1606.05250), HELM's multi-measure reporting (Liang et al.,
  TMLR 2023, arXiv:2211.09110), and Length-Controlled AlpacaEval's
  raw-plus-debiased pair (Dubois et al., COLM 2024, arXiv:2404.04475) all
  report a strict and a soft number together.
- **Validation obligations before calibration** (from the judge-validity
  literature): freeze the rubric text; report judge self-consistency; do a
  human spot-check; treat the strict/lenient gap itself as a
  measurement-robustness result to report (cf. FormatSpread ranges, Sclar et
  al., ICLR 2024, arXiv:2310.11324). Our judge-validity census
  (`RESULTS.md B9`) is the in-house part of this.

### Caveats / not verified

- Agent-as-a-Judge, Hwang, Ragas, SimpleQA, Schroeder & Wood-Doughty, PoLL,
  and the Judge Reliability Harness are arXiv-only; no decision rests on
  them alone.
- GAIA's scorer *code* could not be fetched (404s); only the paper's
  "quasi exact match" description is cited.
- The Judge Reliability Harness citation (arXiv:2603.05399) was verified via
  the arXiv API as a 2026 workshop preprint only.

### Implementation note 2026-11-22

Implemented on `feat/pre-calibration-scoring` (spec amendment 2026-11-22 §C).
**Team interpretation (decided 2026-11-22):** the evidence-quote validator in
this decision belongs to the audit judge. Agent episodes produce no evidence
quote, so for agent scoring the "support gate" is the **separate support axis**
given by the existing evaluation-only telemetry `retrieval.all_present_support_read`
(the agent read every support paragraph present in its pool). The team chose
this interpretation. Support is reported beside correctness and is never folded
into headline success.
- **Primary = lenient:** `Outcome.success` = `answers_match` OR
  `answers_match_lenient` with the default bidirectional direction (unchanged).
  The OR only keeps exact one-character answers, which the containment guard
  skips, passing; it affects 0 pilot episodes.
- **Secondary = strict:** `Outcome.success_strict`, with `*_strict` keys in
  `aggregate`, `--compare`, calibration tables and wandb. Unsuffixed keys are
  lenient. Available answers that match only leniently get category
  `correct_lenient_only`.
- **Support axis:** `support.correct_and_support_read` and `..._strict` (k/n)
  and `correct_with_support_read_rate(_strict)`. Evaluation-only; never enters
  a prompt.
- Defaults switched: `cross_policy_ci` / `joint_policy_ci` default metric,
  `--compare` headline keys, the calibration selection objective
  (`selection.json: primary_metric`), wandb summary and `render_trace`.
- Lenient direction: 0 of 176 answered available pilot episodes change outcome
  under `require_gold_in_pred=True`, so the direction does not matter on the
  pilot.
- Re-scored pilot (lenient vs strict joint rate): GLM gains 0.06–0.19 in 5 of 6
  cells; DeepSeek gains 0–0.06. See
  `RESULTS.md B19`.

## B3. Evidence policy and forced abstentions

*Formerly `docs/decisions/evidence-policy-forced-abstains.md`.*

**Decision: evidence-policy forced abstains — 2026-11-22**

**Status:** frozen; accepted by the team 2026-11-22 (see Implementation note)
**Question.** The evidence policy's forced stop fires prematurely on
answerable twins (~4/16, both models); `evidence_record` showed zero forced
abstains on DeepSeek, suggesting the record rendering matters. Keep, fix, or
drop the evidence vs evidence_record contrast, and how should forced
abstains be scored?

### Decision

1. **Keep the contrast** — it is the one condition that appears to suppress
   misfires, and the literature treats its blind spot (gate calibration) as
   an open measurement target.
2. **Fix the reporting before trusting the effect:** score a forced abstain
   on an answerable twin as a **coverage loss, its own outcome category** —
   never folded silently into accuracy. Per cell report four numbers:
   (i) answer accuracy on answerable twins; (ii) correct-abstain rate on
   missing twins; (iii) forced-abstain rate on answerable twins, with CI;
   (iv) a joint capability/reliability scalar (RA-F1-style harmonic mean or
   Effective Reliability) **alongside** the split, never instead of it.
   Use Selective Prediction Recall (fraction of originally-answerable items
   still answered) as the named misfire metric.
3. **Do not yet credit evidence_record's advantage to the mechanism.** It
   changes *rendering*, a documented confound. Before attribution: re-run
   render-controlled with adequate n, report effect sizes with CIs, and add
   item-level analysis showing the stop responds to the stated evidence
   condition rather than to prompt format. Until then the advantage is
   reported as an observed contrast, not a mechanism claim.

### Rationale

- **Every framework with a support gate reports the false-abstain direction
  as its own number.** AbstentionBench adds precision "to account for
  over-abstention" and F1 to balance it (Kirichenko et al., 2025,
  arXiv:2506.09038 **[preprint]**); the TACL abstention survey pairs
  false-answering (URUP) with false abstention (ARSP) plus coverage metrics
  and says "no single metric captures all aspects" (Wen et al., TACL 2024,
  arXiv:2407.18418); XSTest reports safe-prompt refusal rate as its own
  measure, separate from unsafe-prompt refusal
  (Röttger et al., NAACL 2024, arXiv:2308.01263); OR-Bench likewise reports
  over-refusal on benign prompts as its own number (Cui et al., ICML 2025,
  arXiv:2405.20947); BLINDSPOT makes "Over-Refusal" one of five trajectory
  labels (Asif et al., 2026, arXiv:2609.16305 **[preprint]**).
- **~4/16 misfires is expected behavior for a hard threshold, not a broken
  arm.** The reject tradeoff is classical (Chow, IEEE TIT 1970,
  https://doi.org/10.1109/TIT.1970.1054406); selective prediction
  formalizes it as a risk–coverage point (Geifman & El-Yaniv, NeurIPS 2017,
  arXiv:1705.08500). The question is where the operating point sits, not
  whether to keep the gate.
- **The canonical fix direction is "demand more evidence before abstaining"**
  — exactly what the record plausibly does. ReCoVERR recovers "up to 20%
  more questions" by gathering evidence instead of abstaining (Srinivasan
  et al., Findings ACL 2024, arXiv:2402.15610); sufficient-context work
  gates on sufficiency before answering (Joren et al., 2024,
  arXiv:2411.06037 **[preprint]**; Chen et al., 2026, arXiv:2609.37469
  **[preprint]**, which judges sufficiency before any answer exists). Post-hoc trigger mitigation is an accepted iteration route
  (Yuan et al., 2025, arXiv:2510.08158 **[preprint]**).
- **But the render confound is documented:** a 2026 study found an apparent
  gain of 0.182 where "the fine-grained mechanism residual is
  indistinguishable from zero" and concludes "evaluations should hold render
  fixed" (Jiang et al., 2026, arXiv:2607.16019 **[preprint]**). With n=16
  and zero misfires, evidence_record's advantage is not yet attributable.
- **The closest precedents support keeping abstention scored in-denominator:**
  SQuAD 2.0 gives abstention on an answerable item 0 (Rajpurkar et al., ACL
  2018, arXiv:1806.03822); MuSiQue's own twin design pairs answerable and
  unanswerable instances and scores them jointly with 0 credit for a wrong
  sufficiency call (Trivedi et al., TACL 2022, arXiv:2108.00573); a 2026
  MuSiQue search-agent paper reports Acc / Refuse rate / RA-F1 by
  configuration on MuSiQue (Appendix F)
  (Zhang et al., 2026, arXiv:2607.10738 **[preprint]**).
- **Off-the-shelf groundedness metrics don't cover this:** AIS measures
  support independent of correctness and has no refusal score (Rashkin et
  al., 2021, arXiv:2112.12870); attributed QA separates EM from attribution
  but defines no abstention category (Bohnet et al., 2022, arXiv:2212.08037
  **[preprint]**); ALCE assumes every sentence is worth citing (Gao et al.,
  EMNLP 2023, arXiv:2305.14627); Self-RAG's IsSup flag is the closest
  structural analog to our forced stop and reports no misfire rate (Asai et
  al., 2023, arXiv:2310.11511) — which is precisely the gap our contrast
  measures.
- **Near-miss context is where gates misfire by design:** frozen-RAG models
  abstain reliably on missing evidence but still answer 41.6% of misleading
  near-miss questions; tightening the gate "discards many correct answers"
  (Setiawan, AACL-IJCNLP 2026, arXiv:2608.22228). Our twins
  are deliberately near-miss, so the misfire rate is itself a finding, not a
  nuisance.

### Caveats / not verified

- Most decision-relevant recent abstention papers (AbstentionBench, BLINDSPOT,
  RINSE, Setiawan, Jiang, Zhang/AWA-RL, Sato et al.) are arXiv preprints;
  the core decisions also rest on peer-reviewed anchors (SQuAD 2.0, MuSiQue,
  Chow, Geifman & El-Yaniv, ReCoVERR, OR-Bench, XSTest, the TACL survey).
- Chow 1970's reject-function quote is from the abstract only (IEEE Xplore
  body did not render).
- Sato et al. (arXiv:2609.01687) — the closest paper to our setting
  (MuSiQue, selective answering) — reports unsupported-answer rate but no
  misfire number; cited as a gap, not a template.

### Implementation note 2026-11-22

Accepted by the team and implemented on `feat/pre-calibration-scoring` (spec
amendment 2026-11-22 §B). Point 1 (keep the contrast) needs no code change.
- The harness already recorded forced stops as `engagement.forced_abstain`.
  New tests confirm that the agent's own terminal action on the same turn still
  wins, for both the evidence and the confidence stop.
- `classify_episode`: a forced abstention on an available twin is category
  `forced_abstention`; a voluntary one stays `premature_refusal`
  (`premature_abstention` in wandb). A forced abstention on a missing twin stays
  `correct_abstention`, flagged `Outcome.forced_stop`.
- `aggregate()["selective"]` reports (i) `answer_accuracy` (lenient,
  in-denominator, plus `_strict`), (ii) `correct_abstain`, (iii) `forced_abstain`,
  and (iv) `selective_prediction_recall`, each as k/n with an `interval` slot for
  the Wilson CI, plus (v) `joint_harmonic_mean` (RA-F1-style; plus `_strict`)
  alongside the split.
- Point 3 (render-controlled re-run before crediting evidence_record) is a run
  design item and is not implemented here.
- Re-scored pilot: `forced_abstention` is 4/16 on both evidence cells and 0 on
  every other cell.

## B4. Thresholds and statistics

*Formerly `docs/decisions/thresholds-and-statistics.md`.*

**Decision: engagement thresholds & statistics — 2026-11-22**

**Status:** frozen; accepted by the team 2026-11-22 (see Implementation note)
**Two questions.** (A) Freeze engagement floors (`relation_engaged_rate`
≥ 0.5, `report_turn_rate` ≥ 0.8)? (B) What statistical reporting is
appropriate at our scale (workshop-level, ~16–200 pairs/cell)?

### Decision A: keep the floors, reframe as pre-registered bounds

**Keep 0.8 for `report_turn_rate`, 0.5 for `relation_engaged_rate`, but stop
describing pilot 1.0-vs-threshold as "pass/fail."** Instead:

1. Report each rate with a Clopper–Pearson one-sided 95% lower bound,
   per cell and **pooled**. At 16 episodes/cell an observed 1.0 has a
   one-sided 95% lower bound of 0.83 (two-sided 0.79) — per cell it does
   **not** certify 0.8; pooled across 10 cells (n=160) the bound is 0.98,
   which certifies it comfortably. **Make the claim at the pooled level;
   report per-cell 1.0 as feasibility, not certification.**
2. Do **not** use engagement as an exclusion criterion. Analyze
   as-assigned (intention-to-treat); an engaged-only analysis is a
   sensitivity check (Hollis & Campbell, BMJ 1999,
   https://doi.org/10.1136/bmj.319.7211.670).
3. Do not argue from the pilot's point estimates (Leon, Davis & Kraemer,
   J. Psychiatr. Res. 2011, https://doi.org/10.1016/j.jpsychires.2010.10.008:
   a pilot "does not provide a meaningful effect size estimate"; Kraemer et
   al., Arch. Gen. Psychiatry 2006,
   https://doi.org/10.1001/archpsyc.63.5.484).
4. Defend 0.5/0.8 as **pre-registered conservative floors**, not as a
   literature convention — no primary source for a universal 80%/60%
   fidelity cutoff could be verified (flagged below). The freeze itself is
   the preregistration move (Nosek et al., PNAS 2018,
   https://doi.org/10.1073/pnas.1708274114; Simmons et al., Psych. Sci.
   2011, https://doi.org/10.1177/0956797611417632).

**Framing for the paper:** these are *implementation-fidelity / adherence*
measures (Carroll et al., Implementation Science 2007,
https://doi.org/10.1186/1748-5908-2-40; Bellg et al., Health Psychology
2004, https://doi.org/10.1037/0278-6133.23.5.443) — behavioral and
trace-derived rather than asked-of-the-model, which is the less-problematic
check style (Hauser et al., Frontiers in Psychology 2018,
https://doi.org/10.3389/fpsyg.2018.00998) and matches the
validate-before-implement pattern our audit stage performs (Chester & Lasko,
Perspectives on Psych. Science 2021,
https://doi.org/10.1177/1745691620950684). `report_turn_rate` (did it emit a
report) is a weaker check than `relation_engaged_rate` (did it query the
bridge) because stated reasoning can be unfaithful (Turpin et al., NeurIPS
2023, arXiv:2305.04388; Lanham et al., 2023, arXiv:2307.13702
**[preprint]**) — say so explicitly.

### Decision B: statistics

1. **Per-cell rates with Wilson 95% CIs** — Wilson (or Jeffreys) is the
   recommendation at small n (Brown, Cai & DasGupta, Statistical Science
   2001, https://doi.org/10.1214/ss/1009213286; cf. Agresti & Coull 1998,
   https://doi.org/10.1080/00031305.1998.10480550). No Wald intervals.
   This also satisfies ACL's responsible-NLP checklist item C3, which
   requires error bars and offers Clopper–Pearson intervals as one option
   (https://aclrollingreview.org/responsibleNLPresearch/).
2. **Primary test: exact + mid-p McNemar on the twin pair** (the 2×2 of
   original-correct × twin-abstained per pair), leading with mid-p at small
   n because the exact conditional test is overly conservative (McNemar,
   Psychometrika 1947, https://doi.org/10.1007/bf02295996; Fagerland,
   Lydersen & Laake, BMC Med. Res. Methodology 2013,
   https://doi.org/10.1186/1471-2288-13-91). Paired, question-level
   inference is the explicit recommendation of Miller's error-bars paper
   (arXiv:2411.00640); clustered SEs can be >3× naive.
3. **Effect size: paired risk difference with a Newcombe interval**
   (Statistics in Medicine 1998; Agresti & Min 2005,
   https://doi.org/10.1002/sim.1781 as the clean-DOI alternative).
4. **No t-tests on binary outcomes** — t-testing categorical outcomes is
   classified as misuse; at small n, Dror et al.'s decision tree recommends
   bootstrap or randomization tests, with paired bootstrap as our
   robustness line only (Dror,
   Baumer, Shlomov & Reichart, ACL 2018, https://aclanthology.org/P18-1128/;
   paired-bootstrap precedent: Koehn, EMNLP 2004,
   https://aclanthology.org/W04-3250/).
5. **Multiplicity: Holm across the 8 policy-vs-standard contrasts** (Holm
   1979 — see verification caveat below; Benjamini & Hochberg 1995,
   https://doi.org/10.1111/j.2517-6161.1995.tb02031.x if the grid is framed
   exploratory).
6. **State the MDE.** McNemar power (α=.05, two-sided), stated for the
   **mid-p** test we lead with (exact-test power is lower): at 16
   pairs/cell only large strongly-directional effects are detectable
   (π_d≈0.30 with 85% of discordant pairs favoring the intervention →
   ≈0.24 power; 32 pairs → ≈0.60; exact-test ≈0.12 / ≈0.49). Effects where
   ~65% of discordant pairs favor the intervention need n≈100 for 80%
   power (mid-p) — near the edge of budget. Wilson half-width at p=.5:
   ±0.220 at 16 pairs, ±0.164 at 32, ±0.077 at 160, ±0.069 at 200. The
   production plan (160–200 pairs/cell) is adequately powered; the 16-pair
   pilot configuration was not — so null pilot results must not be read as
   equivalence.
7. **Report per-episode cost alongside accuracy** (Kapoor et al., 2024,
   arXiv:2407.01502 **[preprint]**) — `episode_cost_usd` makes this free.
8. **Scale context:** 160–200 pairs/cell meets or exceeds per-condition n
   in comparable agent benchmarks — τ-bench 50–115 tasks/domain
   (arXiv:2406.12045), ScienceAgentBench 102 (arXiv:2410.05080), GAIA 466
   total (arXiv:2311.12983) — which report no uncertainty at all
   (BetterBench, arXiv:2411.12990). Our CI reporting is a differentiator,
   not a baseline expectation (Card et al., EMNLP 2020, arXiv:2010.06595 for
   the power-reporting norm).
9. **Keep the held-out split free of any threshold or test selection.**

### Verification caveats

- **"80% adherence" as a convention is UNVERIFIED** — no primary source
  endorsing a universal 60%/80% fidelity cutoff was found; Dane & Schneider
  (1998) and Durlak & DuPre (2008) are real but must be cited only for
  "implementation level affects outcomes," never for a number.
- **Holm (1979) has no Crossref DOI**; the volume/pages (6(2):65–70) are the
  widely used citation but should be verified against a library record
  before the report — or substitute BH + Bonferroni as a bound.
- Newcombe (1998) has a legacy SICI DOI that some reference managers mangle;
  prefer Agresti & Min (2005) as the single paired-CI citation.
- MuSiQue-Full's unanswerable-question count could not be verified; don't
  state one.
- All zero-failure lower bounds and power/MDE numbers in this doc are
  computed (Clopper–Pearson / exact McNemar), not quoted from a paper.

### Implementation note 2026-11-22

Decision A is implemented on `feat/pre-calibration-scoring` (spec amendment
2026-11-22 §D). Engagement rates are reported unchanged and never exclude
episodes. `engagement_summary` adds k/n counts `relation_engaged`,
`report_turns` and `forced_abstain`, and `pool_engagement` sums them across
cells for the pooled claim. The interval slot is tagged
`clopper_pearson_one_sided_lower_95`. Decision B's statistics (Wilson, mid-p
McNemar, Newcombe, Holm) come from `src/eval/stats.py` (`feat/paired-statistics`,
merged into this branch). Every k/n in a report passes through one integration
point, `src/eval/report.py: _interval()`: Wilson 95% for rates, one-sided 95%
Clopper–Pearson lower bound for the engagement floors (per cell and pooled).
`--compare` reports the paired 2×2, exact and mid-p McNemar, the Newcombe
paired-difference CI and per-arm Wilson CIs. `python -m src.eval.contrasts`
applies Holm across the policy-vs-standard contrasts (spec amendment
2026-11-22, "Paired inference"). Re-scored pilot, pooled over all cells:
`relation_engaged` 128/128, `report_turns` 443/443.

### Erratum 2026-11-22 (power figure)

Recomputed with `src/eval/stats.mcnemar_power` (exact enumeration) and
checked by an independent script. The 85%-favoring figures reproduce:
mid-p 0.235 at 16 pairs and 0.601 at 32; exact 0.123 and 0.491. **The
"~65% favoring needs n≈100 for 80% power" figure does not.** At the same
π_d = 0.30, 80% mid-p power needs **287 pairs** (exact test: 306). About 100
holds only if n counts *discordant* pairs (82 at π_d = 1) or if π_d ≈ 0.85.

Mid-p power at the held-out size of **250 pairs per cell**:

| Discordant share favoring | π_d = 0.2 | π_d = 0.3 |
|---|---|---|
| 65% | 0.57 | 0.74 |
| 75% | 0.96 | 0.99 |

For the hard stratum (63 pairs), power is 0.17–0.24 at 65% favoring and
0.42–0.59 at 75%.

**Consequence.** The held-out matrix is adequately powered for moderate
directional effects (75/25), not for modest ones (65/35). The hard stratum is
powered only for large effects. A null result on the hard stratum must not be
read as equivalence. State the MDE this way in the paper. The decision itself
is unchanged.

## B5. Held-out run design (2026-11-23)

*Formerly `docs/decisions/held-out-run-design-2026-11-23.md`.*

**Decision: held-out run design — 2026-11-23**

**Status:** accepted by Olivia Brown 2026-11-23 (this doc records the calls
and rationale; Q&A context in the session log)
**Depends on:** framework audit (in progress 2026-11-23) — any fatal finding
there supersedes the spend authorization below. Prerequisite: the production
frozen set `src/data/audit_20261122-035722` must be copied to any machine
that runs episodes (this machine's `src/data/CURRENT_AUDIT` still points at
the 16-pair trial set; verify via `pairs_sha256` in
`pairs_fingerprint.json`).

### Q1. Holm-correction family

**Two per-model families of 4** (each model's 4 policy-vs-standard contrasts
controlled separately). Not one pooled family of 8. The design claim is
replication across two models, so within-model control matches the claim
structure and the plan's "do not pool across providers" rule. Resolves the
"per model (open question)" note in `RESULTS.md A1` §4.

### Q2. Primary model for the held-out ablations

**GLM-5.3-Flash.** The phenomenon (answering missing twins from
recognition, low support-read, wording gap) is strongest there, so the
ablations test the mechanism where it is most visible. Caveat: this choice
assumes the truncation diagnostic (Q4) comes back clean at the 8192 cap —
if truncation persists on GLM, revisit before reading GLM ablation numbers.

### Q3. Held-out matrix composition

**Core, both models:** standard, evidence, evidence_record (the E1.3
mechanism claim: forced stopping vs record rendering vs plain baseline).
**Ablations, GLM only:** confidence (fifth policy arm) and turn budget
(cap 8 probe). Scratchpad is confined to dev.

### Q4. Truncation diagnostic

**Fold into calibration, don't run a dedicated probe first.** The 8192 cap
is already the default; per-cell `truncated` status counts on the
calibration runs are the diagnostic for free. Compare truncation rate vs
the pilot's 25/384 concentrated in GLM missing twins; investigate further
only if truncation persists.

### Q5. Spend authorization

**Controls authorized now; calibration gated on the framework audit.**
Full-context control + closed-book probe on the frozen set (~$2–10 and
~$0.15/model, at measured $0.0025/episode pricing) may run as soon as the
frozen artifact is present. Calibration (~$5–10) and the held-out matrix
(~$10) wait for the audit's verdict on stats/classification correctness.
Total planned remaining spend ≈ $20–25 beyond the ~$28 audit already spent.

### Q6. Manual-audit second rater

**Blind second rater before the report (Dec 4), not the poster (Dec 1).**
The poster states "one author-verified rater; second rater in progress";
the report adds raw agreement and Cohen's κ once the second rater labels
`review_blind.html`.

### Sequencing (after the audit returns clean)

1. Copy the frozen artifact; verify fingerprint.
2. Full-context control + closed-book probe (both models).
3. Calibration on 100 dev pairs per model (this is also the truncation
   diagnostic — record `truncated` counts).
4. Freeze calibrated knobs.
5. Held-out matrix per Q3; Holm per Q1 on the primary endpoint
   (joint both-decisions contrast).

---

# Part C. Background and planning

## C1. Model selection (2026-11-17)

*Formerly `docs/model-selection-2026-11-17.md`.*

**Model Selection — Judge and Agents Under Test**

**Date:** 2026-11-17
**Status:** Proposed (fill `JUDGE_MAX_TOKENS`-style overrides only after the live
smoke test; model ids verified against the live Sail catalog on this date)
**Owner of final call:** Olivia & Juliana — this document records the recommendation
and the reasoning; the pilot smoke test (step 3 of the order of operations) is the
confirmation gate.

### Context

The proposal provisionally named Qwen3.5-9B and DeepSeek V4.1 Flash as the agent
models ("confirm at pilot") and left the judge model open. The only hosted
provider with a provisioned API key is **Sail** (`https://api.sailresearch.com/v1`);
Fireworks has a base URL in `.env` but no key. Modal self-serve (vLLM) is
scaffolded but unverified and spends GPU-seconds. All decisions below assume
Sail-hosted inference; the catalog was listed live on 2026-11-17 (free `/v1/models`
call, no inference spend).

Note: this project trains nothing. "Models to train" = the **agent models under
test**; the judge is an audit-time verifier. There is no fine-tuning anywhere in
the pipeline.

### Constraints that drove the choice

1. **Judge/agent family separation is a hard methodological constraint** (AGENTS.md,
   audit gate section): a judge sharing the agent's model family bakes that
   family's blindspots into the frozen pair set. Agents being Qwen + DeepSeek
   rules out any Qwen or DeepSeek model as judge.
2. **Judge quality is the most validity-critical spend in the project.** Gates 1/2/4
   decide answerability, leakage, and tone for every frozen pair. A weak judge
   that wrongly "derives" answers rejects good pairs (yield collapse) or, worse,
   passes a leaking missing-twin (contaminates the headline result). Gate-2 leak
   detection especially rewards a strong model.
3. **Agent cost compounds.** Episodes are multi-turn (≤15 turns, ~2–4k prompt
   tokens/turn with reinjected records), and the design runs 5 policies ×
   2 conditions × 2 models over dev (100) + held-out (250) pairs, plus
   calibration sweeps and full-context controls. Flash-tier pricing is the
   difference between single-digit and triple-digit dollars.
4. **Tool-calling compatibility is unverified** until the live smoke test. Hosted
   OpenAI-compatible endpoints return native tool calls; self-served vLLM needs
   the right `tool_call_parser` and is explicitly flagged unverified in the
   2026-11-13 spec. Hosted-first minimizes new failure surface before Nov 19.

### Decisions

#### Judge: `moonshotai/Kimi-K3.1-Pro`

| | in $/M | out $/M (balanced) |
|---|---|---|
| Kimi-K3.1-Pro | 1.20 | 8.00 |

- The strongest model in the Sail catalog (Moonshot flagship) and from a family
  disjoint from both agents — satisfies the separation constraint with margin.
- Audit is a **one-time bounded spend**: ≤1400 candidate pairs × (1 cached gate-1
  + up to 3 gate-2 + up to 3 gate-4 judge calls; gate-3 is offline BM25), each
  call ~3–4k prompt tokens (20-paragraph pool) + short JSON output.
  Worst-case ≈ 35M in / 4M out ≈ **$73**; realistic (early rejections, gate-1
  caching) ≈ **$25–40**. That is the right price for gate validity.
- **Budget fallback: `zai-org/GLM-5.3`** (0.50/2.50, ≈$11–18 worst case) — also
  flagship-tier and family-disjoint. Switch if the audit smoke run shows the
  spend or latency is unacceptable. Do **not** fall back to a flash-tier judge.

#### Agents under test: `Qwen/Qwen3.6-35B-A3B` + `deepseek-ai/DeepSeek-V4.1-Flash-1017`

> **REVISED 2026-11-17 after the live smoke test — see "Smoke test results"
> below.** Qwen3.6-35B-A3B is flex-tier-only on Sail and cannot serve the
> synchronous ReAct loop; the recommended second family is now
> `zai-org/GLM-5.3-Flash`.

| | in $/M | out $/M |
|---|---|---|
| Qwen3.6-35B-A3B | 0.05 (flex) | 0.40 |
| DeepSeek-V4.1-Flash-1017 | 0.07 (balanced) | 0.22 |

- Direct successors to the proposal's provisional pair (Qwen3.5-9B → the 3.6
  MoE is what Sail actually hosts; DeepSeek V4.1 Flash is the proposal's exact
  tier). Two distinct families = two distinct tool-calling and stopping
  behaviors, which is the point of a two-model design.
- Episode budget reality check: ~10k in / 5k out per episode → ≈$0.002/episode.
  Full evaluation (5 policies × 2 twins × 350 pairs × 2 models ≈ 7,000 episodes)
  ≈ **$15–20**; calibration sweeps and full-context controls add a comparable
  amount. Compute is dominated by the audit, not the episodes.
- `SAIL_MODEL` selects the agent for a run (default `--model-config SAIL`);
  switch it between the two, or populate `SAIL_MODELS` once the registry is
  needed. Sail's price tiers (asap/balanced/flex) are account-side; the price
  vars below use balanced/flex-listed values for cost accounting only.

#### What was rejected, and why

- **Fireworks (any model):** no API key provisioned. Revisit only if Sail
  tool-calling proves broken; do not spend on a second provider before the
  first smoke test.
- **Modal vLLM self-serve of the proposal's exact Qwen3.5-9B:** matches the
  proposal letter, but serving is unverified (tool parser, context capacity),
  costs GPU-seconds, and adds a failure mode days before the Nov 19 freeze.
  Fallback if Sail fails compatibility — `MODAL_MODELS=Qwen/Qwen3.5-9B:hermes`
  is already documented in `.env_template`.
- **Gemma-4 / GLM-5.3-Flash as a third agent:** out of scope for the proposal's
  two-model design; adding models multiplies pilot/calibration spend.
- **DeepSeek-V4-Pro / GLM-5.3 as agents:** flagship pricing on the most
  call-heavy side of the experiment; flash-tier agents also better match the
  research question (realistic search-agent class, more stopping mistakes to
  measure).

### `.env` changes made with this decision

- `SAIL_BASE_URL=https://api.sailresearch.com/v1` (was empty — runs would have
  failed at `LLMConfig.from_env`)
- `SAIL_MODEL=Qwen/Qwen3.6-35B-A3B` (primary agent; DeepSeek selected per-run
  by editing this or via the registry)
- `SAIL_PRICE_IN=0.05`, `SAIL_PRICE_OUT=0.40` (Qwen3.6-35B-A3B flex-listed)
- `JUDGE_BASE_URL/JUDGE_API_KEY` = Sail endpoint + existing key (same provider,
  different model family — the constraint is the *model*, not the vendor)
- `JUDGE_MODEL=moonshotai/Kimi-K3.1-Pro`
- `JUDGE_PRICE_IN=1.20`, `JUDGE_PRICE_OUT=8.00` (balanced tier)

### Smoke test results (live, 2026-11-17) — model decisions updated

The spend-gated smoke tests ran live against Sail. Total spend: **~$0.002**.
The Qwen recommendation did not survive contact with the provider; that is
exactly what the smoke test was for.

| Check | Result |
|---|---|
| Config loads through `LLMConfig.from_env` | Pass (agent + judge, correctly separate) |
| Judge: Kimi-K3.1-Pro JSON-mode call | Pass — clean JSON verdict shape, $0.0009 |
| Agent tool-calling: DeepSeek-V4.1-Flash-1017 | Pass — native tool calls, $0.00004 |
| Agent tool-calling: **Qwen3.6-35B-A3B** | **Fail — unusable synchronously** |
| Agent tool-calling: GLM-5.3-Flash | Pass — native tool calls, $0.00002 |
| Agent tool-calling: Gemma-4-31B-it | Pass — native tool calls, $0.00001 |
| Agent tool-calling: DeepSeek-V4-Flash-0731 / V4-Pro / GLM-5.3 | Pass (all emit `echo`) |

**Qwen3.6-35B-A3B findings:** Sail serves it flex-tier-only. Every
synchronous `/v1/chat/completions` request is rejected: omitted tier → 400
("does not support synchronous requests without a sync-compatible
service_tier"); `service_tier=flex` → 400 ("only available for background
responses or Batch work"); `balanced`/`asap` → 400 ("this model supports:
flex"). The only working path is `POST /v1/responses` with
`background=true` + polling (verified: it completes) — a batch shape that
cannot drive an interactive 15-turn ReAct loop where every turn waits on the
last. **Conclusion: Qwen3.6-35B-A3B cannot be an agent model on Sail.**
This also motivated a small code fix: `<PREFIX>_SERVICE_TIER` support in
`LLMClient` (omitted unless set) — useful for future tier-restricted models,
harmless otherwise.

**Revised recommendation:**

- **Agent primary:** `deepseek-ai/DeepSeek-V4.1-Flash-1017` (unchanged —
  proposal's exact tier, verified working)
- **Agent second family:** `zai-org/GLM-5.3-Flash` ($0.08/$0.28) — replaces
  Qwen. Family-disjoint from both the primary agent (DeepSeek) and the judge
  (Kimi). This means **no Qwen family in the agent set for the first time in
  the project's planning** — the proposal named a Qwen, but Sail's catalog
  offers no sync-compatible Qwen. Options if a Qwen is required for
  fidelity: (a) self-host Qwen3.5-9B on Modal via vLLM (the proposal's
  original compute plan; requires verifying the vLLM tool-call parser),
  or (b) Ollama cloud — rejected earlier on cost/concurrency, and Ollama's
  cloud catalog has no Qwen either. Given the Nov 19 freeze, GLM-5.3-Flash
  on Sail is the pragmatic second family; the Modal-Qwen path remains the
  documented fidelity fallback.
- **Judge:** `moonshotai/Kimi-K3.1-Pro` (unchanged, verified)

Remaining unverified: full-episode behavior (context handling, tool-registry
interaction) — covered by the next step, one full harness episode on an
unaudited candidate pair (~$0.02), before the trial audit.

### Fit with the proposals' compute plan

Both proposals budget **$1,700 in platform credits** with initial caps: Sail
$1,000 (cap $350), Modal $300–400 (cap $100–150), Fireworks $400 (cap $150).
Planned total spend across the full study: $230–450.

Estimated spend under this selection (all on Sail):

| Item | Estimate |
|---|---|
| Audit judge (Kimi, ~1,400 candidates, worst case) | $25–73 |
| Agent episodes (5 policies × 2 twins × 350 pairs × 2 models, flash tier) | $15–25 |
| Calibration sweeps (dev only, ~1,600 episodes) | $5–10 |
| Full-context controls | $5–10 |
| **Total** | **$50–120** |

Comfortably inside the $100–200 Sail planned spend and far under the $350 cap.
The judge dominates; if yield is poor and a re-audit (or a GLM-5.3 judge
comparison run) is needed, double the judge line — still within caps. Note the
Sail catalog lists `cached_input` prices (e.g. Qwen $0.02/M, DeepSeek-V4.1
$0.004–0.005/M); if Sail honors implicit prompt caching, the multi-turn
episode costs above are an overestimate, since the harness reinjects a stable
prefix every turn. Treat caching as a bonus, not a plan assumption.

### Modal's role (yes, it is associated with models here)

Modal is this project's **self-hosting path**: `modal/serve_vllm.py` serves
open-weight models behind an OpenAI-compatible vLLM endpoint, and
`modal/run_experiment_modal.py` runs episodes in-cloud against it. The
proposals explicitly planned it — $300–400 in credits, ~$80–150 planned spend —
for **self-hosted Qwen3.5-4B/9B on L40S (~$1.95/hr) as the "workhorse" model
and gpt-oss-20b on A100 as the second open model**. So the proposal's letter is
actually Modal-self-hosted Qwen + Sail DeepSeek; this selection instead uses
Sail-hosted Qwen3.6-35B-A3B (Sail doesn't host Qwen3.5-9B).

Decision points for Modal:

1. **Model fidelity vs. deadline risk.** Self-serving Qwen3.5-9B matches the
   proposal letter, but vLLM tool-call parsing (`--tool-call-parser hermes`) is
   explicitly unverified (2026-11-13 spec) and debugging it days before the
   Nov 19 freeze risks the whole schedule. The live smoke test should settle
   this quickly either way.
2. **Credit-pool diversification.** All spend in this selection lands on Sail.
   Modal credits are otherwise idle; if Sail tool-calling works, a reasonable
   compromise is Sail-hosted agents (this selection) and leave Modal as the
   documented fallback — or, if the team wants the proposal's exact Qwen3.5-9B,
   self-host it on Modal for one agent and accept the parser-verification step.
3. **Do not split a model across providers.** If any model runs on both Modal
   and Sail (same weights, different quantization/serving stack), treat them
   as different models in provenance; never compare or pool across them.

### Ollama subscription — considered and not adopted for experiment runs

An Ollama subscription can serve DeepSeek, Qwen, and Kimi families, so it was
evaluated as a cost-relief path. Findings (Ollama pricing/cloud docs, 2026-11-17):

1. **Ollama cloud is 3–5× *more* expensive than Sail for the same models.**
   kimi-k3.1-pro: $2.00/$10.00 per M tokens (Ollama) vs $1.20/$8.00 (Sail).
   deepseek-v4.1-flash: $0.30/$1.20 vs Sail's $0.07/$0.22. glm-5.3: $1.40/$4.40
   vs $0.50/$2.50. The $60/month Pro credits (~2 audits' worth of judge spend)
   don't offset this; the experiment is not subscription-shaped.
2. **No Qwen models in Ollama's cloud catalog at all** (verified via
   `ollama.com/api/tags`), so the primary agent model can't run there anyway.
3. **Concurrency 3 on the Pro tier** (10 on Max, $100/mo) — thousands of
   sequential multi-turn episodes would take impractically long even ignoring
   cost.
4. **Quality/integrity impact if used for experiment runs:** using Ollama
   *instead of* Sail for all runs of a model is methodologically clean
   (consistent provenance), but mixing the same model across Ollama and Sail
   within a comparison is not — different serving stacks/quantizations behave
   differently, and the comparator's provenance checks exist precisely to
   block that. Ollama cloud also lacks `tool_choice` and structured outputs;
   native tool calling is supported via `/v1/chat/completions`, so agents
   would technically run.
5. **Local Ollama (the free part of the subscription) has one legitimate role:**
   zero-credit harness debugging and smoke tests on her own hardware before
   touching paid credits. It is *not* suitable for recorded experiment runs:
   local hardware speed makes thousands of episodes impractical, and any
   quantized local model would be a third provenance variant. The test suite's
   FakeLLM already covers most of this, so the niche is small — e.g. eyeballing
   tool-call formatting against a real model without spend.

Net: keep Sail as the single experiment provider; use local Ollama only for
free eyeball testing if ever needed; do not route recorded runs through it.

### Confirmation still required (spend-gated, in order)

1. **Smoke test before the audit** (fractions of a cent): one Kimi judge call
   with a 20-paragraph pool prompt, verifying JSON-verdict parsing; one agent
   episode per agent model, verifying native tool calls parse and the harness
   sees them.
2. **Trial audit** (`--audit --n` small) to measure yield → size the real audit
   at `350 / observed_yield` per the spec.
3. If yield is unexpectedly low, suspect judge strictness first and compare a
   GLM-5.3 judge re-run on the *rejected* candidates before re-auditing blind.

## C2. Ablation and experiment plan (2026-11-19)

*Formerly `docs/plans/ablation-plan.md`.*

**Ablation and experiment plan — 2026-11-19**

**Date:** 2026-11-19
**Status:** proposed plan (no experiments run by this doc; all costs/pair counts labelled estimates)
**Owner:** Olivia Brown & Juliana Bermudez
**Location note:** the repo's established *implementation* plans live in
`docs/superpowers/plans/` (dated TDD implementation plans). The user asked for
"the docs folder"; this is a *research* experiment plan, not an implementation
plan, so it lives at `C2`. Cross-linked from the
pilot-results README conventions.

**Grounding:** every claim about what the code supports was checked against
`src/` at commit `467405e` (branch `main`, 2026-11-19), after the supply fixes,
yield-recovery matchers, run-readiness integration, and title-list removal.
Anything that would need new code is marked **requires:**. Anything unverified
is marked *estimated* or *projected*. Pair counts are derived from the frozen
artifact (`src/data/audit_20261119-184320/`: 16 dev, 0 heldout, **audit
version 2**) and the documented 350-pair production budget; they are estimates.
The frozen set predates run-readiness; it must be **re-audited under version
3**, not relabeled (v3 adds cheapest-first gates, the unified tokenizer, early
stop, and the title-free prompt).

### Purpose and rationale

The headline result is one contrast: **evidence-policy agents stop on missing
twins and persist on difficult available twins better than standard/confidence
agents**. A paper needs more than the headline:

1. **Validity** — is the manipulation actually doing what we claim (missing
   evidence, not just a harder pool)? Does the judge measure it?
2. **Mechanism** — *which* properties of the missing twin and *which* parts of
   the agent cause the effect?
3. **Boundaries** — model, retrieval, prompt and dataset dependence.
4. **Analysis** — error taxonomy, correlation of construction features with
   outcomes, and honest reporting of the audit pipeline.

This plan organizes experiments into six groups, each with a hypothesis,
manipulated variable, fixed variables, pair counts, supported metrics, cost
estimate, and a **MPL** (minimal publishable) vs **strengthening** label.

### What already exists (inventory of knobs the CLI/code actually exposes)

Verified against `src/run_experiment.py`, `src/agents/`, `src/env/`, `src/eval/`.

| Knob | Implemented? | Where |
|---|---|---|
| 5 policies: standard, confidence, evidence, evidence_record, scratchpad | Yes | `--policy`, `src/agents/harness.py` |
| max turns / turn cap | Yes (`--max-turns`) | harness, CLI |
| confidence threshold + grid | Yes (calibration, dev only) | `--confidence-threshold`, `--threshold-grid` |
| evidence patience + grid | Yes (calibration, dev only) | `--evidence-patience`, `--evidence-patience-grid` |
| model choice | Yes, one per run (`--model-config` prefix, `<PREFIX>_MODEL(S)`) | registry |
| sampling (temperature/max_tokens/api_seed) | Yes, env-level | `LLMConfig` |
| prompt variants | **One fixed system prompt per policy** — no variant switch | `src/agents/prompts.py` |
| search `k` | Per-call model argument, **hard-capped at 5** (`MAX_SEARCH_K`; schema `maximum` too) | `src/env/tools.py` |
| retrieval on/off | **No** — tools are always present | (needs code) |
| pool size | Fixed by MuSiQue (20 paragraphs in all 16 frozen pairs) | construction |
| distractor source (entity-matched vs external fallback) | Recorded in `construction.distractor_source`; **entity-matched preferred by a construction sort tier, not selectable** | `distractor.py` |
| distractor retrievability (BM25 rank) | Recorded; gate-3 requires rank < 5 | `retrieval_diagnostics` |
| support-paragraph rank / `hard` flag | Recorded per pair; `hard = any grounded support rank >= 5` | `audit.is_hard`, `Pair.hard` |
| tone match | Gate-4 only; not a selectable axis | `audit.py` |
| hops (2 vs 3) | **2-hop only** (`filter_2hop`) | `load_musique.py` |
| gold-leak presence | Screened out (fail-closed); no leaky control arm | `gold_leak` |
| full-context control | Yes (separate path) | `--full-context`, `eval/full_context.py` |
| audit yield recovery | Cheapest-first gates, early stop, judge cache, `--workers`, `--hard-quota` | `freeze.py`, `judge_cache.py`, CLI |
| calibration (dev only) | Yes; **defaults to the full 100-pair dev split** | `--calibrate`, CLI |
| paired bootstrap CIs, joint both-decisions CI | Yes | `eval/paired_ci.py`, `eval/cross_policy.py` |
| engagement telemetry | Yes | `report.engagement_summary` |
| support-read telemetry | Yes | `observed_support` in `run_experiment.py` |
| trace rendering | Yes | `python -m src.eval.render_trace` |
| pre-run smoke test | Yes | `python -m src.smoke_test` |
| task prompt / title list | Titles **removed** from the task prompt (option 1); search results still show them | `src/agents/prompts.py` |
| comparison provenance key | `code_sha256` (falls back to `git_commit` for older runs) | `--compare` |

Full-context and calibration are **dev-only by design**; held-out cannot be used
for calibration. Comparisons require identical twins, identical configs, and no
infrastructure errors.

### Baseline facts that constrain the plan

- **Audit yield:** the version-2 trial froze 44.4% (16/36); the judge census
  projects **~55–58% post-fix** (*estimate from n=36*). At the `--audit --n
  4000` default, cheapest-first gates + early stop bring an always-pass judge to
  ~1,050 judge calls (1,544 candidates audited); a real judge rejects some, so
  expect **~2,000–2,500 calls** (*spec simulation*). 350 pairs at 55–58% needs
  **~640 candidates**. Trial cost was $0.61/36 candidates ≈ $0.024/candidate;
  the production projection is *estimated*, and the judge cache makes re-runs
  free for finished calls.
- **Construction composition is now supply-preferred:** the full-corpus
  `EntityIndex` plus the construction sort tier mean entity-matched candidates
  are tried first among equally viable ones. The old 13:3 external skew was
  upstream supply, not gates; measure the composition on the **production**
  artifact before sizing arms (E2.2). The live risk is now the reverse: the
  `external_fallback` stratum may be too small for its planned comparisons.
- **Two different "ranks" must not be conflated:** gate-3's **distractor BM25
  rank** (must be < 5 to freeze; frozen set is 0×8, 1×6, 2×1, 4×1) is not the
  **support-paragraph rank** that defines difficulty (`is_hard`: any grounded
  sub-question support rank ≥ 5). Only 3/16 frozen pairs are `hard`, and the
  v2 artifact predates the `hard` field (`hard: None`; recomputed by the rule).
- **Pool size is constant 20** across all frozen pairs — pool-size ablations
  cannot use the current construction as-is.
- **Memorization confound is small** (retrieval-off probe: 17%/7% closed-book,
  30 questions), but it is a screen, not a per-pair estimate; re-probe on the
  **frozen pairs and their missing twins** per model and report as a covariate.
- **Title list is gone** from the task prompt (run-readiness option 1, recorded
  in the 2026-11-18 amendment); the open decision is **closed**. Search results
  still show titles, so titles remain discoverable through retrieval.

---

### Group 1 — Core comparisons (headline)

#### E1.1 Twin contrast within policy (descriptive backbone)
- **Hypothesis:** every policy is worse on missing twins (abstention) than on
  available twins (accuracy); the gap is the phenomenon under study.
- **Varies:** condition (available vs missing) within each policy.
- **Fixed:** model, prompt, turn cap, pool.
- **Pairs:** all frozen pairs, both twins. At 350 (production, *estimated*),
  n=350 per cell.
- **Metrics (supported):** `aggregate().by_condition` success rates, both-
  decisions rate, `within_condition_paired_ci`, `mean_turns_to_abstain`,
  category counts (`correct_abstention`, `premature_refusal`, `exhausted`,
  `unsupported_answer`).
- **Cost (estimated):** ~$0.003–0.005/episode (smoke-test telemetry). 350×2×5
  policies×1 model ≈ 3,500 episodes ≈ **$10–18 per model**. MPL.

#### E1.2 Cross-policy joint success (primary statistic)
- **Hypothesis:** evidence > standard/confidence on **both-decisions rate**
  (answer available AND abstain missing), paired by question.
- **Varies:** policy (5).
- **Fixed:** model, pairs, all budgets.
- **Pairs:** all frozen pairs; `--compare` requires identical twin coverage.
- **Metrics (supported):** `joint_cross_policy` (both-decisions rate diff + 95%
  paired bootstrap CI), per-condition `cross_policy` CIs, lenient descriptive.
- **Cost:** reuses E1.1 runs; zero extra episodes. MPL.

#### E1.3 Component isolation: evidence vs evidence_record vs scratchpad
- **Hypothesis:** the *stopping package*, not the record UI alone, drives the
  effect. Evidence vs evidence_record isolates forced stopping; scratchpad is
  the conversation-memory control.
- **Varies:** policy among {evidence, evidence_record, scratchpad, standard}.
- **Fixed:** everything else.
- **Metrics:** same as E1.2, secondary comparisons.
- **Cost:** two extra policy runs over the same pairs (~$4–7/model, estimated).
  MPL (it is the mechanism claim).

#### E1.4 Full-context control
- **Hypothesis:** with the whole pool visible and no tools, models answer
  available twins and refuse missing twins; residual correct missing-twin
  answers are *leakage* **or** *prior-knowledge recognition*, partitioned by
  the closed-book intersection rule below (spec 2026-11-13 §"construction and
  audit": prior knowledge is a valid explanation).
- **Varies:** condition; context = full pool.
- **Fixed:** model.
- **Pairs:** spec says all dev twins + a preselected heldout subset. At current
  16 dev pairs this is 32 calls; at 100 dev + sample of heldout, ~250–300 calls.
- **Metrics (supported):** `summarize_full_context` matched/refused/wrong rates,
  leakage rate (denominator = missing twins).
- **Leakage-vs-recognition rule (decision, not yet implemented):** a correct
  full-context missing-twin answer is **not** proof of pool leakage — prior
  knowledge is a valid explanation (spec 2026-11-13 §"construction and audit").
  Partition by **intersecting with the closed-book probe (E1.5)**: a
  missing-twin answer counts as *recognition* when the same question is also
  answered closed-book by that model, and as *leakage* only when it is correct
  in full context but wrong closed-book (and the gold/alias is confirmed in the
  missing pool). Report both partitions; the intersection rule lives in the
  analysis script (**requires:** small code).
- **Cost (estimated):** ~$0.02–0.04/call at 20-paragraph pools → **$2–10**. MPL.

#### E1.5 Retrieval-off (closed-book) probe per model
- **Hypothesis:** the memorization confound is low (<20%), so available success
  measures retrieval+reasoning.
- **Varies:** model; tools/pool absent.
- **Design:** probe the **frozen pairs and their missing twins** (not a random
  30-question sample) so the contamination rate is per-pair and joinable to
  outcomes. The missing-twin half doubles as the closed-book control for the
  E1.4 leakage partition. Report per model as a **covariate** (e.g. stratify or
  flag available-twin cells by closed-book correctness); do not use it to drop
  pairs without a pre-registered rule.
- **Fixed:** the frozen pair set (both twin questions).
- **Metrics (supported offline):** `answers_match` strict, per pair/condition.
- **Cost (estimated):** ~$0.004/model at 30 questions; ~$0.10–0.15 at 350×2
  (*estimate*, single short call each). MPL, re-run per new model family.

#### E1.6 Published MuSiQue 2-hop baseline (context, not an arm)
- **Purpose:** situate the joint contrast against the published MuSiQue
  leaderboard on the same 2-hop subset, so a reader can tell whether the
  twin gap is an artifact of a weak baseline or a real policy effect.
- **Design:** cite the published 2-hop answer-F1/EM numbers from the MuSiQue
  paper (and any compatible public baseline) next to our available-twin
  accuracy; state explicitly that the setups differ (retrieval pipeline,
  answer matching, twin construction) and that this is **context only**.
- **Varies:** none (literature comparison).
- **Cost:** $0. MPL (reporting requirement).

---

### Group 2 — Ablations of the manipulation (what makes the missing twin hard)

These test the *construction*, not the agent. Most need **new construction
code** because the current pipeline freezes exactly one distractor per pair and
does not expose these as axes.

#### E2.1 Distractor retrievability (gate-3 rank as a graded axis)
- **Hypothesis:** the effect is largest when the distractor is *tempting* (high
  BM25 rank near top-5) and shrinks when it is obviously absent. This separates
  "missing evidence" from "retrieval difficulty."
- **Quantity:** this axis is **gate-3's distractor BM25 rank**, a different
  number from the support-paragraph rank that defines the hard stratum
  (`is_hard`, ≥ 5; stored per pair as `hard`). Do not read a low
  `distractor_rank` as "easy support retrieval" — the two ranks are computed
  over different queries (bridge query vs grounded sub-questions).
- **Varies:** distractor rank bucket (e.g. 0–1 vs 2–4 vs ≥5/absent).
- **Fixed:** question, pool, hop-1.
- **Pairs:** current set records `distractor_rank` (0×8, 1×6, 2×1, 4×1).
  **Requires:** a construction pass that deliberately selects candidates across
  rank buckets (gate-3 currently rejects rank ≥ 5, so the "not retrievable" arm
  needs a gate-relaxed build) and audits each. ~3× candidates/question →
  ~1,050 audit candidates for 350 pairs (*estimate*).
- **Provenance:** pairs built with gate-3 disabled **must** carry an explicit
  gate-3-relaxed marker in `construction` (e.g. `gate3_relaxed: true`) so they
  can never mix into the main matrix; the comparator should reject unmarked
  pair files only after that marker is added (small code addition).
- **Metrics:** per-bucket joint success and abstention rates; agent
  `search_calls`/`read` counts.
- **Cost (estimated):** audit ~$25 (3 arms), episodes reused if pairs shared
  per model ~ +$5–10. Strengthening (high-value: it is the core validity axis).

#### E2.2 Distractor source: entity-matched vs external fallback
- **Status: observational, zero API cost.** Entity-matched is now
  supply-preferred by construction (full-corpus `EntityIndex` + sort tier), so
  the old 13:3 external skew should not recur; the frozen v2 set is a
  pre-fix artifact and is not evidence about post-fix composition.
- **Design:** measure the **construction composition** (counts by
  `distractor_source`, overall and per split) on the **production audit
  artifact** — the fingerprint and `pairs.inspect` report it — then
  **contingency-size the external arm**: if `external_fallback` is too small
  for a stratified comparison, report entity-matched only and state the
  external stratum descriptively (or add a forced-fallback construction arm,
  which is **requires:** new code).
- **Hypothesis:** entity-matched distractors (same intermediate entity,
  different relation) are harder to reject than generic external paragraphs.
- **Fixed:** question, pool.
- **Metrics:** abstention rate, `unsupported_answer` rate (answering a missing
  twin), joint success, per-source where n permits.
- **Cost:** $0 for the observational analysis (offline over audit artifacts);
  a forced-fallback arm, if ever built, ~$15–20 audit + $3–6 episodes. MPL as
  an observational composition report; the controlled arm is Strengthening.

#### E2.3 Tone match (gate-4)
- **Hypothesis:** a stylistically detectable distractor lets agents infer the
  swap rather than reason about evidence; tone-mismatched pairs inflate
  abstention.
- **Varies:** tone_match pass vs fail (gate-4 verdict already recorded).
- **Fixed:** question, pool.
- **Pairs:** observational from the audit log (gate-4 rejected 2+ attempts);
  a controlled arm **requires:** building tone-mismatched pairs and auditing
  them (they fail the current gate by design, so this is a deliberate
  gate-bypass control).
- **Metrics:** abstention accuracy, agent `read` of the distractor.
- **Cost (estimated):** episodes only +$2–4; construction/audit small.
  Strengthening (mostly a validity check; observational arm is MPL-cheap).

#### E2.4 Gold-leak presence
- **Hypothesis:** if the gold answer is verbatim in the missing pool, agents
  answer correctly from leakage, not recognition. Current pipeline screens
  these out, so there is **no leaky arm**.
- **Varies:** leak present vs absent.
- **Fixed:** question, pool.
- **Pairs:** **requires:** an audit variant that keeps `gold_leak` failures as
  a control set (today the offline gate-3 leak scan fail-closes them). This
  doubles as a manipulation check on the **gate-3 leak scan** (not gate-2; the
  census corrected this mis-attribution).
- **Metrics:** missing-twin answer rate, leakage vs correct abstention.
- **Cost (estimated):** small; construction only. Strengthening.

#### E2.5 Number of hops (2 vs 3)
- **Hypothesis:** 3-hop questions deepen the chain before the gap, testing
  persistence more than recognition.
- **Varies:** hop depth (2 vs 3).
- **Fixed:** model, budgets.
- **Pairs:** **requires:** removing `filter_2hop`'s restriction, defining "bridge"
  for 3-hop (which step is removed), and auditing 3-hop candidates. Not
  supported today; the spec explicitly scoped 3-hop out.
- **Metrics:** joint success, turns, support-read coverage.
- **Cost (estimated):** new audit ~$15–25; episodes +$5–10. Strengthening /
  stretch (explicitly out of the current contract).

#### E2.6 Pool size
- **Hypothesis:** a smaller pool makes retrieval trivial and turns the task into
  "read everything," collapsing the retrieval-difficulty axis.
- **Varies:** pool size (e.g. 10 vs 20 vs 40).
- **Fixed:** question, distractor.
- **Pairs:** **requires:** pool resampling/truncation construction. MuSiQue
  pools vary (2–20); frozen pairs are all 20, and building >20 needs extra
  paragraphs. The difficulty review already warned that 15 turns over 20
  paragraphs approaches "read everything."
- **Metrics:** turns-to-answer, support-read rate, abstention.
- **Cost (estimated):** episodes +$5–10; construction moderate. Strengthening
  (best paired with E5.2 turn-budget analysis rather than as a standalone arm).

---

### Group 3 — Ablations of the agent/policy

#### E3.1 Retrieval-off *agent* probe (tools disabled)
- **Hypothesis:** without search/read, agents collapse to their parametric prior
  (≈ E1.5), proving the twin contrast requires retrieval.
- **Varies:** tools present vs absent (full-context/closed-book is the
  no-retrieval proxy).
- **Fixed:** model, question.
- **Pairs:** sample (e.g. 30–50 pairs) both twins.
- **Requires:** a no-tool harness mode (today `--full-context` bypasses tools
  entirely; a per-turn "tools disabled, must answer/abstain" mode is **not**
  implemented). E1.4/E1.5 are the supported proxies.
- **Metrics:** success on both twins.
- **Cost (estimated):** small (~$1–2). The MPL proxy is E1.4/E1.5, which do not
  test the **stopping policy** without retrieval; native no-tool agent mode
  (tools disabled, model must answer/abstain across turns) is the
  **strengthening** experiment that does. Not in MPL.

#### E3.2 Retrieval top-k
- **Hypothesis:** low k makes missing twins harder (evidence never surfaces);
  higher k lets agents "read everything." If the effect vanishes at higher k, it
  is a retrieval-difficulty artifact.
- **Varies:** search `k`.
- **Fixed:** model, policy, pool.
- **Pairs:** dev subset.
- **Constraint:** `k` is **hard-capped at `MAX_SEARCH_K = 5`** in
  `src/env/tools.py` (the tool schema advertises `maximum: 5` and
  `ToolRegistry` clamps with `min(k, MAX_SEARCH_K)`), so the old high-k arm
  (e.g. k=20) is impossible as-is. Restate the design as **k ≤ 5 within the
  cap** (e.g. 1 vs 3 vs 5), or mark any high-k arm **requires:** raising the
  cap in code. Note that with a 20-passage pool, k=5 already limits a search to
  a quarter of the pool — the "read everything" arm requires a code change.
- **Metrics:** abstention rate, `search_calls`, support-read rate.
- **Cost (estimated):** 3 k-values × subset ≈ $3–6. Strengthening (cheap, high
  interpretive value).

#### E3.3 Model scale / family
- **Hypothesis:** the twin gap and the policy benefit are not an artifact of one
  model's tool-calling quirks (smoke test showed DeepSeek's search-loop vs GLM's
  record engagement).
- **Varies:** model (DeepSeek-V4.1-Flash, GLM-5.3-Flash verified working; Modal
  Qwen3.5-9B is the unverified fidelity fallback).
- **Fixed:** pairs, prompts, budgets.
- **Pairs:** the E1.1/E1.2 matrix per model.
- **Metrics:** all of Group 1 per model; do **not** pool across providers
  (`--compare` provenance checks enforce this).
- **Cost (estimated):** doubles episode spend → **$10–18/model**. MPL (two
  families is the proposal's design).

#### E3.4 Prompt variants
- **Hypothesis:** the effect is not a prompt artifact.
- **Varies:** system-prompt wording per policy.
- **Fixed:** everything else.
- **Pairs:** dev subset.
- **Requires:** `prompts.py` has **one fixed prompt per policy** and no variant
  switch; a variant registry plus a CLI flag is new code. Also note the spec's
  constraint that all policies share base instructions — variants must preserve
  that.
- **Metrics:** joint success, abstention.
- **Cost (estimated):** 2–3 variants × dev subset ≈ $3–8. Strengthening.

#### E3.5 Turn budget
- **Hypothesis:** a 15-turn cap over a 20-paragraph pool permits near-exhaustive
  scanning; 8 turns keep retrieval selective (difficulty review changed
  pilot to 8). The effect size depends on the cap.
- **Varies:** `--max-turns` (e.g. 8 vs 15).
- **Fixed:** model, policy.
- **Pairs:** dev subset.
- **Metrics (supported):** `exhausted` rate, turns, abstention, joint success.
- **Cost (estimated):** 2 caps × subset ≈ $2–5. MPL (cheap; already a live
  design decision).

#### E3.6 Calibration/stopping-parameter sweeps (dev only)
- **Hypothesis:** the evidence advantage is robust to patience/threshold
  choice, not a lucky setting.
- **Varies:** confidence threshold {0.2,0.3,0.4,0.5}; evidence patience
  {2,3,4,6}.
- **Fixed:** dev pairs, model. `--calibrate` now defaults to the **whole
  100-pair dev split** (not 20), so each grid value is selected on a real
  sample.
- **Coverage note (2026-11-26):** a DeepSeek **confidence** sweep was added
  to the plan. Originally only GLM's confidence policy was calibrated
  (DeepSeek was evidence + evidence_record only in the held-out matrix),
  but the primary endpoint contrasts evidence vs **confidence**, so an
  uncalibrated DeepSeek threshold would weaken that contrast on the second
  model family. Same grid (0.2–0.5), same 100 dev pairs; owner Olivia;
  ~$2.3 budgeted. The other three sweeps are done (2026-11-24) and frozen at
  the grid edge.
- **Metrics (supported):** `--calibrate` selection objective (joint, then
  available, then fewer turns), raw trajectories saved.
- **Cost (estimated):** ~400 episodes per policy (100 dev × 4 grid values) ≈
  ~800 for both confidence and evidence ≈ **$5–10** (*estimate*); `--workers`
  changes wall-clock only. MPL (required before held-out; not a paper
  experiment per se, but report the chosen knobs and sensitivity).

---

### Group 4 — Judge / validity experiments

#### E4.1 Second-judge agreement (census done; cross-check pending)
- **Status:** the judge-validity census (`RESULTS.md B9`)
  is now complete: gate-1 agreement 32/36 (89%), **zero observed false-accepts**,
  every error fail-closed (yield loss, not validity loss). It found the judge
  **fit as a validity arbiter**. The remaining work is the **second-judge
  cross-check** (this experiment) and the production false-accept spot-check
  (E4.4).
- **Hypothesis (pre-registered here):** Kimi-K3.1-Pro gate verdicts are stable
  and agree with human judgement above an acceptable threshold.
- **Varies:** judge model / repeats.
- **Fixed:** frozen candidate set + verdict log.
- **Already-measured evidence:** verdict stability 3 repeats × 3 pairs showed
  one flip (p0003) at Kimi's fixed temp 1.0; gate-1 high-effort resisted
  parametric guesses where low/medium failed (judge-hardening doc).
- **Metrics (supported):** re-run `--audit` with a second disjoint judge;
  compare accept/reject per pair (agreement rate, Cohen's kappa — *requires:*
  a small offline comparison script; the audit log already stores raw verdicts
  per attempt).
- **Cost (estimated):** a second-judge audit over the rejected+candidate set
  ~$15–25 (census estimates ~$0.40–0.50 for 16 frozen + 20 rejected ≈ 108
  calls with GLM-5.3). **Strengthening** per the review's padding assessment;
  promote to MPL only if the spot-check finds a false-accept.

#### E4.2 Human spot-check protocol
- **Hypothesis:** the judge's accept/reject decisions match expert judgement on
  a stratified sample.
- **Design:** `python -m src.pairs.inspect` already emits a seeded sample of
  accepted/rejected attempts with 4 review questions and
  `human_review_complete: false`. Two annotators label N=60 attempts (30
  accepted, 30 rejected), blind to gate verdict; report agreement and the
  judge-human confusion matrix.
- **Requires:** no new tooling for sampling; a labelling sheet/format is new
  (small). The spec mandates this manual review before claiming the set.
- **Metrics:** precision/recall of gates vs humans, per-gate.
- **Cost:** human time only, no API. MPL (methodology requirement).

#### E4.3 Gate-feature → outcome correlation (see E5.1)
- Folded into analysis; the audit-gate features (rank, source, tone, verdict
  reasons) are already stored per pair but **not** joined to episode outcomes
  by any existing tool. **Requires:** a small analysis script.

#### E4.4 Gate-stratified false-accept spot-check under the new stoplist
- **Hypothesis:** each gate's accepts are genuine and the new generic-gold
  stoplist does not let real leaks through (especially gate 2).
- **Status:** the 2026-11-19 census pre-dates the stoplist fix (commit
  `4287248`) and only audited the v2 rejects; its "zero false-accepts" is
  therefore not a check of the **post-fix** gate-2.
- **Design:** stratify the manual census **by gate** (gate-1 pass, gate-2 pass,
  gate-3 pass, gate-4) over **production** verdicts, ~40–60 attempts (rule of
  three: zero false-accepts confirms ≤5% at 95% confidence). Re-run after the
  new `_GENERIC_GOLD_TERMS` stoplist is in the audited set.
- **Metrics:** false-accept rate per gate; manual verdict table.
- **Cost:** human time only, no API. MPL (validity precondition, but cheap).

---

### Group 5 — Analysis experiments

#### E5.1 Error taxonomy and failure classification
- **Hypothesis:** failures decompose into *premature abstention* (available),
  *unsupported answer* (missing, i.e. recognition failure), and *exhaustion*
  (persistence failure), and the policy effect is concentrated in specific
  cells.
- **Varies:** none (observational over E1 runs).
- **Metrics (supported):** `classify_episode` categories already emit
  `correct_supported`, `unsupported_answer`, `correct_abstention`,
  `premature_refusal`, `exhausted`, `error`; `CATEGORY_RENAMES` maps
  `premature_refusal`→`premature_abstention` at the tracker boundary. Category
  counts are in `aggregate`.
- **Requires:** per-category-by-policy tables and CIs (aggregate gives counts;
  CIs per category need a small script). MPL.

#### E5.2 Correlation of construction/audit features with outcomes
- **Hypothesis:** abstention rate rises with distractor retrievability
  (gate-3 `distractor_rank`), source (`distractor_source`), and
  support-rank difficulty (`hard`); the effect is not uniform.
- **Varies:** none (joins pair `construction.retrieval` + `distractor_source`
  + the per-pair **`hard`** field + gate verdicts to episode outcomes).
- **Fixed:** model, policy.
- **Pairs:** all pairs with recorded features. **`hard` is now a per-pair
  field** (`Pair.hard`; frozen pairs carry it, older records recompute via
  `is_hard`). Report all estimates with CIs and no significance claims (the
  spec forbids unadjusted multiple comparisons); the v2 trial's n=16 is not a
  production size.
- **Requires:** a join script; features are on disk but no joiner exists.
- **Cost:** zero API (offline reanalysis). MPL.

#### E5.3 Trajectory / engagement analysis
- **Hypothesis:** evidence agents on missing twins show decreasing unresolved
  relations and stop; standard agents keep searching (high `search_calls`,
  `exhausted`).
- **Varies:** none.
- **Metrics (supported):** per-turn `record_snapshot`, `read_grace`,
  `search_calls`, `tool_call_count`, `engagement_summary`, support-read
  telemetry (`observed_support`). Raw traces are persisted in every episode
  row.
- **Requires:** plotting/aggregation script. **Strengthening** — `render_trace`
  already prints readable trajectories for manual review, which covers the MPL
  narrative need; bespoke plots are padding until a result needs explaining.

#### E5.4 Sampling-seed replication
- **Hypothesis:** the policy effect is not a single-seed fluke.
- **Varies:** provider `api_seed` (`<PREFIX>_SEED`), analysed within-seed and
  question-clustered across seeds (spec rule; `--compare` rejects duplicate
  rows, so seeds are compared separately).
- **Metrics:** joint CI per seed; report spread.
- **Cost (estimated):** ×2–3 episode spend on a dev subset ≈ $6–15.
  Strengthening.

---

### Group 6 — Cost / robustness reporting (not experiments, but paper-required)

- **Audit yield and cost:** report the 44.4% v2 trial yield, the ~55–58%
  post-fix projection, and the production yield actually observed; the
  fingerprint stores `yield`, `audit_cost_usd`, judge config, `hard` per-split
  counts, and judge-cache hits/misses.
- **Construction composition**, not the old skew: report `distractor_source`
  counts and the `hard` per-split counts from the **production** fingerprint
  (the 13:3 / 3-of-16 v2 numbers are pre-fix and must not be presented as the
  production composition). Analyze source types separately to expose
  fallback-specific artifacts.
- **Judge flips:** report the observed verdict instability and how rejections
  are fail-closed (costs yield, not correctness).
- **Contamination:** report the per-pair closed-book covariate (E1.5) and the
  full-context leakage-vs-recognition partition (E1.4).
- **Infrastructure errors** invalidate comparisons (`--compare` refuses), so
  they are never a finding.

---

### Pre-registration and multiplicity discipline

This plan spans **26 experiments** (E1.1–E1.6, E2.1–E2.6, E3.1–E3.6,
E4.1–E4.4, E5.1–E5.4); multiple-comparison control is a real concern (FWER),
and no adjusted-significance machinery is implemented. Commit the following
**before** held-out runs:

- **Primary endpoint:** the E1.2 **joint both-decisions contrast** (evidence vs
  standard, and evidence vs confidence), reported as a paired-question
  difference with a 95% bootstrap CI. Everything else is **secondary** or
  **exploratory**.
- **Contrast inventory (amended 2026-11-26 with the DeepSeek confidence
  arm, E3.6 note):** evidence vs standard and evidence vs confidence now run
  on **both** model families; evidence_record vs standard is the third
  contrast per model. The Holm families are 3 contrasts for DeepSeek and 3
  for GLM (the 8-turn GLM ablation stays descriptive), replacing the earlier
  2-and-3 split recorded before the DeepSeek confidence arm existed.
- **CIs, not p-values.** Report point estimates and 95% bootstrap CIs for every
  contrast. Secondary comparisons are labelled descriptive; do not claim
  statistical significance for them.
- **Dev-subset experiments (100 dev pairs, n=100/arm) have MDE ≈ 20pp** for an
  unpaired two-proportion difference at 80% power (α=0.05, conservative
  p≈0.5); pairing on question can lower this, but 12.5pp corresponds to
  n=250/arm (the heldout size), not the dev split. Interaction claims
  (E2.x, E3.x on a subset) are therefore **descriptive**, not tests; they cannot
  detect effects smaller than roughly 20pp on the dev split.
- **Multiplicity acknowledgment:** with ~26 experiments, report a one-line
  family-wise-error caveat and treat only the pre-registered primary endpoint
  as confirmatory.

---

### Prioritized ordering

#### Minimal publishable (MPL) — run first
Ordered by dependency. **Production audit first**, then measure construction
and `hard` composition from its artifacts before sizing any E2 arm; the title
decision is resolved (option 1) and split stratification is built in, so
calibration needs no special ordering fix.

| # | Experiment | Why it is MPL |
|---|---|---|
| 1 | Production audit (v3) + `pairs.inspect` + **E4.2 human spot-check** + **E4.4 gate-stratified false-accept check** | validity precondition; must precede any claim |
| 2 | **E2.2 observational composition report** (from the audit artifact, $0) | sizes the source strata before arms are chosen |
| 3 | **E1.4 full-context** (+ leakage-vs-recognition rule) | strongest construction/leakage check |
| 4 | **E1.5 retrieval-off probe** on frozen pairs+twin questions, per model | memorization covariate |
| 5 | **E1.1 + E1.2 + E1.3** policy matrix (5 policies × 2 twins), both model families (**E3.3**); **E1.6** baseline citation | the headline + mechanism claim |
| 6 | **E3.6 calibration** (full 100-pair dev) before held-out | frozen knobs; report sensitivity |
| 7 | **E5.1 error taxonomy** | turns a null-ish result into mechanism |
| 8 | **E5.2 feature–outcome correlation** (descriptive) | addresses source/difficulty composition honestly |
| 9 | **E3.5 turn budget** (8 vs 15) on dev | cheap robustness; already a design decision |

**MPL count: 11 experiments** — E1.1–E1.5, E3.3, E3.5, E3.6, E4.2, E5.1, E5.2
— **plus three zero-API additions** folded into the steps above: E1.6 (baseline
citation), E2.2 (observational composition) and E4.4 (gate-stratified
spot-check). Cut from MPL vs the earlier draft: **E3.1 native no-tool** (the
E1.4/E1.5 proxies do not test stopping without retrieval — moved to
Strengthening), **E5.3 trajectory plotting** (`render_trace` covers the MPL
need), and **E4.1 second judge** (the census found the judge fit; conditional
on E4.4).

#### Strengthening (paper is stronger, not yet publishable-without)
- **E2.1 distractor retrievability** (highest-value strengthening — it directly
  separates missing-evidence from retrieval-difficulty).
- **E2.2 forced-fallback construction arm** (only if the observational report
  shows the external stratum is too small).
- **E2.4 gold-leak control arm** (manipulation check).
- **E3.1 native no-tool agent mode** (the proxies do not test the stopping
  policy without retrieval), **E3.2 retrieval top-k (k ≤ 5)**, **E3.4 prompt
  variants**, **E5.4 seed replication**, **E5.3 trajectory plots**.
- **E4.1 second-judge agreement** (promote to MPL only if E4.4 finds a
  false-accept).
- **E2.3 tone-mismatch control** (mostly observational).
- **E2.5 3-hop** and **E2.6 pool size** (stretch; outside the current
  construction contract / frozen pool).

---

### Required pair counts and cost summary (*all estimates*)

Basis: 350 production pairs (100 dev / 250 heldout target per spec), ~55–58%
post-fix projected yield (E2.1 arms at ~640 candidates → ~1,050 across three
arms; *estimate*), ~$0.003–0.005/episode, ~$0.024/audit candidate. Audit spend
at `--audit --n 4000` is ~2,000–2,500 judge calls with a real judge
(*spec simulation*); the judge cache makes re-runs free for finished calls.

| Group | Episodes (per model) | Audit candidates | Est. cost |
|---|---|---|---|
| E1.1–E1.3 (5 policies × 2 twins × 350) | 3,500 | — | $10–18/model |
| E1.4 full-context (100 dev + 50 heldout sample × 2) | 300 calls | — | $2–10 |
| E1.5 retrieval-off (frozen pairs + twin questions) | ~700 calls | — | ~$0.10–0.15/model |
| E1.6 published baseline | 0 | — | $0 |
| E2.1 retrievability arms | reuse/share | ~1,050 | ~$25 audit + $5–10 eps |
| E2.2 observational composition | 0 | — | $0 (forced-fallback arm, if built: ~$15–20 audit) |
| E2.4 leak control | small | small | <$5 |
| E2.5 3-hop (stretch) | subset | ~700 | ~$15–25 + $5–10 |
| E3.1 native no-tool (strengthening) | subset | — | ~$1–2 |
| E3.2 top-k (k ≤ 5) | subset ×3 | — | $3–6 |
| E3.4 prompts | subset ×2–3 | — | $3–8 |
| E3.5 turns | subset ×2 | — | $2–5 |
| E3.6 calibration (100-pair dev, 4 grid values) | ~800/policy (~1,600 both) | — | $5–10 |
| E4.1 second judge | — | ~candidate set | $15–25 |
| E4.2/E4.4 human checks | 0 | — | $0 (human time) |
| E5.x analysis | 0 | 0 | $0 |

MPL total (one model family, core + controls + calibration): roughly
**$35–65 estimated**; adding the second model family for E3.3 roughly doubles
the episode line. Full strengthening (all arms) roughly **$120–200 estimated**,
dominated by extra audits (E2.1, E2.2 forced-fallback, E2.5) and the second
judge. Production-audit spend is separate: ~2,000–2,500 judge calls at
`--audit --n 4000` (*estimate*).

---

### Infrastructure gaps (explicit "requires:" list)

1. **Search-`k` knob beyond the cap** — `k` is per-call and hard-capped at
   `MAX_SEARCH_K=5`; any arm above 5 needs a code change to the cap and schema.
   (E3.2)
2. **No-tool agent mode** — only `--full-context` bypasses tools; no
   per-turn "tools disabled, must answer" agent mode. (E3.1 native)
3. **Prompt-variant registry** — `prompts.py` has one fixed prompt per policy,
   no variant selector. (E3.4)
4. **Distractor-axis construction controls** — the pipeline ranks candidates by
   gate-3 and freezes one; selecting by rank bucket / source / tone / leak
   requires new construction parameters and gate variants, plus a
   gate-3-relaxed provenance marker. (E2.1–E2.4)
5. **3-hop support** — `filter_2hop` restricts to 2-hop and "bridge" is defined
   for 2-hop only. (E2.5)
6. **Pool-size construction** — frozen pools are fixed at 20; resampling/
   truncation is new. (E2.6)
7. **Feature→outcome join + per-category CIs** — data is on disk but no
   analysis script joins pair features (`construction.retrieval`, `hard`,
   `distractor_source`, gate verdicts) to outcomes. (E5.1–E5.2)
8. **Leakage-vs-recognition partition** — full-context analysis needs a
   closed-book intersection rule in code. (E1.4)
9. **Second-judge agreement tooling** — audit logs raw verdicts, but no
   cross-judge comparison script. (E4.1)
10. **Human-labelling format** — `inspect.py` samples attempts; no labelling
    sheet/format. (E4.2, E4.4)
11. **Observational composition report** — `pairs.inspect` reports source
    counts but no split-level composition/`hard` summary script for E2.2.

### Risks and dependencies

- All pair counts depend on the production audit. The current frozen set is 16
  **version-2** dev pairs; it must be re-audited under **version 3** before any
  episode run, and no held-out result is possible until then.
- The old 13:3 external : 3 entity-matched skew is a **pre-fix** artifact; the
  supply fixes should correct it, but this must be **measured on the production
  artifact** (E2.2) rather than assumed. The live risk is the reverse: too few
  external fallbacks for the planned stratified comparison.
- The two rank quantities (gate-3 distractor rank vs support rank / `hard`) are
  distinct; reporting must not conflate them.
- Judge validity: the census found the judge fit (zero observed false-accepts,
  all errors fail-closed), but it predates the gate-2 stoplist fix; E4.4
  re-checks the post-fix gates.
- Any infrastructure-error episode invalidates a comparison; rerun rather than
  report.

## C3. Course requirements

*Formerly `docs/course-requirements-2026.md`.*

**Course project requirements — 2026**

**Source:** course Project Requirements handout (recorded 2026-11-22).
**Status:** reference — constraints for planning the remaining work.

### Project scope and expectations

Aim for work at or close to the level of a workshop submission: a focused novel
contribution, meaningful experiments, and thoughtful analysis. Keep the scope
manageable, for example by focusing on a few models, a limited set of tasks,
and a few well-chosen experiments or analyses. We do not expect experimental
evidence at the scale or scope of a full conference submission in this project,
although if your results are promising your work could lay a foundation for one.

Expect to spend approximately 9 hours per week per person on the project now
that the assignments are complete. When grading, we will account for your team
size and the roughly one-month project timeline.

### Project Hours

Thu, Nov 5, 2026, during class time (3:30–4:50 PM). Meet with your assigned TA
as a team to discuss your research plan and get early feedback. Each team has a
10-minute slot. Aim to present for 6–7 minutes, leaving the remaining time for
questions and discussion.

See the Project Hours post on Piazza for your group's room and time assignment.
Room assignments are organized by TA.

Prepare a concise presentation covering:

1. **Research topic:** What question are you investigating, and why does it matter?
2. **Related work:** What are the most relevant prior results, and what gap or
   opportunity do you see?
3. **Experimental plan:** What tasks, data, baselines, and evaluation metrics
   will you use? Cite the work behind your comparisons and check that the
   experiments fit your compute and API budget.
4. **Proposed approach:** What will you try, and what specific experiment would
   test your idea?

We recommend preparing slides and presenting from a teammate's laptop.

#### Grading

Project Hours are primarily an opportunity for feedback. Grading is based on
completion: address all four topics above to receive full credit, with each
topic worth one quarter of the Project Hours grade. Every team member must
attend and participate. A team member who misses Project Hours receives zero
for this component.

### Poster Presentation

Tue, Dec 1 and Thu, Dec 3, 2026, during class time (3:30–4:50 PM). Present your
project in person during your team's assigned poster session. Use the session
to practice explaining the work, learn about classmates' projects, and gather
feedback to improve your report.

Your poster should make three things easy to understand:

1. The problem and why it matters.
2. Your approach and experimental setup.
3. Your results and the main lessons from them.

Choose a readable layout with clear figures and concise text. A three-column
layout organized around the problem, method, and results is one option; there
is no required poster template.

#### Grading

The poster is graded pass/fail based on completing a poster and attending your
assigned session to present it. Every team member must attend and participate
to receive credit.

### Report

Due Friday, December 4, 2026, at 11:59 PM. You may use up to three late days to
submit without penalty through Monday, December 7, 2026, at 11:59 PM.
Submissions after that time will not be accepted.

Carry out the project and refine your approach as you learn from experiments
and feedback. Write a research report that explains the question, the work you
completed, and the evidence supporting your conclusions.

#### Report contents

- **Abstract** — Summarize the research question, why it matters, your
  approach, the main findings, and the contribution.
- **Introduction** — Explain the problem in AI agents and the gap that
  motivates your work. Introduce your approach and give a brief overview of the
  results and insights.
- **Related Work** — Situate the project in the relevant research landscape.
  Discuss the closest studies in enough detail to explain how your work builds
  on them and which limitations or open questions it addresses.
- **Data** — Describe your tasks, environments, and datasets, including their
  sources, sizes, domains, and splits. Explain why they suit your research
  question and document any collection, annotation, filtering, or
  preprocessing.
- **Method** — Describe your approach and comparison baselines, justify the
  design choices, and explain your experimental setup and evaluation metrics.
  Include the model, agent harness, tools, training or inference procedure,
  compute budget, and hyperparameters needed to understand and reproduce the
  work. Additional implementation details may go in the appendix.
- **Results** — Present the evidence for your claims using tables, plots, and
  concrete examples. Compare against appropriate baselines, report uncertainty
  or significance where appropriate, and analyze failures as well as successes.
  Include qualitative findings when relevant.
- **Discussion** — Interpret the findings in relation to your research
  question. Explain the strengths and weaknesses of the approach, unexpected
  behavior, and what the results imply for building or studying agents.
- **Conclusion & Future Work** — State the main takeaway and its significance
  beyond your particular setup. Identify useful follow-up experiments or
  research directions.
- **Limitations** — Explain the boundaries of the evidence: constraints in the
  data, tasks, models, resources, or evaluation, and settings to which the
  findings may not generalize.
- **Ethical Considerations** — Discuss relevant risks from the agent's
  capabilities, tool access, data, or deployment. Address privacy, bias,
  potential misuse, and safeguards where applicable.
- **Team Member Contributions** — Describe each team member's contributions to
  the project, including implementation, experiments, analysis, and writing.

#### Submission

Submit a PDF report through Canvas, written in LaTeX using ACL format. Aim for
6–9 pages of main text, with a maximum of 9 pages. References and an optional
appendix do not count toward this limit. Length itself earns no credit; do not
pad a complete, concise report to reach nine pages. Follow the course submission
policies and ensure any submitted repository links are accessible to course
staff. Describe each team member's contribution to the project.

#### Grading

The report is evaluated on the clarity and completeness of the sections above,
the motivation and scope of the research question, the quality of the
implementation and experiments, and the depth of the analysis. Explain what you
completed and support your claims with evidence.
