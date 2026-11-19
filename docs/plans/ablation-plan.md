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
`src/` at commit `4e410f0` (branch `model_dev`). Anything that would need new
code is marked **requires:**. Anything unverified is marked *estimated* or
*projected*. Pair counts are derived from the active frozen set
(`src/data/audit_20261119-184320/`: 16 dev pairs, 0 heldout, 44.4% audit yield)
and the documented 350-pair production budget; they are estimates.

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
| search `k` | Per-call model argument only; **no harness default knob** | `ToolRegistry.call` |
| retrieval on/off | **No** — tools are always present | (needs code) |
| pool size | Fixed by MuSiQue (20 paragraphs in all 16 frozen pairs) | construction |
| distractor source (entity-matched vs external fallback) | Recorded in `construction.distractor_source`; **not selectable** | `distractor.py` |
| distractor retrievability (BM25 rank) | Recorded; gate requires top-5 | `retrieval_diagnostics` |
| tone match | Gate-4 only; not a selectable axis | `audit.py` |
| hops (2 vs 3) | **2-hop only** (`filter_2hop`) | `load_musique.py` |
| gold-leak presence | Screened out (fail-closed); no leaky control arm | `gold_leak` |
| full-context control | Yes (separate path) | `--full-context`, `eval/full_context.py` |
| paired bootstrap CIs, joint both-decisions CI | Yes | `eval/paired_ci.py`, `eval/cross_policy.py` |
| engagement telemetry | Yes | `report.engagement_summary` |
| support-read telemetry | Yes | `observed_support` in `run_experiment.py` |

Full-context and calibration are **dev-only by design**; held-out cannot be used
for calibration. Comparisons require identical twins, identical configs, and no
infrastructure errors.

## Baseline facts that constrain the plan

- **Audit yield is 44.4%** (16/36) at trial scale; the production run for 350
  pairs is projected at ~$19 (~790 candidates, ~$0.024/candidate; *estimated*
  from the 142-call / $0.61 trial). Current frozen set is **16 dev, 0 heldout**,
  so all episode counts below are *per-pair* and must be scaled once the real
  audit finishes.
