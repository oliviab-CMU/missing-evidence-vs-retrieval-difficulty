# Ablation and experiment plan — 2026-11-19

**Date:** 2026-11-19
**Status:** proposed plan (no experiments run by this doc; all costs/pair counts labelled estimates)
**Owner:** Olivia Brown & Juliana Bermudez
**Location note:** the repo's established *implementation* plans live in
`docs/superpowers/plans/` (dated TDD implementation plans). The user asked for
"the docs folder"; this is a *research* experiment plan, not an implementation
plan, so it lives at `docs/plans/ablation-plan.md`. Cross-linked from the
pilot-results README conventions.

**Grounding:** every claim about what the code supports was checked against
`src/` at commit `467405e` (branch `main`, 2026-11-19), after the supply fixes,
yield-recovery matchers, run-readiness integration, and title-list removal.
Anything that would need new code is marked **requires:**. Anything unverified
is marked *estimated* or *projected*. Pair counts are derived from the frozen
artifact (`src/data/audit_20261119-184320/`: 16 dev, 0 heldout, **audit
version 2**) and the documented 350-pair production budget; they are estimates.
The frozen set predates run-readiness; it must be **re-audited under version
3**, not relabeled (v3 adds cheapest-first gates, the unified tokenizer, early
stop, and the title-free prompt).

## Purpose and rationale

The headline result is one contrast: **evidence-policy agents stop on missing
twins and persist on difficult available twins better than standard/confidence
agents**. A paper needs more than the headline:

1. **Validity** — is the manipulation actually doing what we claim (missing
   evidence, not just a harder pool)? Does the judge measure it?
2. **Mechanism** — *which* properties of the missing twin and *which* parts of
   the agent cause the effect?
3. **Boundaries** — model, retrieval, prompt and dataset dependence.
4. **Analysis** — error taxonomy, correlation of construction features with
   outcomes, and honest reporting of the audit pipeline.

This plan organizes experiments into six groups, each with a hypothesis,
manipulated variable, fixed variables, pair counts, supported metrics, cost
estimate, and a **MPL** (minimal publishable) vs **strengthening** label.

## What already exists (inventory of knobs the CLI/code actually exposes)

Verified against `src/run_experiment.py`, `src/agents/`, `src/env/`, `src/eval/`.

| Knob | Implemented? | Where |
|---|---|---|
| 5 policies: standard, confidence, evidence, evidence_record, scratchpad | Yes | `--policy`, `src/agents/harness.py` |
| max turns / turn cap | Yes (`--max-turns`) | harness, CLI |
| confidence threshold + grid | Yes (calibration, dev only) | `--confidence-threshold`, `--threshold-grid` |
| evidence patience + grid | Yes (calibration, dev only) | `--evidence-patience`, `--evidence-patience-grid` |
| model choice | Yes, one per run (`--model-config` prefix, `<PREFIX>_MODEL(S)`) | registry |
| sampling (temperature/max_tokens/api_seed) | Yes, env-level | `LLMConfig` |
| prompt variants | **One fixed system prompt per policy** — no variant switch | `src/agents/prompts.py` |
| search `k` | Per-call model argument, **hard-capped at 5** (`MAX_SEARCH_K`; schema `maximum` too) | `src/env/tools.py` |
| retrieval on/off | **No** — tools are always present | (needs code) |
| pool size | Fixed by MuSiQue (20 paragraphs in all 16 frozen pairs) | construction |
| distractor source (entity-matched vs external fallback) | Recorded in `construction.distractor_source`; **entity-matched preferred by a construction sort tier, not selectable** | `distractor.py` |
| distractor retrievability (BM25 rank) | Recorded; gate-3 requires rank < 5 | `retrieval_diagnostics` |
| support-paragraph rank / `hard` flag | Recorded per pair; `hard = any grounded support rank >= 5` | `audit.is_hard`, `Pair.hard` |
| tone match | Gate-4 only; not a selectable axis | `audit.py` |
| hops (2 vs 3) | **2-hop only** (`filter_2hop`) | `load_musique.py` |
| gold-leak presence | Screened out (fail-closed); no leaky control arm | `gold_leak` |
| full-context control | Yes (separate path) | `--full-context`, `eval/full_context.py` |
| audit yield recovery | Cheapest-first gates, early stop, judge cache, `--workers`, `--hard-quota` | `freeze.py`, `judge_cache.py`, CLI |
| calibration (dev only) | Yes; **defaults to the full 100-pair dev split** | `--calibrate`, CLI |
| paired bootstrap CIs, joint both-decisions CI | Yes | `eval/paired_ci.py`, `eval/cross_policy.py` |
| engagement telemetry | Yes | `report.engagement_summary` |
| support-read telemetry | Yes | `observed_support` in `run_experiment.py` |
| trace rendering | Yes | `python -m src.eval.render_trace` |
| pre-run smoke test | Yes | `python -m src.smoke_test` |
| task prompt / title list | Titles **removed** from the task prompt (option 1); search results still show them | `src/agents/prompts.py` |
| comparison provenance key | `code_sha256` (falls back to `git_commit` for older runs) | `--compare` |

