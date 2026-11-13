# Ablation readiness and analysis plan — 2026-11-13

This specification supersedes the mechanics, artifact paths, audit details, and
calibration procedures in the November 9–12 specifications where they differ.
It implements the November 13 repository review. Live data/model validation is
still required; offline passing tests are not evidence of experimental validity.

## Interventions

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

## Construction and audit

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

## Dev calibration and held-out analysis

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

## Artifacts and execution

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
