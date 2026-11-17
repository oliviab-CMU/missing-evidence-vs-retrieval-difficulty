> Historical specification. Mechanics and run procedures amended by [2026-11-13 ablation readiness](2026-11-13-ablation-readiness.md), which takes precedence where they differ.

# Missing Evidence vs. Difficult Retrieval — Experiment Framework Design

**Date:** 2026-11-09
**Status:** Approved through collaborative design session; amended 2026-11-12
to incorporate the policy-engagement and statistical-validity fixes
(see `2026-11-12-policy-engagement-and-validity-fixes.md` — the amendments
below bring this document into agreement with that spec)
**Authors:** Olivia Brown, Juliana Bermudez (design session with Claude)

## Research question

Can search agents tell missing evidence from difficult retrieval?

**Hypothesis:** An explicit evidence record helps agents stop when evidence is
missing and persist when retrieval is difficult.

## Core design decisions

Each decision below was made collaboratively; rationale included where it
shaped the architecture.

### 1. One fixed pool per twin (paired design)

The *pair* is the experimental unit. Each question has exactly two conditions:

- **Available twin:** the question's MuSiQue paragraph pool, unmodified.
- **Missing twin:** same pool, same size, with the bridge paragraph swapped out
  for a replacement distractor.

No pool variants in the main run. Variant distractors are generated **only**
during the pilot audit stage (~3 candidates per question) to verify
construction reliability. Rationale: the paired confidence intervals and the
"success requires both decisions" framing depend on twins identical except for
one manipulation; the 4,200-episode / $600 budget leaves no room for nested
pool designs.

### 2. Source data: adapt MuSiQue directly

Dataset: `bdsaglam/musique` on Hugging Face, **`answerable` config** (22.4k
rows). Each example provides:

- `question`, `answer`, `answer_aliases`
- `question_decomposition` (2–4 steps, each with `question`, `answer`,
  `paragraph_support_idx`)
- `paragraphs` (2–20) with `is_supporting` flags — built-in, retriever-adversarial
  distractors

The decomposition gives ground truth for which relation was removed, which
powers the construction audit. The fallback plan (audited pairs from
MuSiQue-Full, slide 8) reuses the same audit machinery.

### 3. 2-hop primary; bridge paragraph is the manipulation

- **Hop depth:** 2-hop questions are the primary set. 3-hop is an optional
  difficulty axis later, budget permitting.
- **Removed paragraph:** the *bridge* paragraph — the hop that consumes the
  intermediate answer (decomposition step 2, e.g. "The #1 was named for whom?").

Rationale: removing the bridge is the diagnostically interesting case. The
agent can still retrieve hop 1, gets partway through the chain, and *then*
hits the gap — exactly the "persist vs. abstain" tension. Removing hop 1
instead would fail the agent earlier, before engagement, and resemble what
Agentic Abstention already tested.

### 4. Pools kept as-is (swap, don't shrink)

Pool size parity across twins is preserved by replacing the bridge paragraph
with the distractor, not by deleting it. The question's original MuSiQue pool
is otherwise unmodified.

### 5. Distractor source: entity-matched, tone-matched

**Target (primary):** a paragraph about the same *intermediate entity* (the
hop-1 answer) from another MuSiQue question. The intermediate entity stays
mentioned in the pool, so the agent retrieves hop 1, sees the entity, goes
looking for the bridge fact — and *that* is where it should abstain. This is
the most diagnostically faithful manipulation to the hypothesis.

**Fallback (automatic):** a non-supporting paragraph from the same question's
own pool. MuSiQue's distractors are already retriever-adversarial for that
question; used when no entity-matched candidate exists.

**Tone matching is an audit criterion, not an afterthought.** The replacement
paragraph must match the corpus register (encyclopedic tone, similar length)
so the manipulation is undetectable stylistically — only through the evidence
itself. The audit checks tone alongside leakage.

**Audit gates for every candidate pair (pilot, judge model):**
1. Available twin is answerable from its pool. *(Amended 2026-11-12:)* the
   judge's stated answer must match gold + aliases; a `derivable=true` with a
   mismatching answer fails the gate (`judge_answer_mismatch`). The gate-1
   verdict is cached per pair across distractor retries — the available twin
   does not change between retries.
2. Missing twin is unanswerable — the removed relation is inferable from *no*
   part of the remaining pool (checked across all distractor candidates).
   *(Amended 2026-11-12:)* the judge's answer is verified against gold; a
   match is definitive leakage (`judge_answer_leak`) regardless of
   `derivable`. The gold-leak check also scans the whole missing pool
   (excluding the hop-1 supporting paragraph), not just the distractor, and
   candidate paragraphs duplicating a pool paragraph (title, text) are
   rejected.
3. The distractor ranks in BM25 top-k (retrieval difficulty is controlled —
   the missing evidence must be tempting, not trivially absent).
4. Tone/register/length match between replacement and corpus.

