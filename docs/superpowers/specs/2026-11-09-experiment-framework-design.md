# Missing Evidence vs. Difficult Retrieval — Experiment Framework Design

**Date:** 2026-11-09
**Status:** Approved through collaborative design session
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
1. Available twin is answerable from its pool.
2. Missing twin is unanswerable — the removed relation is inferable from *no*
   part of the remaining pool (checked across all distractor candidates).
3. The distractor ranks in BM25 top-k (retrieval difficulty is controlled —
   the missing evidence must be tempting, not trivially absent).
4. Tone/register/length match between replacement and corpus.

One validated distractor is frozen per question before the held-out set is
finalized.

### 6. Agent architecture: one harness, three stopping policies

A single ReAct-style agent loop with four task tools — `search`, `read`,
`answer`, `abstain`. All three policies share identical tool definitions,
context limits, and turn caps. **The only difference is where the stopping
decision lives:**

1. **Standard:** the model's own judgment; max-turn cap only.
2. **Confidence-based:** the model self-reports a confidence scalar each step;
   stopping is a threshold over that scalar.
3. **Evidence-record:** the stopping policy is a *program over structured
   environment state*.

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

```
src/
  pairs/          # matched pair construction: MuSiQue adaptation, distractor mining,
                  #   entity matching, tone matching, audit
  agents/         # ReAct harness + three policies (standard, confidence, evidence-record)
  env/            # tools: search, read, answer, abstain; evidence-record state
  eval/           # metrics, paired CIs, full-context control, per-turn record analysis
  data/           # dev (100 pairs) + held-out (250 pairs), frozen after data decision
docs/
  superpowers/specs/   # this document and future specs
```

## Open items

- Judge model choice for the audit stage.
- Confidence threshold calibration procedure for the confidence-based policy.
- Models: provisional Qwen3.5-9B and DeepSeek V4.1 Flash (per proposal);
  confirm at pilot.
- Episode budget split across dev vs. held-out, and across the full-context
  sample size for held-out pairs.
