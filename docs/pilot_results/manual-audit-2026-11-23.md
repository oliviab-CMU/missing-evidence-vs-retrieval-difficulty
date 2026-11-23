# Manual audit of the frozen set: passes on validity (29/30), fails the literal rubric (24/30) (2026-11-23)

**Status:** complete for one rater. A blind second rater is recommended (see
*Limitations*).
**Set:** `audit_20261122-035722` (dev split).
**Spend:** $0, offline.
**Reproduction:** [execution_docs/manual-audit.md](../execution_docs/manual-audit.md).
Labels, the sample and the review pages are in
`src/data/audit_20261122-035722/manual_review/`, which is gitignored because it
contains pair text.

**How the labels were made (disclose in the paper).** Claude, an LLM, drafted
every label. One author (jbermud2) then verified all 30 pair labels and all
15 rejection labels and changed none of them. Treat this as one verified rater,
not two independent humans.

## Purpose

This is runbook step 3. It is the proposal's validity precondition (at least
27/30 clean) and must come before any claim. It checks, on a sample, that
construction did what the audit says it did. It also skims 15 rejected attempts
to see whether the judge rejected good pairs.

## Design

- **Sample:** 30 dev pairs drawn with seed 20261123, stratified to the set's
  hard share: 8 of 25 hard and 22 of 75 easy, then shuffled.
  - The runbook said to take "the first 30 lines". Since the hard quota,
    `dev_pairs.jsonl` lists the hard pairs first, so those lines are 25 hard and
    5 easy. That would have been a biased sample; the runbook is corrected.
  - By distractor source the sample is 25 entity-matched and 5 external
    fallback. Fallback is 16.7% of the sample against 10.3% of the frozen set.
- **Questions:** Q1–Q4 as in runbook step 3. Each pair is also scored under two
  clean rules:
  - **Literal (runbook):** Q1 yes, Q2 yes, Q3 yes, Q4 no.
  - **Validity:** Q1 yes, Q2 yes, Q4 no. Q3 is recorded as a measure of how
    strong the manipulation is.
- **Review aid:** for each pair, the page shows every other missing-pool
  paragraph that mentions a hop or gold answer. Borderline Q2 cases were then
  checked by reading the full paragraph (p0054, p0039, p0004).
- **Whole-set scan:** every one of the 350 pairs was checked for gold aliases
  that equal an intermediate hop answer. This scan came out of the review of
  p0062.

## Results

| Stratum | n | Literal clean | Wilson 95% | Validity clean | Wilson 95% |
|---|---|---|---|---|---|
| All | 30 | **24** | 0.63–0.91 | **29** | 0.83–0.99 |
| Hard | 8 | 7 | 0.53–0.98 | 8 | 0.68–1.00 |
| Easy | 22 | 17 | 0.57–0.90 | 21 | 0.78–0.99 |

Answers by question:

| Question | Result |
|---|---|
| Q1 (chain supported in the available pool) | 29 yes, 1 no |
| Q2 (relation absent from the missing pool) | 30 yes |
| Q3 (replacement concerns the bridge entity) | 24 yes, 6 no |
| Q4 (giveaway) | 30 no |

**Failures:**
- **Q3 (6 pairs):**
  - External fallback, off-topic by design: p0054, p0165, p0034, p0015, p0159.
  - Homonym: p0024's replacement is about Chelsea, London, not Chelsea,
    Massachusetts.
  - In all six the missing twin is still valid.
- **Q1 (1 pair):** p0159's hop-1 paragraph calls Edwin Abath "an Aruban
  politician" but never gives his birthplace. The chain needs an inference the
  text does not support.

**Observations that do not fail the rubric:**
- **Underspecified MuSiQue questions:** p0004 ("the island") and p0039
  ("fewest troops in Korea", with no time). Neither missing pool offers a
  competing answer; this was checked.
- **Time-sensitive gold answers** ("current ..."): p0052, p0213, p0063, p0390.
- **Inference temptation without evidence:** p0339's replacement says Macau was
  a Portuguese colony.
- **Strong confusables, which is what the design wants:**
  - a former Jamaican PM;
  - historical Speakers of Ghana;
  - same-title paragraphs for Atlantic City and New Delhi;
  - a second Crimean War paragraph.