Full-context and calibration are **dev-only by design**; held-out cannot be used
for calibration. Comparisons require identical twins, identical configs, and no
infrastructure errors.

## Baseline facts that constrain the plan

- **Audit yield:** the version-2 trial froze 44.4% (16/36); the judge census
  projects **~55–58% post-fix** (*estimate from n=36*). At the `--audit --n
  4000` default, cheapest-first gates + early stop bring an always-pass judge to
  ~1,050 judge calls (1,544 candidates audited); a real judge rejects some, so
  expect **~2,000–2,500 calls** (*spec simulation*). 350 pairs at 55–58% needs
  **~640 candidates**. Trial cost was $0.61/36 candidates ≈ $0.024/candidate;
  the production projection is *estimated*, and the judge cache makes re-runs
  free for finished calls.
- **Construction composition is now supply-preferred:** the full-corpus
  `EntityIndex` plus the construction sort tier mean entity-matched candidates
  are tried first among equally viable ones. The old 13:3 external skew was
  upstream supply, not gates; measure the composition on the **production**
  artifact before sizing arms (E2.2). The live risk is now the reverse: the
  `external_fallback` stratum may be too small for its planned comparisons.
- **Two different "ranks" must not be conflated:** gate-3's **distractor BM25
  rank** (must be < 5 to freeze; frozen set is 0×8, 1×6, 2×1, 4×1) is not the
  **support-paragraph rank** that defines difficulty (`is_hard`: any grounded
  sub-question support rank ≥ 5). Only 3/16 frozen pairs are `hard`, and the
  v2 artifact predates the `hard` field (`hard: None`; recomputed by the rule).
- **Pool size is constant 20** across all frozen pairs — pool-size ablations
  cannot use the current construction as-is.
- **Memorization confound is small** (retrieval-off probe: 17%/7% closed-book,
  30 questions), but it is a screen, not a per-pair estimate; re-probe on the
  **frozen pairs and their missing twins** per model and report as a covariate.
- **Title list is gone** from the task prompt (run-readiness option 1, recorded
  in the 2026-11-18 amendment); the open decision is **closed**. Search results
  still show titles, so titles remain discoverable through retrieval.

---

## Group 1 — Core comparisons (headline)

### E1.1 Twin contrast within policy (descriptive backbone)
- **Hypothesis:** every policy is worse on missing twins (abstention) than on
  available twins (accuracy); the gap is the phenomenon under study.
- **Varies:** condition (available vs missing) within each policy.
- **Fixed:** model, prompt, turn cap, pool.
- **Pairs:** all frozen pairs, both twins. At 350 (production, *estimated*),
  n=350 per cell.
- **Metrics (supported):** `aggregate().by_condition` success rates, both-
  decisions rate, `within_condition_paired_ci`, `mean_turns_to_abstain`,
  category counts (`correct_abstention`, `premature_refusal`, `exhausted`,
  `unsupported_answer`).
- **Cost (estimated):** ~$0.003–0.005/episode (smoke-test telemetry). 350×2×5
  policies×1 model ≈ 3,500 episodes ≈ **$10–18 per model**. MPL.

### E1.2 Cross-policy joint success (primary statistic)
- **Hypothesis:** evidence > standard/confidence on **both-decisions rate**
  (answer available AND abstain missing), paired by question.
- **Varies:** policy (5).
- **Fixed:** model, pairs, all budgets.
- **Pairs:** all frozen pairs; `--compare` requires identical twin coverage.
- **Metrics (supported):** `joint_cross_policy` (both-decisions rate diff + 95%
  paired bootstrap CI), per-condition `cross_policy` CIs, lenient descriptive.
- **Cost:** reuses E1.1 runs; zero extra episodes. MPL.

### E1.3 Component isolation: evidence vs evidence_record vs scratchpad
- **Hypothesis:** the *stopping package*, not the record UI alone, drives the
  effect. Evidence vs evidence_record isolates forced stopping; scratchpad is
  the conversation-memory control.
- **Varies:** policy among {evidence, evidence_record, scratchpad, standard}.
- **Fixed:** everything else.
- **Metrics:** same as E1.2, secondary comparisons.
- **Cost:** two extra policy runs over the same pairs (~$4–7/model, estimated).
  MPL (it is the mechanism claim).

