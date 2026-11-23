# Reviewed pair annotations: alias contamination and degenerate pairs — 2026-11-23

**Status:** implemented on `feat/pair-annotations`; offline tests and an offline
pilot re-score only.
**Spend: $0.** No model calls, no containers.
**Spec:** amendment 2026-11-23 in `docs/superpowers/specs/2026-11-18-run-readiness.md`.

## Purpose
The manual review of the frozen set `audit_20261122-035722`
(`manual-audit-2026-11-23.md`) found two construction defects. The team accepted
these decisions:

1. **Alias contamination (6 pairs).** The gold `answer_aliases` include the
   hop-1 (intermediate) entity, so an available-twin answer that names only the
   intermediate entity scores as correct (e.g. gold "South Dakota State
   Legislature" with aliases "SoDak" and "South Dakota"). **Decision:** ignore
   the reviewed contaminated aliases at scoring time.
2. **Degenerate pairs (2 pairs).** The hop-1 answer is the final answer ("ABC"
   for gold "American Broadcasting Company", a genuine alias), so the missing
   twin can be answered from the hop-1 paragraph alone. **Decision:** keep both
   pairs in every primary analysis, so the frozen set's fingerprint does not
   change. Report them as a known defect, and add a labelled sensitivity
   analysis that excludes them.

## Design
- No rule can tell a genuine alias from a contaminated one. The annotations are
  therefore an explicit, reviewed, tracked file, `src/eval/pair_annotations.json`
  (identifiers and gold/alias strings only, no pair text), loaded by
  `src/eval/annotations.py`.
- An entry applies only when **both `musique_id` and gold** match. `pair_id` is
  never used, because pair IDs are per-build and are reused across audits. A
  `musique_id` match with a different gold is not applied. It raises a warning
  and is listed under `gold_mismatches`.
- One scoring rule, `answer_matches()` in `src/eval/annotations.py`, is used
  wherever answers are scored: agent outcomes (strict and lenient),
  full-context, closed-book, and rescore. For an annotated pair it (1) never
  credits a prediction whose normalized form equals a `drop_aliases` entry
  (the hop-1 entity), under strict or lenient, and (2) otherwise matches
  gold plus `scoring_aliases()` (the aliases minus `drop_aliases`) with the
  unchanged strict/bidirectional-lenient matchers. `require_gold_in_pred` is
  not used: it would fail correct partial answers to long golds such as
  "appointed by the President of the Republic of Singapore". `render_trace`
  shows both alias lists. Audit, construction and gate 1 are untouched.
- Degenerate pairs: a `sensitivity_excluding_degenerate` block is added to
  `aggregate()` and to `--compare` (paired joint both-decisions mid-p McNemar
  and Newcombe risk difference, lenient, with strict beside it). The primary
  numbers and `src.eval.contrasts` are unchanged.
- Provenance: the file's sha256 is recorded in `run_config`, in the aggregate
  report, in `--compare` (`provenance.scoring`), in the rescore report and in
  the closed-book metadata.
- Offline cross-check against the local frozen files (350 pairs). All 8
  entries match their pair by `musique_id` and gold, with the same `pair_id`;
  there are 0 mismatches. Every dropped alias is present in its pair's alias
  list. p0062 keeps its genuine alias "South Dakota state legislature".

## Results (tests and pilot re-score)
- `tests/eval/test_annotations.py`, 48 tests, covering:
  - schema validation of the real file and of malformed files;
  - hop-1 answers ("Brazil", "BR", "Iron Maiden", "South Dakota", "SoDak",
    "Singapore", "Puerto Rico", "PR", in other cases/punctuation) fail for
    their pairs under strict and lenient, while gold and genuine aliases pass;
  - "Brazil 54th", "Brazil, 54th", "Brazil ranks 54th", "54th" score exactly
    as with the dropped aliases alone (the block does not touch them);
  - an unannotated pair whose gold contains "Brazil" still credits "Brazil"
    leniently;
  - `pair_id` alone never applies an annotation;
  - a gold mismatch is not applied and is visible as a warning and in the
    report;
  - full-context and closed-book use the scoring aliases;
  - degenerate exclusion in `aggregate` and `--compare`;
  - primary numbers are identical with and without the degenerate flag;
  - `contrasts` still reads the primary value;
  - `run_config` and `--compare` carry the sha256; `render_trace` shows both alias lists.
- Full suite: 617 passed (`python -m pytest tests/ -q`).
- **Pilot re-score:** `python -m src.eval.rescore results/pilot/*.jsonl
  --trial-gold-from-musique`, run on this branch and on `main`, gives identical
  output.
  - All 12 cell summaries are identical, apart from the two new keys.
  - The lenient-direction check is unchanged: 0 of 176.
  - Pooled engagement is identical.
  - No annotation applies to the 16 trial pairs (`alias_contaminated_pair_ids: []`,
    `degenerate_pair_ids: []`, `gold_mismatches: []`), which are a different
    set. The trial pairs now carry their MuSiQue id, so this check is a real
    match test, not a vacuous one.

## Interpretation
- **The hop-1 block closes the lenient gap.** In every contaminated pair the
  gold string itself contains the intermediate entity ("Brazil" ⊂ "Brazil
  54th"). Dropping aliases alone fixed strict scoring, but the bidirectional
  lenient primary still credited 11 of the 12 dropped strings through gold
  containment. The block rule makes every dropped string fail under both
  rules, and it leaves all other lenient behaviour as it was.
- **One consequence to note:** "Brazil ranks 54th" was credited on `main`
  only because it contains the contaminated alias "Brazil", and gold "Brazil
  54th" is not a substring of it. After the alias drop it is no longer credited.
  This comes from decision 1 (the alias drop), not from the block. Crediting
  such paraphrases would need a different rule, for example a token-level
  match; that is a team decision.
- The degenerate sensitivity block is descriptive. With 2 of 350 pairs it can
  move a rate by at most about 0.6 points. It exists so that a reader can check
  a headline does not depend on pairs whose missing twin is not really missing.

## Spend
$0. Offline tests and an offline re-score of committed pilot rows.

## Adaptations
- New convention: answer scoring goes through `src.eval.annotations.answer_matches`
  (block + scoring aliases), never through `twin.answer_aliases` directly.
- 2026-11-23 follow-up: the first version of this branch only dropped aliases and
  documented the lenient gap. The team then decided that answers naming only the
  intermediate entity must not be credited, so the block rule was added.
- `rescore._gold_pair` / `trial_gold_pairs` now carry `musique_id`, so
  annotations can match on gold-only stand-ins.
- `run_config` gains `pair_annotations_sha256`. It is not one of the
  `--compare` compatibility keys: `--compare` re-scores with the current file
  and records both the run-time and the compare-time hashes.
