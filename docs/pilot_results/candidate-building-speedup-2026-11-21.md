# Candidate-building speedup — 2026-11-21

**Status:** fixed (branch `perf/candidate-building`); output byte-identical
**Spend:** $0 (offline profiling and benchmarks; no model calls)

## Purpose
The first production `--audit` (default 4,000 candidates, `--workers 8`) ran for
more than an hour at 100% of one core and wrote nothing: no audit directory and
no judge cache. It was not stuck. `build_candidates` ranks every question's
distractor candidates before the first judge call, single-threaded and silently.
Measured at about 2 s per question, so about 2.3 h before judging starts.

## Profile (3 real questions, cProfile)
All the time is in `_gate3_sort_key`, about 2,100 calls per question (one per
scanned candidate paragraph). Each call:
- deep-copies the whole pair via `build_pair` (~39%);
- rebuilds BM25 over all 20 paragraphs, re-tokenizing the 19 unchanged ones (~38%);
- re-normalizes every paragraph for the gold-leak scan (~16%).

## Fix
`_Gate3Ranker` computes the per-question work once: the unchanged paragraphs'
tokens, their leak verdicts, the bridge query and the duplicate set. Per
candidate it tokenizes and leak-scans only the new paragraph and ranks with the
real `BM25Okapi` on the same token lists. Identical inputs give identical scores
and tie order.
- `gold_leak` is split into `leak_context` and `paragraph_leak` with unchanged
  semantics. `bridge_question` delegates to `bridge_query_for`.
- Pools where the hop-1 paragraph shares the bridge's idx, or idx values repeat,
  fall back to the reference key (0 of 30 sampled questions did).
- The audit prints `building candidates: k/N questions (… min left; offline, no
  judge calls yet)` to stderr every 100 questions.

## Verification
| Check | Result |
|---|---|
| Every candidate key, fast vs reference, 30 real questions | **62,559 / 62,559 identical** (51,854 ranked, 10,705 leak-doomed) |
| `build_candidates`, 120 real questions: original `main` vs this branch | same digest `5f62858b…` over pairs and all ranked candidates |
| Time, 120 questions | 257 s → **92 s** (2.8×) |
| Projected default audit build (4,000 questions) | ~2.3 h → **~45 min** (estimate) |

Tests: exact key equality on crafted cases (ranked, gold leak, alias leak,
duplicate, pre-existing pool leak, generic gold, fallback path); per-paragraph
leak vs `gold_leak` on built pairs; progress callback order and pair-id
determinism; CLI progress lines. Suite: 464 passed.

## Rejected: multi-process building
Also tried: a spawn-based process pool (`ProcessPoolExecutor`). Output was
identical, but on the team's Apple M4 (4 performance and 6 efficiency cores,
already swapping) it was **slower** than the single-process fast path (120 s
vs 92 s for 120 questions). Each process rebuilds the corpus index (~17 s) and
holds ~1.5 GB. An earlier `multiprocessing.Pool` variant also hung forever when
a worker failed to start. Not worth the complexity and memory risk; dropped.

## Adaptations
- 2026-11-21: expect the audit's offline build phase to take ~45 min at the
  default `--n 4000` (watch the progress lines). Judging starts after it.
  An audit already running on older code keeps its ~2.3 h build.