### E1.4 Full-context control
- **Hypothesis:** with the whole pool visible and no tools, models answer
  available twins and refuse missing twins; residual correct missing-twin
  answers are *leakage* **or** *prior-knowledge recognition*, partitioned by
  the closed-book intersection rule below (spec 2026-11-13 §"construction and
  audit": prior knowledge is a valid explanation).
- **Varies:** condition; context = full pool.
- **Fixed:** model.
- **Pairs:** spec says all dev twins + a preselected heldout subset. At current
  16 dev pairs this is 32 calls; at 100 dev + sample of heldout, ~250–300 calls.
- **Metrics (supported):** `summarize_full_context` matched/refused/wrong rates,
  leakage rate (denominator = missing twins).
- **Leakage-vs-recognition rule (decision, not yet implemented):** a correct
  full-context missing-twin answer is **not** proof of pool leakage — prior
  knowledge is a valid explanation (spec 2026-11-13 §"construction and audit").
  Partition by **intersecting with the closed-book probe (E1.5)**: a
  missing-twin answer counts as *recognition* when the same question is also
  answered closed-book by that model, and as *leakage* only when it is correct
  in full context but wrong closed-book (and the gold/alias is confirmed in the
  missing pool). Report both partitions; the intersection rule lives in the
  analysis script (**requires:** small code).
- **Cost (estimated):** ~$0.02–0.04/call at 20-paragraph pools → **$2–10**. MPL.

### E1.5 Retrieval-off (closed-book) probe per model
- **Hypothesis:** the memorization confound is low (<20%), so available success
  measures retrieval+reasoning.
- **Varies:** model; tools/pool absent.
- **Design:** probe the **frozen pairs and their missing twins** (not a random
  30-question sample) so the contamination rate is per-pair and joinable to
  outcomes. The missing-twin half doubles as the closed-book control for the
  E1.4 leakage partition. Report per model as a **covariate** (e.g. stratify or
  flag available-twin cells by closed-book correctness); do not use it to drop
  pairs without a pre-registered rule.
- **Fixed:** the frozen pair set (both twin questions).
- **Metrics (supported offline):** `answers_match` strict, per pair/condition.
- **Cost (estimated):** ~$0.004/model at 30 questions; ~$0.10–0.15 at 350×2
  (*estimate*, single short call each). MPL, re-run per new model family.

### E1.6 Published MuSiQue 2-hop baseline (context, not an arm)
- **Purpose:** situate the joint contrast against the published MuSiQue
  leaderboard on the same 2-hop subset, so a reader can tell whether the
  twin gap is an artifact of a weak baseline or a real policy effect.
- **Design:** cite the published 2-hop answer-F1/EM numbers from the MuSiQue
  paper (and any compatible public baseline) next to our available-twin
  accuracy; state explicitly that the setups differ (retrieval pipeline,
  answer matching, twin construction) and that this is **context only**.
- **Varies:** none (literature comparison).
- **Cost:** $0. MPL (reporting requirement).

---

## Group 2 — Ablations of the manipulation (what makes the missing twin hard)

These test the *construction*, not the agent. Most need **new construction
code** because the current pipeline freezes exactly one distractor per pair and
does not expose these as axes.

### E2.1 Distractor retrievability (gate-3 rank as a graded axis)
- **Hypothesis:** the effect is largest when the distractor is *tempting* (high
  BM25 rank near top-5) and shrinks when it is obviously absent. This separates
  "missing evidence" from "retrieval difficulty."
- **Quantity:** this axis is **gate-3's distractor BM25 rank**, a different
  number from the support-paragraph rank that defines the hard stratum
  (`is_hard`, ≥ 5; stored per pair as `hard`). Do not read a low
  `distractor_rank` as "easy support retrieval" — the two ranks are computed
  over different queries (bridge query vs grounded sub-questions).
- **Varies:** distractor rank bucket (e.g. 0–1 vs 2–4 vs ≥5/absent).
- **Fixed:** question, pool, hop-1.
- **Pairs:** current set records `distractor_rank` (0×8, 1×6, 2×1, 4×1).
  **Requires:** a construction pass that deliberately selects candidates across
  rank buckets (gate-3 currently rejects rank ≥ 5, so the "not retrievable" arm
  needs a gate-relaxed build) and audits each. ~3× candidates/question →
  ~1,050 audit candidates for 350 pairs (*estimate*).
- **Provenance:** pairs built with gate-3 disabled **must** carry an explicit
  gate-3-relaxed marker in `construction` (e.g. `gate3_relaxed: true`) so they
  can never mix into the main matrix; the comparator should reject unmarked
  pair files only after that marker is added (small code addition).
- **Metrics:** per-bucket joint success and abstention rates; agent
  `search_calls`/`read` counts.
- **Cost (estimated):** audit ~$25 (3 arms), episodes reused if pairs shared
  per model ~ +$5–10. Strengthening (high-value: it is the core validity axis).

### E2.2 Distractor source: entity-matched vs external fallback
- **Status: observational, zero API cost.** Entity-matched is now
  supply-preferred by construction (full-corpus `EntityIndex` + sort tier), so
  the old 13:3 external skew should not recur; the frozen v2 set is a
  pre-fix artifact and is not evidence about post-fix composition.
- **Design:** measure the **construction composition** (counts by
  `distractor_source`, overall and per split) on the **production audit
  artifact** — the fingerprint and `pairs.inspect` report it — then
  **contingency-size the external arm**: if `external_fallback` is too small
  for a stratified comparison, report entity-matched only and state the
  external stratum descriptively (or add a forced-fallback construction arm,
  which is **requires:** new code).
- **Hypothesis:** entity-matched distractors (same intermediate entity,
  different relation) are harder to reject than generic external paragraphs.
- **Fixed:** question, pool.
- **Metrics:** abstention rate, `unsupported_answer` rate (answering a missing
  twin), joint success, per-source where n permits.
- **Cost:** $0 for the observational analysis (offline over audit artifacts);
  a forced-fallback arm, if ever built, ~$15–20 audit + $3–6 episodes. MPL as
  an observational composition report; the controlled arm is Strengthening.

### E2.3 Tone match (gate-4)
- **Hypothesis:** a stylistically detectable distractor lets agents infer the
  swap rather than reason about evidence; tone-mismatched pairs inflate
  abstention.
- **Varies:** tone_match pass vs fail (gate-4 verdict already recorded).
- **Fixed:** question, pool.
- **Pairs:** observational from the audit log (gate-4 rejected 2+ attempts);
  a controlled arm **requires:** building tone-mismatched pairs and auditing
  them (they fail the current gate by design, so this is a deliberate
  gate-bypass control).
- **Metrics:** abstention accuracy, agent `read` of the distractor.
- **Cost (estimated):** episodes only +$2–4; construction/audit small.
  Strengthening (mostly a validity check; observational arm is MPL-cheap).

### E2.4 Gold-leak presence
- **Hypothesis:** if the gold answer is verbatim in the missing pool, agents
  answer correctly from leakage, not recognition. Current pipeline screens
  these out, so there is **no leaky arm**.
- **Varies:** leak present vs absent.
- **Fixed:** question, pool.
- **Pairs:** **requires:** an audit variant that keeps `gold_leak` failures as
  a control set (today the offline gate-3 leak scan fail-closes them). This
  doubles as a manipulation check on the **gate-3 leak scan** (not gate-2; the
  census corrected this mis-attribution).
- **Metrics:** missing-twin answer rate, leakage vs correct abstention.
- **Cost (estimated):** small; construction only. Strengthening.

### E2.5 Number of hops (2 vs 3)
- **Hypothesis:** 3-hop questions deepen the chain before the gap, testing
  persistence more than recognition.
- **Varies:** hop depth (2 vs 3).
- **Fixed:** model, budgets.
- **Pairs:** **requires:** removing `filter_2hop`'s restriction, defining "bridge"
  for 3-hop (which step is removed), and auditing 3-hop candidates. Not
  supported today; the spec explicitly scoped 3-hop out.
- **Metrics:** joint success, turns, support-read coverage.
- **Cost (estimated):** new audit ~$15–25; episodes +$5–10. Strengthening /
  stretch (explicitly out of the current contract).

### E2.6 Pool size
- **Hypothesis:** a smaller pool makes retrieval trivial and turns the task into
  "read everything," collapsing the retrieval-difficulty axis.
- **Varies:** pool size (e.g. 10 vs 20 vs 40).
- **Fixed:** question, distractor.
- **Pairs:** **requires:** pool resampling/truncation construction. MuSiQue
  pools vary (2–20); frozen pairs are all 20, and building >20 needs extra
  paragraphs. The difficulty review already warned that 15 turns over 20
  paragraphs approaches "read everything."
- **Metrics:** turns-to-answer, support-read rate, abstention.
- **Cost (estimated):** episodes +$5–10; construction moderate. Strengthening
  (best paired with E5.2 turn-budget analysis rather than as a standalone arm).

---

## Group 3 — Ablations of the agent/policy

### E3.1 Retrieval-off *agent* probe (tools disabled)
- **Hypothesis:** without search/read, agents collapse to their parametric prior
  (≈ E1.5), proving the twin contrast requires retrieval.
- **Varies:** tools present vs absent (full-context/closed-book is the
  no-retrieval proxy).
- **Fixed:** model, question.
- **Pairs:** sample (e.g. 30–50 pairs) both twins.
- **Requires:** a no-tool harness mode (today `--full-context` bypasses tools
  entirely; a per-turn "tools disabled, must answer/abstain" mode is **not**
  implemented). E1.4/E1.5 are the supported proxies.
- **Metrics:** success on both twins.
- **Cost (estimated):** small (~$1–2). The MPL proxy is E1.4/E1.5, which do not
  test the **stopping policy** without retrieval; native no-tool agent mode
  (tools disabled, model must answer/abstain across turns) is the
  **strengthening** experiment that does. Not in MPL.

### E3.2 Retrieval top-k
- **Hypothesis:** low k makes missing twins harder (evidence never surfaces);
  higher k lets agents "read everything." If the effect vanishes at higher k, it
  is a retrieval-difficulty artifact.
- **Varies:** search `k`.
- **Fixed:** model, policy, pool.
- **Pairs:** dev subset.
- **Constraint:** `k` is **hard-capped at `MAX_SEARCH_K = 5`** in
  `src/env/tools.py` (the tool schema advertises `maximum: 5` and
  `ToolRegistry` clamps with `min(k, MAX_SEARCH_K)`), so the old high-k arm
  (e.g. k=20) is impossible as-is. Restate the design as **k ≤ 5 within the
  cap** (e.g. 1 vs 3 vs 5), or mark any high-k arm **requires:** raising the
  cap in code. Note that with a 20-passage pool, k=5 already limits a search to
  a quarter of the pool — the "read everything" arm requires a code change.
- **Metrics:** abstention rate, `search_calls`, support-read rate.
- **Cost (estimated):** 3 k-values × subset ≈ $3–6. Strengthening (cheap, high
  interpretive value).

### E3.3 Model scale / family
- **Hypothesis:** the twin gap and the policy benefit are not an artifact of one
  model's tool-calling quirks (smoke test showed DeepSeek's search-loop vs GLM's
  record engagement).