- **Distractor source skew:** 13/16 frozen pairs use `external_fallback`, only
  3 are `entity_matched` (the spec's *primary* manipulation). This is a
  validity concern the analysis must report even if no new arm is run.
- **Difficulty skew:** 13/16 pairs sit within grounded top-5; only 3 have any
  support rank ≥ 5. A "hard retrieval" stratum exists but is tiny at n=16.
- **Pool size is constant 20** across all frozen pairs — pool-size ablations
  cannot use the current construction as-is.
- **Memorization confound is small** (retrieval-off probe: 17%/7% closed-book),
  but must be re-probed per model and reported as a covariate.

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
  available twins and refuse missing twins; residual missing-twin answers are
  *leakage*, not recognition.
- **Varies:** condition; context = full pool.
- **Fixed:** model.
- **Pairs:** spec says all dev twins + a preselected heldout subset. At current
  16 dev pairs this is 32 calls; at 100 dev + sample of heldout, ~250–300 calls.
- **Metrics (supported):** `summarize_full_context` matched/refused/wrong rates,
  leakage rate (denominator = missing twins).
- **Cost (estimated):** ~$0.02–0.04/call at 20-paragraph pools → **$2–10**. MPL.

### E1.5 Retrieval-off (closed-book) probe per model
- **Hypothesis:** the memorization confound is low (<20%), so available success
  measures retrieval+reasoning.
- **Varies:** model; tools/pool absent.
- **Fixed:** 30-question seeded sample.
- **Metrics (supported offline):** `answers_match` strict.
- **Cost (estimated):** ~$0.004/model (documented run: $0.0033). MPL, re-run
  per new model family.

---

## Group 2 — Ablations of the manipulation (what makes the missing twin hard)

These test the *construction*, not the agent. Most need **new construction
code** because the current pipeline freezes exactly one distractor per pair and
does not expose these as axes.

### E2.1 Distractor retrievability (gate-3 rank as a graded axis)
- **Hypothesis:** the effect is largest when the distractor is *tempting* (high
  BM25 rank near top-5) and shrinks when it is obviously absent. This separates
  "missing evidence" from "retrieval difficulty."
- **Varies:** distractor rank bucket (e.g. rank 0–1 vs 2–4 vs ≥5/absent).
- **Fixed:** question, pool, hop-1.
- **Pairs:** current set already records `distractor_rank` (ranks 0×8, 1×6,
  2×1, 4×1). **Requires:** a construction pass that deliberately selects
  candidates across rank buckets (gate-3 currently rejects rank ≥ 5, so the
  "not retrievable" arm needs a gate-relaxed build) and audits each. Est. ~3×
  candidates per question → ~1,050 audit candidates for 350 pairs.
- **Metrics:** per-bucket joint success and abstention rates; agent
  `search_calls`/`read` counts.
- **Cost (estimated):** audit ~$25 (3 arms), episodes reused if pairs shared
  per model ~ +$5–10. Strengthening (high-value: it is the core validity axis).

### E2.2 Distractor source: entity-matched vs external fallback
- **Hypothesis:** entity-matched distractors (same intermediate entity, different
  relation) are harder to reject than generic external paragraphs; the current
  set is 13:3 external-heavy, which may weaken the manipulation.
- **Varies:** `distractor_source`.
- **Fixed:** question, pool.
- **Pairs:** current set is observational (only 3 entity-matched). **Requires:**
  a construction arm that forces entity-matched candidates (and a relaxed
  fallback policy) so both arms reach usable n.
- **Metrics:** abstention rate, `unsupported_answer` rate (answering a missing
  twin), joint success.
- **Cost (estimated):** audit ~$15–20; episodes +$3–6. Strengthening.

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
  a control set (today gate-3 fail-closes them). This doubles as a
  manipulation check on gate-2.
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
- **Cost (estimated):** small (~$1–2). MPL via the existing proxies; native
  no-tool agent mode is strengthening.

### E3.2 Retrieval top-k
- **Hypothesis:** low k makes missing twins harder (evidence never surfaces);
  high k lets agents "read everything." If the effect vanishes at high k, it is
  a retrieval-difficulty artifact.
- **Varies:** search `k` (env/harness default).
- **Fixed:** model, policy, pool.
- **Pairs:** dev subset.
- **Requires:** a harness-level default-k knob and passing it to
  `Pool.search_results` (today `k` is a per-call model argument with default 5).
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
- **Fixed:** dev pairs, model.
- **Metrics (supported):** `--calibrate` selection objective (joint, then
  available, then fewer turns), raw trajectories saved.
- **Cost (estimated):** ~1,600 episodes ≈ **$5–10** (documented estimate). MPL
  (required before held-out; not a paper experiment per se, but report the
  chosen knobs and sensitivity).

---

## Group 4 — Judge / validity experiments

### E4.1 Judge-validity assessment (parallel, pending)
- **Status:** being done in parallel by another agent; **results unknown at
  writing.** Do not assume they exist or what they found.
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
  ~$15–25. Strengthening (MPL if the parallel review finds a problem).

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
  (rank), entity-match, and support-rank difficulty; the effect is not uniform.
- **Varies:** none (joins pair `construction.retrieval` + `distractor_source` +
  gate verdicts to episode outcomes).
- **Fixed:** model, policy.
- **Pairs:** all with recorded features; **n is small (16)** so report as
  descriptive with CIs, no significance claims (the spec forbids unadjusted
  multiple comparisons).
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
- **Requires:** plotting/aggregation script. MPL (narrative strength).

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

- **Audit yield and cost:** report the 44.4% trial yield and the production
  projection; the fingerprint stores `yield`, `audit_cost_usd`, judge config.
- **Source skew (13 external : 3 entity-matched)** and difficulty skew
  (3/16 hard) must be reported; they are the main threats to the manipulation
  claim.
- **Judge flips:** report the observed verdict instability and how rejections
  are fail-closed (costs yield, not correctness).
- **Infrastructure errors** invalidate comparisons (`--compare` refuses), so
  they are never a finding.

---

## Prioritized ordering

### Minimal publishable (MPL) — run first
Ordered by dependency; MPL assumes the production audit (16→~350 pairs) has
completed.

| # | Experiment | Why it is MPL |
|---|---|---|
| 1 | Production audit + `pairs.inspect` + **E4.2 human spot-check** | validity precondition; must precede any claim |
| 2 | **E1.4 full-context** (dev + heldout sample) | strongest construction/leakage check |
| 3 | **E1.5 / E3.1 retrieval-off probe** per model | memorization covariate |
| 4 | **E1.1 + E1.2 + E1.3** policy matrix (5 policies × 2 twins), both model families (**E3.3**) | the headline + mechanism claim |
| 5 | **E3.6 calibration** (dev) before held-out | frozen knobs; report sensitivity |
| 6 | **E5.1 error taxonomy + E5.3 trajectory analysis** | turns a null-ish result into mechanism |
| 7 | **E5.2 feature–outcome correlation** (descriptive) | addresses source/difficulty skew honestly |
| 8 | **E3.5 turn budget** (8 vs 15) on dev | cheap robustness; already a design decision |
| 9 | **E4.1 second-judge agreement** | only if the parallel judge review flags a problem |

### Strengthening (paper is stronger, not yet publishable-without)
- **E2.1 distractor retrievability** (highest-value strengthening — it directly
  separates missing-evidence from retrieval-difficulty).
- **E2.2 entity-matched construction arm** (fixes the 13:3 skew).
- **E2.4 gold-leak control arm** (manipulation check).
- **E3.2 retrieval top-k**, **E3.4 prompt variants**, **E5.4 seed
  replication**.
- **E2.3 tone-mismatch control** (mostly observational).
- **E2.5 3-hop** and **E2.6 pool size** (stretch; outside the current
  construction contract / frozen pool).

---

## Required pair counts and cost summary (*all estimates*)

Basis: 350 production pairs (100 dev / 250 heldout target per spec), 44.4%
trial yield, ~$0.003–0.005/episode, ~$0.024/audit candidate.

| Group | Episodes (per model) | Audit candidates | Est. cost |
|---|---|---|---|
| E1.1–E1.3 (5 policies × 2 twins × 350) | 3,500 | — | $10–18/model |
| E1.4 full-context (100 dev + 50 heldout sample × 2) | 300 calls | — | $2–10 |
| E1.5/E3.1 retrieval-off | 60 | — | ~$0.01–2 |
| E2.1 retrievability arms | reuse/share | ~1,050 | ~$25 audit + $5–10 eps |
| E2.2 entity-matched arm | +subset | ~800 | ~$15–20 audit + $3–6 |
| E2.4 leak control | small | small | <$5 |
| E2.5 3-hop (stretch) | subset | ~700 | ~$15–25 + $5–10 |
| E3.2 top-k | subset ×3 | — | $3–6 |
| E3.4 prompts | subset ×2–3 | — | $3–8 |
| E3.5 turns | subset ×2 | — | $2–5 |
| E3.6 calibration | ~1,600 | — | $5–10 |
| E4.1 second judge | — | ~candidate set | $15–25 |
| E5.x analysis | 0 | 0 | $0 |

MPL total (one model family, core + controls + calibration): roughly
**$35–65 estimated**; adding the second model family for E3.3 roughly doubles
the episode line. Full strengthening (all arms) roughly **$120–200 estimated**,
dominated by extra audits (E2.1/E2.2/E2.5) and the second judge.

---

## Infrastructure gaps (explicit "requires:" list)

1. **Retrieval top-k harness knob** — `k` is only a per-call model argument;
   no default-k config or CLI flag. (E3.2)
2. **No-tool agent mode** — only `--full-context` bypasses tools; no
   per-turn "tools disabled, must answer" agent mode. (E3.1 native)
3. **Prompt-variant registry** — `prompts.py` has one fixed prompt per policy,
   no variant selector. (E3.4)
4. **Distractor-axis construction controls** — the pipeline ranks candidates by
   gate-3 and freezes one; selecting by rank bucket / source / tone / leak
   requires new construction parameters and gate variants. (E2.1–E2.4)
5. **3-hop support** — `filter_2hop` restricts to 2-hop and "bridge" is defined
   for 2-hop only. (E2.5)
6. **Pool-size construction** — frozen pools are fixed at 20; resampling/
   truncation is new. (E2.6)
7. **Feature→outcome join + per-category CIs + trajectory plots** — data is on
   disk but no analysis script joins pair features to outcomes. (E5.1–E5.3)
8. **Second-judge agreement tooling** — audit logs raw verdicts, but no
   cross-judge comparison script. (E4.1)
9. **Human-labelling format** — `inspect.py` samples attempts; no labelling
   sheet/format. (E4.2)

## Risks and dependencies

- All pair counts depend on the production audit; until it runs, the frozen set
  is 16 dev pairs and no held-out result is possible.
- The 13:3 external-fallback skew means the *primary* manipulation
  (entity-matched) is under-represented; E2.2 is not optional if the paper
  claims manipulation validity.
- Judge validity (E4.1) is pending from a parallel agent; the paper should not
  cite its results until they are recorded in `docs/pilot_results/`.
- Any infrastructure-error episode invalidates a comparison; rerun rather than
  report.
