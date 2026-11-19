# Gate-3 distractor-rank failures — root cause and construction fix

**Date:** 2026-11-17
**Status:** root-caused and fixed offline (zero API spend); full suite green
**Spend:** $0 (entirely offline: dataset cache + BM25 + construction code)

## Purpose

The trial audit ([trial-audit-postmortem-2026-11-17.md](trial-audit-postmortem-2026-11-17.md))
found gate-3 failing on 34/36 candidates: the swapped-in distractor ranked at
BM25 positions 15–19 for the bridge sub-question, against a required top-5.
This doc records the two-part root cause and the fix.

## Root cause 1: ungrounded bridge queries (`grounded_question`)

MuSiQue's `#N` placeholders in decomposition questions refer to the step at
**1-based position N** — but `grounded_question` keyed its answers dict by
`step.id`, and MuSiQue step ids are global question-bank ids (e.g. 102775),
never 1, 2. The substitution never fired: bridge queries went to BM25 as
literal `'when did #1 leave the british empire'`. The token `#1` matches
nothing, so the query was scored against essentially its content words with
the hop-1 entity missing — the very token that identifies the bridge content.

Measured on the 36 trial candidates: bridge queries still containing `#N`
after grounding: **36/36**. The unit tests missed this because the fixture
used `id=1, id=2`, which coincidentally matches the placeholder numbering.

**Fix:** `grounded_question` keys answers by 1-based position
(`src/pairs/audit.py`). Effect: 1/36 → 9/36 first-choice gate-3 passes.

## Root cause 2: candidate selection ignored retrievability (`distractor.py`)

Distractor candidates were ranked by *length similarity to the bridge
paragraph* (with entity-match on the hop-1 answer as a source prior) — a
surface proxy with no connection to what gate-3 measures. Offline
measurement over all candidate pools:

| Selection strategy | Pairs with ≥1 gate-3-passing candidate |
|---|---|
| Old (length-sorted, first 3 candidates, retries) | 10/36 |
| Any candidate, retrievability-ranked | 26/36 |

The gate's own comment states the design intent — "the distractor must be
tempting for the *bridge query*" — so selection should optimize exactly
that. The old ordering wasted judge-budget retries on pre-doomed candidates
and picked external fallbacks that share zero query vocabulary.

**Fix:** `generate_candidates` now ranks every candidate (entity-matched and
external fallback, deduped across sources) by `_gate3_sort_key`:
1. Deterministic gate-3 failures (distractor not in pool, or gold leak) last
   — these fail before the judge is consulted, so trying them burns budget.
2. Bridge-query BM25 rank of the swapped-in distractor (lower first).
3. Length similarity as a weak tie-break.

Gate-3 itself is unchanged and remains authoritative: it verifies rather
than tautologically passes (it independently recomputes rank and catches
gold leaks), and the audit's retry loop still re-audits each swap.

**Measured effect on the 36 trial candidates (offline):**
first-choice gate-3 pass rate 9/36 → **26/36** (rank histogram: 12× rank 0,
9× rank 1, 4× rank 2 …), matching the offline ceiling of 26/36.

## Note on side effects

- `retrieval_diagnostics` (support ranks recorded into frozen pairs) uses
  the same `grounded_question` helper, so its recorded sub-question ranks
  were also ungrounded in any previously frozen set. Any pre-fix frozen set
  is invalid; the current `src/data/` is empty pending the re-run.
- The per-pair `construction` dict now reflects a retrievability-ranked
  first choice; `inspect.py`'s `distractor_sources` breakdown will shift
  toward `external_fallback` (32/36 vs the old 22/36) because
  entity-matched paragraphs that don't overlap the bridge query vocabulary
  now correctly lose to query-relevant externals.

## Adaptations

- **2026-11-17:** candidate ranking switched from length-similarity to
  bridge-query BM25 retrievability, and `grounded_question` fixed to map
  `#N` by position. Reason: 34/36 gate-3 failures traced to ungrounded
  queries + a selection heuristic orthogonal to the gate's criterion (the
  measurement ladder above). Both fixes verified offline on the trial
  candidate set: 1/36 → 26/36 first-choice gate-3 passes.