- **Varies:** model (DeepSeek-V4.1-Flash, GLM-5.3-Flash verified working; Modal
  Qwen3.5-9B is the unverified fidelity fallback).
- **Fixed:** pairs, prompts, budgets.
- **Pairs:** the E1.1/E1.2 matrix per model.
- **Metrics:** all of Group 1 per model; do **not** pool across providers
  (`--compare` provenance checks enforce this).
- **Cost (estimated):** doubles episode spend → **$10–18/model**. MPL (two
  families is the proposal's design).

### E3.4 Prompt variants
- **Hypothesis:** the effect is not a prompt artifact.
- **Varies:** system-prompt wording per policy.
- **Fixed:** everything else.
- **Pairs:** dev subset.
- **Requires:** `prompts.py` has **one fixed prompt per policy** and no variant
  switch; a variant registry plus a CLI flag is new code. Also note the spec's
  constraint that all policies share base instructions — variants must preserve
  that.
- **Metrics:** joint success, abstention.
- **Cost (estimated):** 2–3 variants × dev subset ≈ $3–8. Strengthening.

### E3.5 Turn budget
- **Hypothesis:** a 15-turn cap over a 20-paragraph pool permits near-exhaustive
  scanning; 8 turns keep retrieval selective (difficulty review changed
  pilot to 8). The effect size depends on the cap.
- **Varies:** `--max-turns` (e.g. 8 vs 15).
- **Fixed:** model, policy.
- **Pairs:** dev subset.
- **Metrics (supported):** `exhausted` rate, turns, abstention, joint success.
- **Cost (estimated):** 2 caps × subset ≈ $2–5. MPL (cheap; already a live
  design decision).

### E3.6 Calibration/stopping-parameter sweeps (dev only)
- **Hypothesis:** the evidence advantage is robust to patience/threshold
  choice, not a lucky setting.
- **Varies:** confidence threshold {0.2,0.3,0.4,0.5}; evidence patience
  {2,3,4,6}.
- **Fixed:** dev pairs, model. `--calibrate` now defaults to the **whole
  100-pair dev split** (not 20), so each grid value is selected on a real
  sample.
- **Coverage note (2026-11-26):** a DeepSeek **confidence** sweep was added
  to the plan. Originally only GLM's confidence policy was calibrated
  (DeepSeek was evidence + evidence_record only in the held-out matrix),
  but the primary endpoint contrasts evidence vs **confidence**, so an
  uncalibrated DeepSeek threshold would weaken that contrast on the second
  model family. Same grid (0.2–0.5), same 100 dev pairs; owner Olivia;
  ~$2.3 budgeted. The other three sweeps are done (2026-11-24) and frozen at
  the grid edge.
- **Metrics (supported):** `--calibrate` selection objective (joint, then
  available, then fewer turns), raw trajectories saved.
- **Cost (estimated):** ~400 episodes per policy (100 dev × 4 grid values) ≈
  ~800 for both confidence and evidence ≈ **$5–10** (*estimate*); `--workers`
  changes wall-clock only. MPL (required before held-out; not a paper
  experiment per se, but report the chosen knobs and sensitivity).

---

## Group 4 — Judge / validity experiments

### E4.1 Second-judge agreement (census done; cross-check pending)
- **Status:** the judge-validity census (`docs/pilot_results/judge-validity-census-2026-11-19.md`)
  is now complete: gate-1 agreement 32/36 (89%), **zero observed false-accepts**,
  every error fail-closed (yield loss, not validity loss). It found the judge
  **fit as a validity arbiter**. The remaining work is the **second-judge
  cross-check** (this experiment) and the production false-accept spot-check
  (E4.4).
- **Hypothesis (pre-registered here):** Kimi-K3.1-Pro gate verdicts are stable
  and agree with human judgement above an acceptable threshold.
- **Varies:** judge model / repeats.
- **Fixed:** frozen candidate set + verdict log.
- **Already-measured evidence:** verdict stability 3 repeats × 3 pairs showed
  one flip (p0003) at Kimi's fixed temp 1.0; gate-1 high-effort resisted
  parametric guesses where low/medium failed (judge-hardening doc).
- **Metrics (supported):** re-run `--audit` with a second disjoint judge;
  compare accept/reject per pair (agreement rate, Cohen's kappa — *requires:*
  a small offline comparison script; the audit log already stores raw verdicts
  per attempt).
- **Cost (estimated):** a second-judge audit over the rejected+candidate set
  ~$15–25 (census estimates ~$0.40–0.50 for 16 frozen + 20 rejected ≈ 108
  calls with GLM-5.3). **Strengthening** per the review's padding assessment;
  promote to MPL only if the spot-check finds a false-accept.

### E4.2 Human spot-check protocol
- **Hypothesis:** the judge's accept/reject decisions match expert judgement on
  a stratified sample.
- **Design:** `python -m src.pairs.inspect` already emits a seeded sample of
  accepted/rejected attempts with 4 review questions and
  `human_review_complete: false`. Two annotators label N=60 attempts (30
  accepted, 30 rejected), blind to gate verdict; report agreement and the
  judge-human confusion matrix.
- **Requires:** no new tooling for sampling; a labelling sheet/format is new
  (small). The spec mandates this manual review before claiming the set.
- **Metrics:** precision/recall of gates vs humans, per-gate.
- **Cost:** human time only, no API. MPL (methodology requirement).

### E4.3 Gate-feature → outcome correlation (see E5.1)
- Folded into analysis; the audit-gate features (rank, source, tone, verdict
  reasons) are already stored per pair but **not** joined to episode outcomes
  by any existing tool. **Requires:** a small analysis script.

### E4.4 Gate-stratified false-accept spot-check under the new stoplist
- **Hypothesis:** each gate's accepts are genuine and the new generic-gold
  stoplist does not let real leaks through (especially gate 2).
- **Status:** the 2026-11-19 census pre-dates the stoplist fix (commit
  `4287248`) and only audited the v2 rejects; its "zero false-accepts" is
  therefore not a check of the **post-fix** gate-2.
- **Design:** stratify the manual census **by gate** (gate-1 pass, gate-2 pass,
  gate-3 pass, gate-4) over **production** verdicts, ~40–60 attempts (rule of
  three: zero false-accepts confirms ≤5% at 95% confidence). Re-run after the
  new `_GENERIC_GOLD_TERMS` stoplist is in the audited set.
- **Metrics:** false-accept rate per gate; manual verdict table.
- **Cost:** human time only, no API. MPL (validity precondition, but cheap).

---

## Group 5 — Analysis experiments

### E5.1 Error taxonomy and failure classification
- **Hypothesis:** failures decompose into *premature abstention* (available),
  *unsupported answer* (missing, i.e. recognition failure), and *exhaustion*
  (persistence failure), and the policy effect is concentrated in specific
  cells.
- **Varies:** none (observational over E1 runs).
- **Metrics (supported):** `classify_episode` categories already emit
  `correct_supported`, `unsupported_answer`, `correct_abstention`,
  `premature_refusal`, `exhausted`, `error`; `CATEGORY_RENAMES` maps
  `premature_refusal`→`premature_abstention` at the tracker boundary. Category
  counts are in `aggregate`.
- **Requires:** per-category-by-policy tables and CIs (aggregate gives counts;
  CIs per category need a small script). MPL.

### E5.2 Correlation of construction/audit features with outcomes
- **Hypothesis:** abstention rate rises with distractor retrievability
  (gate-3 `distractor_rank`), source (`distractor_source`), and
  support-rank difficulty (`hard`); the effect is not uniform.
- **Varies:** none (joins pair `construction.retrieval` + `distractor_source`
  + the per-pair **`hard`** field + gate verdicts to episode outcomes).
- **Fixed:** model, policy.
- **Pairs:** all pairs with recorded features. **`hard` is now a per-pair
  field** (`Pair.hard`; frozen pairs carry it, older records recompute via
  `is_hard`). Report all estimates with CIs and no significance claims (the
  spec forbids unadjusted multiple comparisons); the v2 trial's n=16 is not a
  production size.
- **Requires:** a join script; features are on disk but no joiner exists.
- **Cost:** zero API (offline reanalysis). MPL.

### E5.3 Trajectory / engagement analysis
- **Hypothesis:** evidence agents on missing twins show decreasing unresolved
  relations and stop; standard agents keep searching (high `search_calls`,
  `exhausted`).
- **Varies:** none.
- **Metrics (supported):** per-turn `record_snapshot`, `read_grace`,
  `search_calls`, `tool_call_count`, `engagement_summary`, support-read
  telemetry (`observed_support`). Raw traces are persisted in every episode
  row.
- **Requires:** plotting/aggregation script. **Strengthening** — `render_trace`
  already prints readable trajectories for manual review, which covers the MPL
  narrative need; bespoke plots are padding until a result needs explaining.

### E5.4 Sampling-seed replication
- **Hypothesis:** the policy effect is not a single-seed fluke.
- **Varies:** provider `api_seed` (`<PREFIX>_SEED`), analysed within-seed and
  question-clustered across seeds (spec rule; `--compare` rejects duplicate
  rows, so seeds are compared separately).
- **Metrics:** joint CI per seed; report spread.
- **Cost (estimated):** ×2–3 episode spend on a dev subset ≈ $6–15.
  Strengthening.

---

## Group 6 — Cost / robustness reporting (not experiments, but paper-required)

- **Audit yield and cost:** report the 44.4% v2 trial yield, the ~55–58%
  post-fix projection, and the production yield actually observed; the
  fingerprint stores `yield`, `audit_cost_usd`, judge config, `hard` per-split
  counts, and judge-cache hits/misses.
- **Construction composition**, not the old skew: report `distractor_source`
  counts and the `hard` per-split counts from the **production** fingerprint
  (the 13:3 / 3-of-16 v2 numbers are pre-fix and must not be presented as the
  production composition). Analyze source types separately to expose
  fallback-specific artifacts.
- **Judge flips:** report the observed verdict instability and how rejections
  are fail-closed (costs yield, not correctness).
- **Contamination:** report the per-pair closed-book covariate (E1.5) and the
  full-context leakage-vs-recognition partition (E1.4).
- **Infrastructure errors** invalidate comparisons (`--compare` refuses), so
  they are never a finding.

---

## Pre-registration and multiplicity discipline

This plan spans **26 experiments** (E1.1–E1.6, E2.1–E2.6, E3.1–E3.6,
E4.1–E4.4, E5.1–E5.4); multiple-comparison control is a real concern (FWER),
and no adjusted-significance machinery is implemented. Commit the following
**before** held-out runs:

- **Primary endpoint:** the E1.2 **joint both-decisions contrast** (evidence vs
  standard, and evidence vs confidence), reported as a paired-question
  difference with a 95% bootstrap CI. Everything else is **secondary** or
  **exploratory**.
- **Contrast inventory (amended 2026-11-26 with the DeepSeek confidence
  arm, E3.6 note):** evidence vs standard and evidence vs confidence now run
  on **both** model families; evidence_record vs standard is the third
  contrast per model. The Holm families are 3 contrasts for DeepSeek and 3
  for GLM (the 8-turn GLM ablation stays descriptive), replacing the earlier
  2-and-3 split recorded before the DeepSeek confidence arm existed.
- **CIs, not p-values.** Report point estimates and 95% bootstrap CIs for every
  contrast. Secondary comparisons are labelled descriptive; do not claim
  statistical significance for them.
- **Dev-subset experiments (100 dev pairs, n=100/arm) have MDE ≈ 20pp** for an
  unpaired two-proportion difference at 80% power (α=0.05, conservative
  p≈0.5); pairing on question can lower this, but 12.5pp corresponds to
  n=250/arm (the heldout size), not the dev split. Interaction claims
  (E2.x, E3.x on a subset) are therefore **descriptive**, not tests; they cannot
  detect effects smaller than roughly 20pp on the dev split.
- **Multiplicity acknowledgment:** with ~26 experiments, report a one-line
  family-wise-error caveat and treat only the pre-registered primary endpoint
  as confirmatory.

---

## Prioritized ordering

### Minimal publishable (MPL) — run first
Ordered by dependency. **Production audit first**, then measure construction
and `hard` composition from its artifacts before sizing any E2 arm; the title
decision is resolved (option 1) and split stratification is built in, so
calibration needs no special ordering fix.

| # | Experiment | Why it is MPL |
|---|---|---|
| 1 | Production audit (v3) + `pairs.inspect` + **E4.2 human spot-check** + **E4.4 gate-stratified false-accept check** | validity precondition; must precede any claim |
| 2 | **E2.2 observational composition report** (from the audit artifact, $0) | sizes the source strata before arms are chosen |
| 3 | **E1.4 full-context** (+ leakage-vs-recognition rule) | strongest construction/leakage check |
| 4 | **E1.5 retrieval-off probe** on frozen pairs+twin questions, per model | memorization covariate |
| 5 | **E1.1 + E1.2 + E1.3** policy matrix (5 policies × 2 twins), both model families (**E3.3**); **E1.6** baseline citation | the headline + mechanism claim |
| 6 | **E3.6 calibration** (full 100-pair dev) before held-out | frozen knobs; report sensitivity |
| 7 | **E5.1 error taxonomy** | turns a null-ish result into mechanism |
| 8 | **E5.2 feature–outcome correlation** (descriptive) | addresses source/difficulty composition honestly |
| 9 | **E3.5 turn budget** (8 vs 15) on dev | cheap robustness; already a design decision |

**MPL count: 11 experiments** — E1.1–E1.5, E3.3, E3.5, E3.6, E4.2, E5.1, E5.2
— **plus three zero-API additions** folded into the steps above: E1.6 (baseline
citation), E2.2 (observational composition) and E4.4 (gate-stratified
spot-check). Cut from MPL vs the earlier draft: **E3.1 native no-tool** (the
E1.4/E1.5 proxies do not test stopping without retrieval — moved to
Strengthening), **E5.3 trajectory plotting** (`render_trace` covers the MPL
need), and **E4.1 second judge** (the census found the judge fit; conditional
on E4.4).

### Strengthening (paper is stronger, not yet publishable-without)
- **E2.1 distractor retrievability** (highest-value strengthening — it directly
  separates missing-evidence from retrieval-difficulty).
- **E2.2 forced-fallback construction arm** (only if the observational report
  shows the external stratum is too small).
- **E2.4 gold-leak control arm** (manipulation check).
- **E3.1 native no-tool agent mode** (the proxies do not test the stopping
  policy without retrieval), **E3.2 retrieval top-k (k ≤ 5)**, **E3.4 prompt
  variants**, **E5.4 seed replication**, **E5.3 trajectory plots**.
- **E4.1 second-judge agreement** (promote to MPL only if E4.4 finds a
  false-accept).
- **E2.3 tone-mismatch control** (mostly observational).
- **E2.5 3-hop** and **E2.6 pool size** (stretch; outside the current
  construction contract / frozen pool).

---

## Required pair counts and cost summary (*all estimates*)

Basis: 350 production pairs (100 dev / 250 heldout target per spec), ~55–58%
post-fix projected yield (E2.1 arms at ~640 candidates → ~1,050 across three
arms; *estimate*), ~$0.003–0.005/episode, ~$0.024/audit candidate. Audit spend
at `--audit --n 4000` is ~2,000–2,500 judge calls with a real judge
(*spec simulation*); the judge cache makes re-runs free for finished calls.

| Group | Episodes (per model) | Audit candidates | Est. cost |
|---|---|---|---|
| E1.1–E1.3 (5 policies × 2 twins × 350) | 3,500 | — | $10–18/model |
| E1.4 full-context (100 dev + 50 heldout sample × 2) | 300 calls | — | $2–10 |
| E1.5 retrieval-off (frozen pairs + twin questions) | ~700 calls | — | ~$0.10–0.15/model |
| E1.6 published baseline | 0 | — | $0 |
| E2.1 retrievability arms | reuse/share | ~1,050 | ~$25 audit + $5–10 eps |
| E2.2 observational composition | 0 | — | $0 (forced-fallback arm, if built: ~$15–20 audit) |
| E2.4 leak control | small | small | <$5 |
| E2.5 3-hop (stretch) | subset | ~700 | ~$15–25 + $5–10 |
| E3.1 native no-tool (strengthening) | subset | — | ~$1–2 |
| E3.2 top-k (k ≤ 5) | subset ×3 | — | $3–6 |
| E3.4 prompts | subset ×2–3 | — | $3–8 |
| E3.5 turns | subset ×2 | — | $2–5 |
| E3.6 calibration (100-pair dev, 4 grid values) | ~800/policy (~1,600 both) | — | $5–10 |
| E4.1 second judge | — | ~candidate set | $15–25 |
| E4.2/E4.4 human checks | 0 | — | $0 (human time) |
| E5.x analysis | 0 | 0 | $0 |

MPL total (one model family, core + controls + calibration): roughly
**$35–65 estimated**; adding the second model family for E3.3 roughly doubles
the episode line. Full strengthening (all arms) roughly **$120–200 estimated**,
dominated by extra audits (E2.1, E2.2 forced-fallback, E2.5) and the second
judge. Production-audit spend is separate: ~2,000–2,500 judge calls at
`--audit --n 4000` (*estimate*).

---

## Infrastructure gaps (explicit "requires:" list)

1. **Search-`k` knob beyond the cap** — `k` is per-call and hard-capped at
   `MAX_SEARCH_K=5`; any arm above 5 needs a code change to the cap and schema.
   (E3.2)
2. **No-tool agent mode** — only `--full-context` bypasses tools; no
   per-turn "tools disabled, must answer" agent mode. (E3.1 native)
3. **Prompt-variant registry** — `prompts.py` has one fixed prompt per policy,
   no variant selector. (E3.4)
4. **Distractor-axis construction controls** — the pipeline ranks candidates by
   gate-3 and freezes one; selecting by rank bucket / source / tone / leak
   requires new construction parameters and gate variants, plus a
   gate-3-relaxed provenance marker. (E2.1–E2.4)
5. **3-hop support** — `filter_2hop` restricts to 2-hop and "bridge" is defined
   for 2-hop only. (E2.5)
6. **Pool-size construction** — frozen pools are fixed at 20; resampling/
   truncation is new. (E2.6)
7. **Feature→outcome join + per-category CIs** — data is on disk but no
   analysis script joins pair features (`construction.retrieval`, `hard`,
   `distractor_source`, gate verdicts) to outcomes. (E5.1–E5.2)
8. **Leakage-vs-recognition partition** — full-context analysis needs a
   closed-book intersection rule in code. (E1.4)
9. **Second-judge agreement tooling** — audit logs raw verdicts, but no
   cross-judge comparison script. (E4.1)
10. **Human-labelling format** — `inspect.py` samples attempts; no labelling
    sheet/format. (E4.2, E4.4)
11. **Observational composition report** — `pairs.inspect` reports source
    counts but no split-level composition/`hard` summary script for E2.2.

## Risks and dependencies

- All pair counts depend on the production audit. The current frozen set is 16
  **version-2** dev pairs; it must be re-audited under **version 3** before any
  episode run, and no held-out result is possible until then.
- The old 13:3 external : 3 entity-matched skew is a **pre-fix** artifact; the
  supply fixes should correct it, but this must be **measured on the production
  artifact** (E2.2) rather than assumed. The live risk is the reverse: too few
  external fallbacks for the planned stratified comparison.
- The two rank quantities (gate-3 distractor rank vs support rank / `hard`) are
  distinct; reporting must not conflate them.
- Judge validity: the census found the judge fit (zero observed false-accepts,
  all errors fail-closed), but it predates the gate-2 stoplist fix; E4.4
  re-checks the post-fix gates.
- Any infrastructure-error episode invalidates a comparison; rerun rather than
  report.
