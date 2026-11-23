# Manual audit (30 dev pairs): reproduction

Implements the runbook step 3 manual audit for a frozen set. The procedure is
offline and costs $0. Expect about 1–1.5 h per rater, plus about 15 min for the
rejection skim.

## Prerequisites

- A frozen audit directory, `src/data/audit_<v>/`, containing `dev_pairs.jsonl`.
- `construction_review.json` in that directory, produced by
  `python -m src.pairs.inspect ... --out <audit_dir>/construction_review.json`.
  See `production-audit.md`.

## Commands

```sh
A=src/data/audit_20261122-035722
# 1. Seeded sample: 30 pairs stratified to the set's hard share. Refuses to overwrite.
python docs/execution_docs/manual_review_sheet.py $A --make-sample
# 2. Blind page, for independent raters
python docs/execution_docs/manual_review_sheet.py $A --out review_blind.html
# 3. Optional: page pre-filled with a draft rater's labels, for verification
python docs/execution_docs/manual_review_sheet.py $A \
  --draft $A/manual_review/draft_labels_claude.json --out review_with_draft.html
```

Outputs are written to `$A/manual_review/`. That directory is gitignored
because it contains pair text, so share it out of band like the pairs.

Open a page in a browser. Answers auto-save in the browser. The two download
buttons export:
- `pair_id, rater, q1..q4, clean, note, changed_from_draft`;
- the rejection CSV.

## Sample design

`dev_pairs.jsonl` lists hard pairs first, so its first 30 lines are not a
random sample. The script draws `round(30 × hard share)` hard pairs and the
rest easy, using seed 20261123, then shuffles them. For
`audit_20261122-035722` that is 8 hard and 22 easy pairs. The sample is
recorded in `sample.json`.

## Rating

The four questions and the clean rule are those in runbook step 3.

Pre-filled ("draft") labels anchor the reviewer. If a draft is used, the paper
must say so ("labels drafted by an LLM and verified by author X"). At least one
rater should then use the blind page, so agreement can be reported between
independent labels.

Results go to `docs/pilot_results/manual-audit-<date>.md`.
