# Findings so far (living digest; last updated 2026-11-26)

This page collects the results to date for the poster (Dec 1/3) and the report
(Dec 4). Every line links to the dated doc that holds the evidence.

**Update this page whenever a new results doc lands.** It summarizes those docs
and never replaces them. If this page and a source doc disagree, the source doc
wins.

**Where we are (2026-11-26):**

- **Frozen pair set:** 350 pairs (100 dev, 250 held-out; 88 hard). The manual
  audit passes on validity (29/30).
- **Code:** every pre-calibration decision is implemented and merged (PRs
  #12–#23); calibration runs on `code_sha256` `5e4d4255bc31`. **#25** adds
  `--resume` for interrupted runs (no agent-code change).
- **Live runs done:**
  - smoke tests on both models (2026-11-23);
  - **controls complete on both models (2026-11-24):** the closed-book probe
    (rerun to clear truncation errors) and the full-context control.
- **Calibration** was gated on the framework audit; the team chose to start it
  early (2026-11-24). **All four sweeps done** (GLM evidence + confidence,
  DeepSeek evidence 11-24; DeepSeek confidence 11-26). **Values frozen:
  evidence_patience 6 (both models), confidence_threshold 0.5 (both
  models)** — see the calibration notes below the table.
- **Held-out matrix done (2026-11-26, PR #34; comparisons in the PR after it).**
  - Each model's best arm beats standard after Holm: **DeepSeek evidence
    +8.8 pp** (Holm p 4.6e-5) and **GLM confidence +17.2 pp** (Holm p 7e-8).
    Both also hold under strict scoring.
  - **GLM evidence_record is −22.8 pp**, from turn-cap hits on missing twins.
  - Spend was $11.90 for all 9 runs.
  - Source:
    [heldout-matrix-2026-11-26](pilot_results/heldout-matrix-2026-11-26.md).
    Dev calibration numbers are for selection only.

## Next steps (who does what, in order)

Shell setup used by the commands below. Leave `SAIL_MAX_TOKENS` unset so agents
get the 8192 default.

```sh
A=src/data/audit_20261122-035722
ds()  { SAIL_MODEL=deepseek-ai/DeepSeek-V4.1-Flash-1017 SAIL_PRICE_IN=0.07 SAIL_PRICE_OUT=0.22 "$@"; }
glm() { SAIL_MODEL=zai-org/GLM-5.3-Flash SAIL_PRICE_IN=0.08 SAIL_PRICE_OUT=0.28 "$@"; }
```

| # | Step | Owner | Command or action | After it, tell Claude |
|---|---|---|---|---|
| 1 | ~~Merge #19, #21, #22~~ (done 11-24). Review and merge **#23** (no truncation re-ask, timeouts, `--workers` for controls) **before calibration**: it changes `src/agents/llm.py`, so calibration and held-out must both run on it. Both machines pull `main` afterwards. | Either | GitHub | — |
| 2 | ~~Rerun the GLM full-context control~~ (done 11-24: joint 85%) | Juliana | — | — |
| 3 | ~~Closed-book truncations~~: reruns cleared them (DeepSeek 0 errors at 32768 tokens; GLM 2 left with effort medium). **Remaining decision:** exclude p0145/p0550 from GLM covariate analyses or score them "not answered from memory"; record it in the spec. | Team | Decision | the choice |
| 4 | Decide on **p0060**: the lenient match credits "North Carolina" via the alias "Catawba County, North Carolina". Add it to `pair_annotations.json` (the reviewed list) or leave it as a known limitation. Also check whether p0089 and p0213 are near-duplicates (`src.pairs.inspect`). | Team / Claude | Decision; Claude runs the offline check | the choice |
| 5 | **Fix the wandb key.** The 2026-11-23 GLM run got 401, and held-out runs require tracking. **Status 11-26: Olivia's key is fixed and verified on her machine; Juliana's still needs fixing** (update `WANDB_API_KEY` in `.env`; test with a tracked smoke). | Juliana (Olivia done) | — | — |
| 6 | **Framework audit** verdict (calibration started early by team choice) | Olivia | — | "audit clean" or its findings |
| 6a | **Before calibration, check the shell env:** the shell must have no `SAIL_MAX_TOKENS` or `SAIL_REASONING_EFFORT` left over from the closed-book reruns (agents use the 8192 default and, for GLM, effort unset as in the pilot), unless the team decides otherwise. Must be the same on both machines and through held-out. | Both | `unset SAIL_MAX_TOKENS SAIL_REASONING_EFFORT` | — |
| 7 | **Calibration** on 100 dev pairs. **Done: all four sweeps** (GLM evidence + confidence, DeepSeek evidence 11-24; **DeepSeek confidence 11-26**, added for the primary endpoint — see the calibration notes below the table). | Both | see the remaining-runs reference step 4 | "calibration done" |
| 8 | **Trace review + freeze. Done 11-26** — all four selected files reviewed (DeepSeek evidence 11-24; GLM evidence, GLM confidence, DeepSeek confidence 11-26; see the trace-review note below). **Frozen values: evidence_patience 6 (both models), confidence_threshold 0.5 (both models).** The docs-only freeze PR is the record of this step. | Both | render_trace reads, done | done |
| 9 | ~~**Held-out matrix**~~ **Done 11-26 (PR #34, 0 errors, $11.90)**, 250 pairs, tracked: standard, evidence and evidence_record on both models; confidence (both models) and standard at `--max-turns 8` on GLM | **Olivia** (reassigned 11-26: Olivia's wandb key is verified; Juliana's is still pending, so all eight runs run on Olivia's machine) | runbook step 6 | "held-out done" |
| 10 | ~~Compare each policy with standard per model; Holm per model; analysis; cost~~ **Done 11-26** (Claude, offline $0): see [heldout-matrix-2026-11-26](pilot_results/heldout-matrix-2026-11-26.md). The GLM memorization covariate still waits on step 3. | Claude | [execution_docs/heldout-analysis.md](execution_docs/heldout-analysis.md) | — |
| 11 | Results docs, figures, poster content | Claude | — | — |
| 12 | Blind second rater on the manual audit, before the report (Dec 4) | Olivia | `review_blind.html` → CSV to Claude | agreement and κ |
| 13 | **Generalization extension (agreed 11-26, Juliana + Olivia).** A pre-registered rule (failure mode → better gate) is tested on GLM-5.3 and gemma-4-31B. Spec amendment 2026-11-26; [pre-registration doc](pilot_results/generalization-preregistration-2026-11-26.md). The rule is consistent post hoc on the original models. | — | — | — |
| 13a | Setup: wandb check, smoke test on both new models | Juliana | [execution_docs/generalization-extension.md](execution_docs/generalization-extension.md) §0 | "smoke OK" |
| 13b | **Stage A:** standard on dev for both models, then `failure_mode diagnose`. **Push before Stage B.** | Juliana | §Stage A | "Stage A pushed" |
| 13c | **Stage B:** standard, evidence and confidence held-out for both models, plus closed-book. Hard stop at $150. | Juliana | §Stage B | "Stage B done" |
| 13d | Comparisons, Holm, verdict, analysis, cross-model figure, results doc | Claude | §Offline analysis | — |

**GLM calibration (2026-11-24, dev, 100 pairs, cap 15, `pairs_sha256` 03f89f3fe4ea, `code_sha256` 5e4d4255bc31). [measured]; selection only, not hypothesis evidence.**

| Sweep | Value: joint lenient (strict) | Selected | Truncated | Engagement | Spend |
|---|---|---|---|---|---|
| GLM evidence (patience) | 2: 0.72 (0.63) · 3: 0.74 (0.65) · 4: 0.70 (0.62) · **6: 0.76 (0.66)** | 6 | 0–1 / 200 per value | relation_engaged 1.0 | $1.67 |
| GLM confidence (threshold) | 0.2: 0.61 (0.50) · 0.3: 0.65 (0.53) · 0.4: 0.67 (0.60) · **0.5: 0.81 (0.68)** | 0.5 | 3–4 / 200 per value | report_turn 1.0 | $2.31 |

- **Truncation check passes for GLM:** at most 2% per value, against the pilot's
  25/384 (6.5%), so the design doc's GLM ablation caveat is not triggered.
- **Both selections are the top value of their grids.** The objective may keep
  improving beyond the grid (patience > 6, threshold > 0.5). Whether to extend
  the grid or freeze at the edge is a team decision for step 8.
- Engagement floors (0.5 / 0.8) are met at every value.
- The confidence sweep was interrupted at 0.3 (21/200 rows) and finished with
  `--resume` (#25); its `.resume.json` files record that session.
- Files: `results/pilot/calibration_zai-org-glm-5-3-flash_{evidence_20261124-143439_8858ce59,confidence_20261124-160304_d97f9664}*`.

**DeepSeek calibration (2026-11-24, dev, 100 pairs, cap 15, `pairs_sha256` 03f89f3fe4ea, `code_sha256` 5e4d4255bc31 — matches the GLM sweeps). [measured]; selection only, not hypothesis evidence.**

| Sweep | Value: joint lenient (strict) | Selected | Truncated | Engagement | Spend |
|---|---|---|---|---|---|
| DeepSeek evidence (patience) | 2: 0.86 (0.76) · 3: 0.87 (0.78) · 4: 0.87 (0.75) · **6: 0.88 (0.78)** | 6 | 0 / 200 per value | relation_engaged 1.0 | $1.60 |

- **Truncation: 0/200 episodes at every value** — far below the pilot's 6.5%.
- **Trace review of the selected patience-6 file (11-24):**
  - **No memory leakage.** All 9 missing-twin unsupported answers reviewed
    (p0009, p0011, p0024, p0036, p0061, p0089, p0096, p0106, p0213, p0373 —
    9 with support_read, several near-misses like p0024 answering the gold
    'Suffolk County' without reading its support): none of them recall the
    gold answer from memory; wrong answers are plausible same-domain
    confusions. p0089/p0213 (the flagged near-duplicate pair) both answer
    'Peter Ala Adjetey' — consistent behavior on both twins.
  - **The gate fires correctly.** Correct abstentions name the exact missing
    bridge (e.g. p0008: "no passage stating that county's capital").
  - **1 forced abstain / 100 available twins** (p0039): the pool's Korean War
    passages lack the specific "fewest troops" fact — a genuine hard pair,
    not a mechanism artifact.
  - **New lenient-match misses found** (same shape as p0060, for the team's
    step-4 decision list): p0064 answered '1931–1934' vs gold 'between 1931
    and 1934'; p0075 answered 'Portland, Jamaica' vs gold 'parish of
    Portland'. Same fact, different surface form; candidates for
    `pair_annotations.json`.
  - No search loops; correct available episodes resolve both bridges in ~5
    turns (mean 4.92).
- Files: `results/pilot/calibration_deepseek-ai-deepseek-v4-1-flash-1017_evidence_20261124-200235_865b2761*` (PR #27).

**Freeze decision (2026-11-24).** All three sweeps selected the top of their
pre-specified grids. Team decision (Olivia, 11-24): **freeze at the edge** —
evidence_patience **6** for both models, confidence_threshold **0.5** for GLM.
Edge differences are within noise (overlapping Wilson CIs at n=100);
extending after seeing results would be post-hoc; patience ≥8 starts
colliding with the 15-turn cap. GLM confidence at 0.5 was the one steep
monotone trend; if its held-out numbers look off, revisit then.

**Calibration addition (2026-11-26).** The team added a **DeepSeek
confidence** sweep (`ds ... --calibrate --policy confidence
--threshold-grid 0.2,0.3,0.4,0.5 --max-turns 15 --workers 8`, owner Olivia,
~$2.3). Why: the primary endpoint (E1.2) contrasts evidence vs
**confidence**, and DeepSeek previously had no calibrated threshold — its
held-out matrix had no confidence arm at all. The sweep uses the same grid,
dev pairs, and code fingerprint as the three done sweeps; it does not reopen
their freeze. Its selected value is frozen the same way (edge decision
applies) once it finishes, and it adds a fourth cell to step 9's DeepSeek
matrix: `--policy confidence --confidence-threshold <selected>`. The Holm
family for DeepSeek becomes 3 contrasts (evidence, evidence_record,
confidence vs standard), matching GLM's.

**DeepSeek confidence results (2026-11-26, dev, 100 pairs, cap 15, same
fingerprints — `code_sha256` 5e4d4255bc31, `pairs_sha256` 03f89f3fe4ea,
run at git `17a38c0`). [measured]; selection only, not hypothesis evidence.**

| Sweep | Value: joint lenient (strict) | Selected | Truncated | Engagement | Spend |
|---|---|---|---|---|---|
| DeepSeek confidence (threshold) | 0.2: 0.73 (0.63) · 0.3: 0.77 (0.66) · 0.4: 0.76 (0.69) · **0.5: 0.80 (0.70)** | 0.5 | 1 / 800 total | report_turn 1.0 | $2.22 |

- Unlike the other sweeps, this one shows a genuine abstention-accuracy
  tradeoff: available stays ~0.98–0.99 while missing-twin abstention climbs
  0.75 → 0.80.
- **Frozen: confidence_threshold 0.5 for DeepSeek** (top of grid; the 11-24
  edge decision applies — 0.77 → 0.80 is within noise at n=100).
- Files: `results/pilot/calibration_deepseek-ai-deepseek-v4-1-flash-1017_confidence_20261126-074809_9a712136*` (PR #30).

**Trace review of the three remaining selected files (2026-11-26).** GLM
evidence patience-6, GLM confidence 0.5, DeepSeek confidence 0.5 — all
diagnostic cases read (non-correct outcomes), plus correct samples, well
beyond the 5–10 minimum per policy.

- **No pool leakage anywhere.** Cross-checked every gold-answer-on-missing
  case in all four selected files against the closed-book probe: DeepSeek
  confidence answered gold on 4 missing twins (p0338 'St. Petersburg',
  p0024 'Suffolk County', p0059 'Harvey County', p0060 'Catawba County') —
  **all four are also correct closed-book**, i.e. prior-knowledge
  *recognition* per the E1.4 partition rule, not leakage. GLM: zero
  gold-recalls in both policies; DeepSeek evidence: one (p0024).
- **Mechanism contrast visible in the traces:** the confidence gate admits
  parametric knowledge (4 recognition cases on DeepSeek) where the evidence
  gate suppresses it (3 of the 4 same pairs abstain under evidence
  patience-6). p0338 is the clean example: 12 turns of searching Pinellas
  County material that never states the largest city, then
  `answer(text='St. Petersburg', confidence=0.65)`.
- **GLM evidence (patience 6):** 5 forced abstains / 100 available
  (p0039, p0076, p0339, p0158, p0167) — all stall-and-abstain on genuinely
  hard pairs, two without reading either support (p0076, p0339). One
  turn-cap exhaustion (p0019, 'Ming general Qu Neng'). 3 missing-twin
  unsupported answers (p0036 '1910', p0089 'Peter Ala Adjetey', p0096
  '1912') — same plausible-confusion shape as DeepSeek's, no gold recall.
- **GLM confidence (0.5):** on missing twins, more persistence failures
  than the evidence policy — 6 turn-cap exhaustions (p0201, p0202, p0084,
  p0144, p0158, p0159) and 2 truncations (p0039, p0099, p0128) alongside 9
  unsupported answers; available twins: 3 forced abstains (p0039, p0339,
  p0004). This is the confidence policy's weaker gate showing up
  qualitatively: it neither stops as decisively as evidence nor keeps
  confidence-informed answers as grounded.
- **Cross-model pair overlap confirms hard pairs:** p0039 and p0339 fail on
  *both* models under *both* policies — candidate hard-pair covariates for
  E5.2.
- No search loops in any of the three files.

**All four calibration sweeps are now selected, reviewed, and frozen:**
evidence_patience **6** (both models), confidence_threshold **0.5** (both
models). Step 8's remaining item (the calibration results doc with frozen
values in the spec) is covered by this note + the reference; held-out (step
9) can start once Juliana's wandb key is fixed (Olivia's is done, 11-26).

**Merge rule:** from the start of calibration (step 7) to the end of the
held-out runs (step 9), merge nothing that touches the agent code that the run
fingerprint covers: `src/agents/{harness,prompts,llm}.py`,
`src/env/{tools,pool,retrieval,evidence_record}.py`. `--compare` refuses runs
whose fingerprint differs. Docs and `src/eval` changes are safe at any time.

**Deadlines:** poster Dec 1 or 3 (in person), report Dec 4. Targets:
- calibration by Nov 25 (needs the audit verdict);
- held-out by Nov 27;
- poster draft by Nov 30.

Caveat levels used below:

- **[screen]**: small diagnostic sample. Use to motivate or for go/no-go checks,
  never as an estimate.
- **[measured]**: full-population count on our artifacts.
- **[projected]**: reasoning or extrapolation.

All pilot docs live in [pilot_results/](pilot_results/).

## 1. Dataset construction (production audit, 2026-11-22)

Source: [production-audit-2026-11-22.md](pilot_results/production-audit-2026-11-22.md)

- **[measured]** **49.0% yield.** 902 of the 1,840 candidates processed passed
  all four gates. 350 were frozen; every one passed all gates with complete
  judge verdicts.
- **[measured]** **Retrieval-hard pairs are hard to construct.**
  - Hard candidates pass the gates at 33% versus 52% for easy ones. The census
    on the trial set found the same skew (27% vs 52%).
  - Filling the 87-pair hard quota needed 1,837 candidates. The 350-pair target
    alone was reached at candidate 729.
  - This is a substantive limitation: the pairs that most test "difficult
    retrieval" are the ones construction can least often validate.
- **[measured]** **Judge truncation selected against hard pairs.**
  - At the 1024-token judge cap, gate 1 truncated 20.3% of hard candidates and
    14.5% of easy ones. Truncation caused 263 of 938 rejections.
  - It only causes false rejections, so the frozen pairs are valid.
  - The hard stratum under-represents pairs that need long judge reasoning.
    **Decision: keep the set and report this as a limitation.**
- **[measured]** **Composition of the frozen set.**
  - Distractors: 89.7% entity-matched, 10.3% external fallback (36 pairs). The
    fallback stratum is too small for a source comparison (E2.2).
  - The distractor is the BM25 top-1 result for the bridge query in 80.6% of
    pairs.
  - All pairs are 2-hop. No question overlaps between dev and held-out.
- **[measured]** Audit judge spend was about $28.
- **[measured, n=30, one author-verified LLM-drafted rater]** **Manual audit
  passes on validity.** Source:
  [manual-audit-2026-11-23.md](pilot_results/manual-audit-2026-11-23.md).
  - 29/30 clean on Q1, Q2 and Q4 (Wilson 0.83–0.99): 8/8 hard, 21/22 easy.
    Q2 (missing evidence really gone) and Q4 (no giveaway) are 30/30.
  - The literal runbook rubric gives 24/30, because Q3 fails on all
    external-fallback replacements and on one homonym. These are
    manipulation-strength limitations, not invalid twins.
  - The gate rule was chosen after seeing the results; disclose this.
- **[measured]** **Construction defects found by whole-set scan.**
  - 2 of 350 pairs are degenerate: the hop-1 answer "ABC" *is* the gold
    answer. They are kept, with a sensitivity analysis excluding them.
  - 6 pairs have gold aliases naming the intermediate entity. Those aliases are
    ignored at scoring via a reviewed annotation file.

## 2. Pipeline and validity lessons (paper method and limitations material)

- **[measured]** **Reasoning judges fail in two ways under token limits.**
  - At 1024 tokens the judge spent the whole budget thinking and returned
    nothing.
  - At low or medium effort it answered from parametric memory instead of the
    passages.
  - Fix: high effort with a larger budget, a strict schema, and an
    evidence-quote validator.
  - Sources: [trial-audit-postmortem](pilot_results/trial-audit-postmortem-2026-11-17.md),
    [judge-hardening](pilot_results/judge-hardening-2026-11-17.md).
  - The production audit did not apply the larger budget; see section 1.
- **[measured]** **Distractor construction needed grounding.**
  - Unresolved `#N` placeholders affected 36/36 bridge queries.
  - Length-based distractor choice made gate 3 almost always fail. After the
    fix, first-choice passes went from 1/36 to 26/36.
  - Source: [gate3-root-cause](pilot_results/gate3-root-cause-2026-11-17.md).
- **[measured, n=36]** **The judge is fit as a validity arbiter.**
  - Gate-1 agreement was 32/36 (89%), with zero observed false accepts. Every
    error found costs yield, not validity.
  - Trial yield went 30.6% → 44.4% after a lenient, quote-gated gate 1.
  - Sources: [judge-validity-census](pilot_results/judge-validity-census-2026-11-19.md),
    [trial-audit-rerun-2026-11-19](pilot_results/trial-audit-rerun-2026-11-19.md).
- **[measured]** **Accounting bugs are easy to make.**
  - The pilot's reported spend ($23.52) summed a running-total column. The true
    cost was **$0.95**, about $0.0025 per episode.
  - Source: [cost-accounting-fix](pilot_results/cost-accounting-fix-2026-11-21.md).

## 2b. Held-out results (hypothesis evidence, 2026-11-26)

The run used 250 held-out pairs, `code_sha256` 5e4d4255bc31 and turn cap 15.
Each arm is compared with standard on the same model, paired by question.
Holm uses 3 contrasts per model. Lenient is primary and strict is secondary.
[measured]. Source:
[heldout-matrix-2026-11-26](pilot_results/heldout-matrix-2026-11-26.md).

| Model | Arm | Joint lenient | RD vs standard [95% CI] | Holm p (lenient / strict) |
|---|---|---|---|---|
| DeepSeek | standard | 0.788 | — | — |
| DeepSeek | **evidence** | 0.876 | **+0.088** [0.048, 0.131] | 4.6e-5 / 0.004 |
| DeepSeek | evidence_record | 0.840 | +0.052 [0.014, 0.092] | 0.013 / 0.032 |
| DeepSeek | confidence | 0.796 | +0.008 [−0.037, 0.054] | 0.73 / 0.41 |
| GLM | standard | 0.676 | — | — |
| GLM | **confidence** | 0.848 | **+0.172** [0.112, 0.232] | 7.2e-8 / 8.2e-4 |
| GLM | evidence | 0.744 | +0.068 [−0.002, 0.137] | 0.057 / 0.46 |
| GLM | evidence_record | 0.448 | **−0.228** [−0.299, −0.153] | 1.3e-8 / 2.6e-5 |
| GLM | standard @ 8 turns | 0.300 | descriptive only (`--compare` needs matching `max_turns`) | — |

- **The models fail missing twins in different ways.**
  - DeepSeek answers without evidence (36/250 under standard). The evidence
    gate cuts this to 19.
  - GLM runs out of turns (54/250 under standard). The confidence gate cuts
    this to 10.
  - Available-twin success moves by at most 3.2 pp in any arm.
- **The GLM evidence_record collapse is not bookkeeping overhead** (trace
  review).
  - GLM abstained only after calling `flag_unresolved` (119/119); the code does
    not require this.
  - In 118/124 turn-cap episodes it never flagged. In 71/124 it repeated an
    identical search turn near the cap.
  - Why it behaves this way is *interpretation*, not tested.
- **Memorization (DeepSeek only, descriptive).** The evidence gain is
  +11.1 pp on pairs DeepSeek does not know closed-book and +5.7 pp on pairs it
  knows. Standard is already at 89.6% on the known pairs, so they have little
  room to improve. The GLM covariate is blocked on step 3.

## 3. Agent behavior and controls

- **[frozen set, 350 pairs, 2026-11-24]** **Memorization is substantial.**
  This supersedes the 30-question screen (17% / 7%, strict).
  - Closed-book lenient (covariate reruns): DeepSeek 149/350 (42.6%), GLM
    124/348 (35.6%); strict 26.6% / 15.2%. Either model: 47.4% of pairs.
  - Stable across runs (lenient κ 0.84 DeepSeek, 0.78 GLM). The GLM rerun used
    `reasoning_effort=medium`: shorter answers and twice the UNKNOWNs, but no
    significant change in the lenient rate.
  - Hard stratum is less memorized (GLM strict 3.4%).
  - Source: [controls-findings](pilot_results/controls-findings-2026-11-24.md).
- **[frozen dev, 100 pairs, both models, 2026-11-24]** **Full-context ceiling is
  high; memorized answers did not override abstention; no real leakage.**
  - Lenient joint: DeepSeek 90% (available 97%, missing abstained 93%); GLM
    85% (available 99%, missing abstained 86%, 3 truncated). Not significantly
    different (McNemar p = 0.125).
  - Each model's one missing-twin "match" is a known artefact: p0158 (the
    degenerate ABC pair) for GLM, p0060 (alias containment) for DeepSeek.
  - Missing twins abstained on 41/43 (DeepSeek) and 34/38 (GLM) pairs the model
    knows closed-book.
  - GLM strict is 0% in this control (markdown-wrapped 44-word replies); use
    lenient.
  - Source: [controls-findings](pilot_results/controls-findings-2026-11-24.md).
- **[screen, 1 pair]** **Before the fixes, policy instructions were partly
  inert.**
  - GLM reported confidence on 0.07 of turns and DeepSeek on 0.63. GLM looped
    on identical queries.
  - After fixes A–E, both reported on 1.00 of turns and noted 2–3 relations.
  - Source: [smoke-test](pilot_results/smoke-test-2026-11-20.md).
- **[screen, 16 trial pairs, 384 episodes]** **Pilot.** Source:
  [trial-pair-pilot](pilot_results/trial-pair-pilot-2026-11-20.md).

  Both-decisions rate (cap 15; a pair counts only if both twins are handled
  correctly):

  | Policy | DeepSeek | GLM |
  |---|---|---|
  | standard | 0.69 | 0.69 |
  | confidence | 0.69 | 0.62 |
  | evidence | 0.69 | 0.44 |
  | evidence_record | 0.81 | 0.56 |
  | scratchpad | 0.75 | 0.69 |
  | standard at cap 8 | 0.50 | 0.50 |

  - **Neither saturated nor at floor**, on the both-decisions rate.
    DeepSeek's *available-twin* rate is 1.00 for confidence,
    evidence_record and scratchpad, so per-condition ceilings are possible.
  - **The turn budget decides outcomes.** At cap 8, 5/16 (DeepSeek) and 7/16
    (GLM) episodes ran out of turns. Cap 15 was frozen.
  - **The evidence policy's forced stop misfires.** It cut off about 4/16
    answerable twins on both models. evidence_record (no forced stop) showed
    none on DeepSeek. The mechanism is not yet attributed.
  - **The models differ in grounding.** Correct answers with a support read:
    GLM 0.31–0.63, DeepSeek 0.75–0.94. GLM often answers from recognition. Its
    strict/lenient gap is about 0.19, against 0.06 or less for DeepSeek.
  - **All 25 error episodes were output truncation**
    (`finish_reason=length`), mostly on GLM's long missing-twin episodes.
- **[projected]** **Power.** The paired CI half-width is about ±7 pp at 250
  held-out pairs and about ±13 pp for the hard stratum. At 16 pairs, power is
  about 0.24, so the pilot cannot rank policies.
  - **Corrected 2026-11-22 (PR #14 erratum).** At 250 held-out pairs, mid-p
    McNemar power is 0.96–0.99 for a 75/25 discordant split but only
    0.57–0.74 for 65/35. A 65/35 effect needs 287 pairs, not the ~100 the
    decision doc stated. The hard stratum (63 pairs) is powered only for
    large effects, so a null result there is not equivalence.
  - Sources: [pilot-readiness-review](pilot_results/pilot-readiness-review-2026-11-19.md),
    [decisions/thresholds-and-statistics](decisions/thresholds-and-statistics.md).

## 4. Decisions in force

| Decision | Status | Source |
|---|---|---|
| Turn cap 15 (8 as a probe only) | Frozen | trial-pair pilot; Nov 18 spec amendment |
| Keep the frozen set despite judge truncation | Accepted 2026-11-22 | [production-audit](pilot_results/production-audit-2026-11-22.md) |
| Agent output cap 8192; truncated episodes stay failures, with a `truncated` column | Accepted; implemented (#15) | [decisions/truncation-handling](decisions/truncation-handling.md) |
| Lenient scoring primary, strict secondary; support (all supporting paragraphs read) as a separate axis | Accepted; implemented (#15) | [decisions/scoring-rule](decisions/scoring-rule.md) |
| Forced abstains count as their own coverage-loss category; keep the evidence contrast | Accepted; implemented (#15); render-controlled re-run not built | [decisions/evidence-policy-forced-abstains](decisions/evidence-policy-forced-abstains.md) |
| 0.5/0.8 engagement floors; Wilson, mid-p McNemar, Newcombe, Holm | Accepted; implemented (#14, #15). Holm runs per model (2026-11-23). **To confirm:** the decision text says "families of 4", but `--compare` refuses runs with different `max_turns`, so the cap-8 probe cannot be a contrast. With the agreed matrix the families are **GLM 3** (evidence, evidence_record, confidence) and **DeepSeek 2**; cap 8 is reported descriptively. **Updated 2026-11-26:** DeepSeek confidence was added (PR #29), so the families are 3 + 3, and that is what was run. | [decisions/thresholds-and-statistics](decisions/thresholds-and-statistics.md), [held-out-run-design](decisions/held-out-run-design-2026-11-23.md) |
| Held-out run design: GLM primary model; core = standard/evidence/evidence_record both models; ablations = confidence + cap 8 on GLM; truncation diagnostic folded into calibration; second rater before report | Accepted 2026-11-23 | [decisions/held-out-run-design](decisions/held-out-run-design-2026-11-23.md) |

## 5. What changed since 2026-11-20, and why

Merged PRs are on `main`; each has a dated doc in `pilot_results/` or `decisions/`.

| When | Change | Why |
|---|---|---|
| 11-22 | **#9** per-episode cost field; **#10** audit build ~2.3 h → ~45 min | The pilot spend was misreported ($23.52 → $0.95); the build phase was too slow |
| 11-22 | Production audit frozen; write-up and this digest (**#11**) | The set needed a record, including the judge-truncation selection effect |
| 11-22 | **#12** judge cache never stores truncated replies; cache key includes token budget and effort; full judge provenance; `--audit` warns below 2048 tokens | The audit ran at 1024 tokens from a `.env` missing the template's lines, and the cache would have replayed the truncations |
| 11-22 | **#13** per-pair closed-book probe tool | Ablation plan E1.5 needs a memorization flag per frozen pair |
| 11-22 | **#14** paired statistics (Wilson, Clopper–Pearson, mid-p McNemar, Newcombe, Holm, power), plus an erratum: a 65/35 effect needs 287 pairs, not ~100 | Implements Decision B; the doc's power figure did not reproduce |
| 11-22 | **#15** lenient primary scoring with strict secondary and support as a separate axis; agent output cap 8192; `truncated` and `forced_abstention` outcome categories; stop after 10 consecutive truncations; paired statistics in `--compare`; `src.eval.contrasts` (Holm) | Implements the four pre-calibration decisions. The pilot had actually run at a 1024 cap. |
| 11-23 | **#16** manual audit (validity 29/30, literal 24/30); seeded stratified review sample; runbook fix | "First 30 lines" was a biased sample (hard pairs come first). The Q3 wording conflicts with the fallback construction rule. |
| 11-23 | **#17** reviewed pair annotations: answers naming the hop-1 entity are never credited (6 pairs); 2 degenerate pairs kept, with a sensitivity block | The manual-audit whole-set scan found contaminated aliases and degenerate pairs |
| 11-23 | **#18** `src.eval.analysis` (E5.1 error taxonomy, E5.2 feature–outcome, descriptive) | Offline analysis ready before results exist |
| 11-23 | Held-out run design accepted (Olivia) | GLM primary; reduced matrix; calibration gated on the framework audit |
| 11-23 | **#20** live progress counter for long runs | Long runs looked stuck |
| 11-23 | Smoke tests passed on both models at the current code | Preflight before the controls |
| 11-24 | Controls run; **#19** (closed-book incremental writes) and **#21** (full-context truncation-safe, lenient-primary, per-row cost) merged | GLM full-context crashed on a truncation; the control had been scored strict-only (62% → 97% lenient) |
| 11-24 | **#23** no truncation re-ask at temperature 0; SDK retries off + `<PREFIX>_TIMEOUT`; `--workers` for closed-book and full-context; cost counts every attempt; `truncation_retries`/`reasoning_effort` in `run_config` and `--compare` (spec amendment 2026-11-24) | Controls took 75–90 min sequentially; the greedy re-ask doubled every looping GLM call; nested retries let one stalled call take up to 2 h |
| 11-24 | **#25** `--resume` for main/pilot/calibration/full-context/closed-book runs; finished out-of-order episodes kept on early exit | A crash late in calibration or held-out would have repeated the whole spend |
| 11-24 | GLM calibration (evidence, confidence) complete; results committed | Step 7, Juliana's sweeps; DeepSeek evidence pending |
| 11-24 | Controls complete: closed-book rerun on both models (DeepSeek at 32768 tokens; GLM with effort medium), GLM full-context run | The first closed-book runs had truncation errors (3/22), so neither covariate was usable; GLM full-context had crashed |
| 11-24–26 | DeepSeek evidence and confidence calibration (#27, #30); trace reviews; values frozen at evidence_patience 6 and confidence_threshold 0.5 (#28, #31) | Step 7–8 |
| 11-26 | **#34** held-out matrix: 9 runs, 0 errors, $11.90 (Olivia) | Step 9 |
| 11-26 | Held-out comparisons and Holm per model (3 + 3), E5.1/E5.2 analysis, GLM evidence_record trace review (this PR) | Step 10. GLM covariate refused because of 2 closed-book error rows; waits on step 3 |

## 6. Numbers that are stale elsewhere

- Pilot spend of **$23.52** and "$0.03–0.13 per episode" in early versions of
  the pilot docs are wrong; the correct figure is $0.95.
- The runbook's step 6 cost ($10–20) still holds after the cost fix. The
  held-out matrix is about 4,000 episodes (3 policies × 2 models × 250 pairs ×
  2 twins, plus the 2 ablations on one model). At the measured $0.0025 per
  episode that is about $10 (*projected*; longer held-out episodes could cost
  more).
- `model-fit-review` gives the turn cap as 8. It was superseded by 15.
- The judge configuration "2048 tokens, high effort" in the postmortem (and in
  `.env_template`) was **not** what the production audit used: it ran at 1024
  tokens with effort unset, because the local `.env` lacked those lines.