**Rejection skim (15 sampled attempts):**
- **5 look like false rejections:**
  - 4 failed only because the judge's reply was truncated (R1, R5, R7, R14;
    R5 and R7 are the same pair);
  - 1 was flagged for a leak on the generic alias "tune" (R13).
- **7 were correct:**
  - a paraphrase leak (R2);
  - likely real gold leaks (R10, R11);
  - a fair tone verdict (R9);
  - broken MuSiQue chains (R4, R6, R15).
- **3 are unsure** (R3, R8, R12).

**Whole-set scan (350 pairs), beyond the sample:**
- **Degenerate pairs (2): p0158 (dev) and p0311 (held-out).** The hop-1 answer
  "ABC" *is* the gold "American Broadcasting Company". The missing twin can be
  answered from the hop-1 paragraph alone.
- **Contaminated gold aliases (6): p0022, p0062 (dev); p0960, p0303, p0520,
  p0583 (held-out).** The alias list contains the intermediate entity ("Iron
  Maiden", "South Dakota", "Brazil", "Singapore", "Puerto Rico"), so an
  available-twin answer naming only that entity is scored correct.
- Neither problem is visible to Q1–Q4.

## Interpretation

1. **Valid on the dimensions that matter for the claim.** The research question
   needs:
   - available twins that are answerable (Q1);
   - missing twins whose evidence is really gone (Q2);
   - no surface cue revealing the condition (Q4).
   
   All 30 Q2 answers and all 30 Q4 answers pass, and Q1 fails once.
2. **The Q3 failures are a property of the construction contract, not defects.**
   The current contract allows "distinct external replacements, preferring
   intermediate-entity matches" (AGENTS.md, Mechanics). So about 10% of
   replacements are off-topic by design, and some entity-matched replacements
   match only a name. Those missing twins are probably *easier*, since nothing
   on-topic tempts the agent. This is a manipulation-strength limitation, and
   it belongs with the planned E2.2 source analysis.
3. **The judge's false rejections confirm the production-audit finding.** They
   come from truncation and from over-firing on generic aliases. They cost
   yield, not validity: no false accept was found.

## Decisions (accepted 2026-11-23)

1. **Gate.** The gate uses the **validity rule**: 29/30, which passes. Q3 is
   reported descriptively, and the literal 24/30 is reported alongside.
   - *This rule was chosen after seeing the Q3 results.* The paper must say so
     and show both numbers.
   - The justification is the conflict between the runbook's Q3 wording and
     the construction contract, which allows fallback replacements.
2. **Contaminated aliases.** At scoring time, ignore the reviewed contaminated
   aliases, using a checked-in annotation file (`src/eval/pair_annotations.json`).
   - It is a reviewed list, not a heuristic: "ABC" is a genuine alias,
     "South Dakota" is not, and no rule separates the two.
   - The audit and the frozen set are unchanged.
   - Implemented in a separate PR, before calibration.
3. **Degenerate pairs.** Keep both in every primary analysis, so the frozen
   set's fingerprint is unchanged. Report them as a known construction defect,
   and add a sensitivity analysis that excludes them. Same PR.

## Limitations

- **One rater, model-drafted.** At least one other person should rate the blind
  page (`review_blind.html`), so agreement between independent labels
  (raw agreement, Cohen's κ) can be reported. Until then, say "one
  author-verified rater".
- **Small and uncertain.** n = 30, and the validity Wilson lower bound is 0.83.
  The hard stratum has only 8 pairs.
- **Q2 relies partly on string matching.** The helper lists paragraphs that
  mention hop or gold answers. Paraphrases that mention neither could be
  missed, although the full pools were skimmed for flagged cases.

## Spend

$0.

## Adaptations

- **2026-11-23.** Sample changed from "the first 30 lines" to a seeded,
  stratified sample (see Design). Runbook corrected.
- **2026-11-23.** Gate decided on the validity rule with Q3 descriptive (see
  Decision 1, including the disclosure that it was chosen after the results).
- **2026-11-23.** Labels were drafted by an LLM and verified by one author, not
  produced by two independent humans as the runbook specifies. Disclosed above.