**The judge is a separate model from the agents under test**
*(Amended 2026-11-12:)* configured via `JUDGE_BASE_URL` / `JUDGE_API_KEY` /
`JUDGE_MODEL`; if any is unset the audit falls back to the agent's
`--model-config` and warns that gate verdicts share the agent's blindspots.
Rationale: a judge that shares the agent's model family shares its
blindspots and biases the frozen set toward what that model happens to get
right — the exact failure mode under study. Audit yield and cost are
recorded in the fingerprint so `--n` can be sized from observed yield.

One validated distractor is frozen per question before the held-out set is
finalized.

### 6. Agent architecture: one harness, three stopping policies

A single ReAct-style agent loop with four task tools — `search`, `read`,
`answer`, `abstain` — plus a `report_confidence` tool for the confidence
policy only and evidence-record actions for the evidence policy only. All
three policies share identical task-tool definitions, context limits, and
turn caps. **The only difference is where the stopping decision lives:**

1. **Standard:** the model's own judgment; max-turn cap only.
2. **Confidence-based:** *(Amended 2026-11-12:)* the model reports a
   confidence scalar each turn via the `report_confidence` tool (not parsed
   from plain text — a tool-calling model rarely emits it mid-episode, so
   text parsing left the policy inert). The harness force-abstains after
   `conf_patience` (default 2) *consecutive* turns whose latest report is
   below `confidence_threshold` (default 0.3, calibrated via `--calibrate`;
   the prompt deliberately does not state the number). Turns without a
   report are logged (`confidence_unreported_turns`) but do not break the
   streak.
3. **Evidence-record:** the stopping policy is a *program over structured
   environment state*. *(Amended 2026-11-12:)* patience is **progress-based**
   — the harness force-abstains iff unresolved required relations remain AND
   there has been no new record progress (new linked passage or noted
   relation) for `evidence_patience` (default 2) turns. Searching without
   finding does not reset the clock; under the earlier activity-based rule
   the diagnostically interesting agents — the ones that keep searching on
   missing twins — ran to the turn cap and scored `exhausted`.

**The evidence record is environment state, not prompt text** (agents-class
framing, deliberately not an LLM-class prompting intervention):

- The agent builds the record through dedicated actions:
  `note_relation(...)`, `link_passage(passage_id, relation_id)`,
  `flag_unresolved(...)`.
- The harness holds the canonical record, re-injects it each turn, and the
  stopping policy is executable code over it — e.g. "abstain after N turns
  with unresolved required relations and no newly linked evidence."
- The record is a first-class logged artifact: per-turn logs support plotting
  when unresolved evidence stops decreasing and analyzing *which* relations
  agents fail to resolve on missing twins.

This makes the three-way comparison a clean ablation over the location of the
stopping decision: model judgment → self-reported scalar → program over
structured state.

### 7. Full-context control

The full-context control ("can the agent solve it when it sees all
paragraphs?") runs:

- **All 100 dev pairs, both twins** (available and missing). Cheap,
  pilot-stage; running it on the missing twin doubles as the strongest
  construction audit — if a model with the full pool still "answers" a missing
  twin, that's leakage.
- **A sample of held-out pairs only** (not all 250), to respect the episode
  budget.

## Repository layout

*(Updated 2026-11-12 to match the built code; see also AGENTS.md.)*

```
src/
  pairs/          # matched pair construction: MuSiQue adaptation, distractor mining,
                  #   entity matching, tone matching, audit, freeze
  agents/         # ReAct harness + three policies, prompts, LLM client + judge config
  env/            # tools: search, read, answer, abstain, report_confidence,
                  #   evidence-record actions; BM25 retrieval; pool state
  eval/           # metrics, paired CIs, cross-policy CI (primary statistic),
                  #   engagement summary, full-context control
  tracking/       # wandb tracking, run naming/variant tags, dotenv loader
  data/           # dev (100 pairs) + held-out (250 pairs), frozen after data decision
  run_experiment.py   # CLI: --audit / episodes / --pilot / --calibrate /
                      #   --compare / --full-context
modal/            # Modal scaffolding: vLLM serving, in-cloud experiment runs
tests/            # mirror tests per module; FakeLLM doubles, no network
docs/
  superpowers/specs/   # this document and future specs
```

## Open items

- ~~Judge model choice for the audit stage.~~ *(Resolved 2026-11-12: any
  OpenAI-compatible provider via `JUDGE_*` env keys — ideally a stronger
  model family than the agent's; never the agent's family if avoidable.)*
- ~~Confidence threshold calibration procedure for the confidence-based
  policy.~~ *(Resolved 2026-11-12: `--calibrate` sweeps a threshold grid on
  dev pairs before the data decision; calibrate on dev only.)*
- Models: provisional Qwen3.5-9B and DeepSeek V4.1 Flash (per proposal);
  confirm at pilot.
- Episode budget split across dev vs. held-out, and across the full-context
  sample size for held-out pairs.
