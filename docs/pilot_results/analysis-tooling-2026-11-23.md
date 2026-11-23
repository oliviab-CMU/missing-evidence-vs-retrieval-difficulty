# Analysis tooling: E5.1 error taxonomy and E5.2 feature-outcome (2026-11-23)

**Purpose.** The minimal publishable plan includes E5.1 (error taxonomy) and
E5.2 (feature-outcome correlation, descriptive) from `docs/plans/ablation-plan.md`.
Before this change, nothing joined pair construction features (`construction.retrieval`,
`distractor_source`, `hard`), the reviewed annotations, or the closed-book covariate
to episode outcomes. Category counts also had no per-category intervals. The tool
is ready before the live runs, so analysis needs no new code after them.

**Design.** `python -m src.eval.analysis` (`src/eval/analysis.py`) is offline, with
no model calls and no network.

```sh
python -m src.eval.analysis --results <one JSONL per (model, policy) run ...> \
  --pairs <frozen pair files ...> [--closed-book <one JSONL per model ...>] \
  [--out results/analysis/<timestamp>/]
```

- **Reuse.** Each episode is re-classified with `metrics.classify_episode`, which is
  annotation-aware and uses lenient as primary and strict as secondary, as
  `--compare` does. Intervals use `report.count` (Wilson 95% via
  `stats.wilson_ci`). Paired differences use `stats.paired_comparison`.
  Annotation flags come from `annotations.annotation_report`. The tool also reuses
  `run_experiment.invalid_marker` and `load_pairs`, and `freeze.pairs_digest`.
- **Refusals** (`AnalysisError`; the CLI exits with "analysis refused: ..."):
  - an `.invalid.json` marker;
  - rows without `run_config`;
  - a `run_config.pairs_sha256` that does not match the covered pairs, which
    also catches partial runs;
  - a repeated (model, policy, max_turns, split), so seeds and variants are
    never pooled;
  - a file that mixes models, policies or run configurations;
  - incomplete twins or duplicate rows;
  - unknown pair ids, or a pair id repeated across `--pairs` files;
  - real infrastructure errors (truncation is a scored category);
  - closed-book files with error rows, two closed-book files for one model,
    or a closed-book row whose musique_id or question differs from the pair
    (pair ids are per-build).
  - An existing `--out` is refused.
- **Never pooled.** Every table is per run: (model, policy, split, max_turns).
  Paired differences are computed only within the same model, split and turn cap,
  against `standard`. If a policy's pair coverage differs from standard's, its
  comparison is skipped and listed (`paired_differences_skipped`); it is never
  silently intersected.
- **Outputs.**
  - `pair_features.csv`: construction features (hop1/hop2 grounded and
    full-question ranks, distractor rank and source, `hard`, pool size), the
    annotation flags, the heuristic `question_mentions_current`, and per-model
    `closed_book_{strict,lenient}_<model>`.
  - `episode_outcomes.csv`, `pair_outcomes.csv`.
  - `error_taxonomy.csv` (E5.1): failure modes named in plain words, per run ×
    condition, overall and split by difficulty and distractor source.
  - `feature_outcome.csv` and `paired_differences.csv` (E5.2).
  - `summary.json`, `summary.md`, `provenance.json`. Provenance lists every
    input's run_id, code/pairs/annotation sha256, and any distinct `code_sha256`
    values, which are allowed here.
- **E5.2 strata:** all; hard vs easy; entity_matched vs external_fallback;
  distractor_rank 0 vs > 0; closed-book known vs unknown (per model, lenient and
  strict, only for files given); including vs excluding degenerate pairs (labelled
  SENSITIVITY ANALYSIS ONLY). Fields missing from the input are reported as
  `not_recorded` or `not_probed`. Strata with n < 10 pairs are flagged "too
  small". Every paired row is labelled "DESCRIPTIVE, not confirmatory; no
  multiplicity correction".

**Results.** Tests only; the tool has not run on real data because the live runs
have not happened. `tests/eval/test_analysis.py` has 43 offline tests, all on
fakes. They cover each refusal; feature extraction, including missing fields;
annotation flags against the reviewed file; the closed-book join by model; joint
success under lenient and strict; strata counts and Wilson intervals checked
against `stats.wilson_ci`; paired differences aligned by pair_id (rows in reversed
file order) and checked against `stats.paired_comparison`; no cross-model
comparisons; skips when coverage differs; the too-small flag at n = 9 vs 10;
truncation, including legacy truncation, as a category; all outputs written;
refusal of an existing `--out`; and byte-identical output across reruns and input
order. Full suite: 660 passed.

**Interpretation.** None yet. Once runs exist, `summary.md` is the digest to
quote. The confirmatory policy effect remains `--compare` (lenient joint mid-p)
with Holm from `src.eval.contrasts`. E5.2 only describes where effects and
failures concentrate.

**Spend.** $0 (no model calls).

## Adaptations
- **No p-values in E5.2.** The plan says "CIs and no significance claims". The
  paired rows report the 2×2 table, the risk difference and its Newcombe 95%
  interval, but no McNemar p-values.
- **`question_mentions_current` is a heuristic.** It is the regex
  `\b(current|currently|present|now)\b` on the available question, a rough flag
  for time-sensitive gold. It is not a reviewed label and is reported as
  HEURISTIC.
- **Closed-book flags are read as stored.** The probe's `strict`/`lenient`
  flags are used as written. Any input made under another annotation file is
  listed in `provenance.scoring.inputs_made_under_other_annotation_file`. They
  are not re-scored.
- **`hard`** comes from `Pair.hard`, falling back to `construction.hard`. It is
  not recomputed. A pair without either is `not_recorded`.
- **The category `premature_refusal`** is written as `premature_abstention`
  (`CATEGORY_RENAMES`), as at the tracker boundary.
