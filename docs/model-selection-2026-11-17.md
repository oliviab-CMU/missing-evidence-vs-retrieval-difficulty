# Model Selection — Judge and Agents Under Test

**Date:** 2026-11-17
**Status:** Proposed (fill `JUDGE_MAX_TOKENS`-style overrides only after the live
smoke test; model ids verified against the live Sail catalog on this date)
**Owner of final call:** Olivia & Juliana — this document records the recommendation
and the reasoning; the pilot smoke test (step 3 of the order of operations) is the
confirmation gate.

## Context

The proposal provisionally named Qwen3.5-9B and DeepSeek V4.1 Flash as the agent
models ("confirm at pilot") and left the judge model open. The only hosted
provider with a provisioned API key is **Sail** (`https://api.sailresearch.com/v1`);
Fireworks has a base URL in `.env` but no key. Modal self-serve (vLLM) is
scaffolded but unverified and spends GPU-seconds. All decisions below assume
Sail-hosted inference; the catalog was listed live on 2026-11-17 (free `/v1/models`
call, no inference spend).

Note: this project trains nothing. "Models to train" = the **agent models under
test**; the judge is an audit-time verifier. There is no fine-tuning anywhere in
the pipeline.

## Constraints that drove the choice

1. **Judge/agent family separation is a hard methodological constraint** (AGENTS.md,
   audit gate section): a judge sharing the agent's model family bakes that
   family's blindspots into the frozen pair set. Agents being Qwen + DeepSeek
   rules out any Qwen or DeepSeek model as judge.
2. **Judge quality is the most validity-critical spend in the project.** Gates 1/2/4
   decide answerability, leakage, and tone for every frozen pair. A weak judge
   that wrongly "derives" answers rejects good pairs (yield collapse) or, worse,
   passes a leaking missing-twin (contaminates the headline result). Gate-2 leak
   detection especially rewards a strong model.
3. **Agent cost compounds.** Episodes are multi-turn (≤15 turns, ~2–4k prompt
   tokens/turn with reinjected records), and the design runs 5 policies ×
   2 conditions × 2 models over dev (100) + held-out (250) pairs, plus
   calibration sweeps and full-context controls. Flash-tier pricing is the
   difference between single-digit and triple-digit dollars.
4. **Tool-calling compatibility is unverified** until the live smoke test. Hosted
   OpenAI-compatible endpoints return native tool calls; self-served vLLM needs
   the right `tool_call_parser` and is explicitly flagged unverified in the
   2026-11-13 spec. Hosted-first minimizes new failure surface before Nov 19.

## Decisions

### Judge: `moonshotai/Kimi-K3.1-Pro`

| | in $/M | out $/M (balanced) |
|---|---|---|
| Kimi-K3.1-Pro | 1.20 | 8.00 |

- The strongest model in the Sail catalog (Moonshot flagship) and from a family
  disjoint from both agents — satisfies the separation constraint with margin.
- Audit is a **one-time bounded spend**: ≤1400 candidate pairs × (1 cached gate-1
  + up to 3 gate-2 + up to 3 gate-4 judge calls; gate-3 is offline BM25), each
  call ~3–4k prompt tokens (20-paragraph pool) + short JSON output.
  Worst-case ≈ 35M in / 4M out ≈ **$73**; realistic (early rejections, gate-1
  caching) ≈ **$25–40**. That is the right price for gate validity.
- **Budget fallback: `zai-org/GLM-5.3`** (0.50/2.50, ≈$11–18 worst case) — also
  flagship-tier and family-disjoint. Switch if the audit smoke run shows the
  spend or latency is unacceptable. Do **not** fall back to a flash-tier judge.

### Agents under test: `Qwen/Qwen3.6-35B-A3B` + `deepseek-ai/DeepSeek-V4.1-Flash-1017`

> **REVISED 2026-11-17 after the live smoke test — see "Smoke test results"
> below.** Qwen3.6-35B-A3B is flex-tier-only on Sail and cannot serve the
> synchronous ReAct loop; the recommended second family is now
> `zai-org/GLM-5.3-Flash`.

| | in $/M | out $/M |
|---|---|---|
| Qwen3.6-35B-A3B | 0.05 (flex) | 0.40 |
| DeepSeek-V4.1-Flash-1017 | 0.07 (balanced) | 0.22 |

- Direct successors to the proposal's provisional pair (Qwen3.5-9B → the 3.6
  MoE is what Sail actually hosts; DeepSeek V4.1 Flash is the proposal's exact
  tier). Two distinct families = two distinct tool-calling and stopping
  behaviors, which is the point of a two-model design.
- Episode budget reality check: ~10k in / 5k out per episode → ≈$0.002/episode.
  Full evaluation (5 policies × 2 twins × 350 pairs × 2 models ≈ 7,000 episodes)
  ≈ **$15–20**; calibration sweeps and full-context controls add a comparable
  amount. Compute is dominated by the audit, not the episodes.
- `SAIL_MODEL` selects the agent for a run (default `--model-config SAIL`);
  switch it between the two, or populate `SAIL_MODELS` once the registry is
  needed. Sail's price tiers (asap/balanced/flex) are account-side; the price
  vars below use balanced/flex-listed values for cost accounting only.

### What was rejected, and why

- **Fireworks (any model):** no API key provisioned. Revisit only if Sail
  tool-calling proves broken; do not spend on a second provider before the
  first smoke test.
- **Modal vLLM self-serve of the proposal's exact Qwen3.5-9B:** matches the
  proposal letter, but serving is unverified (tool parser, context capacity),
  costs GPU-seconds, and adds a failure mode days before the Nov 19 freeze.
  Fallback if Sail fails compatibility — `MODAL_MODELS=Qwen/Qwen3.5-9B:hermes`
  is already documented in `.env_template`.
- **Gemma-4 / GLM-5.3-Flash as a third agent:** out of scope for the proposal's
  two-model design; adding models multiplies pilot/calibration spend.
- **DeepSeek-V4-Pro / GLM-5.3 as agents:** flagship pricing on the most
  call-heavy side of the experiment; flash-tier agents also better match the
  research question (realistic search-agent class, more stopping mistakes to
  measure).

## `.env` changes made with this decision

- `SAIL_BASE_URL=https://api.sailresearch.com/v1` (was empty — runs would have
  failed at `LLMConfig.from_env`)
- `SAIL_MODEL=Qwen/Qwen3.6-35B-A3B` (primary agent; DeepSeek selected per-run
  by editing this or via the registry)
- `SAIL_PRICE_IN=0.05`, `SAIL_PRICE_OUT=0.40` (Qwen3.6-35B-A3B flex-listed)
- `JUDGE_BASE_URL/JUDGE_API_KEY` = Sail endpoint + existing key (same provider,
  different model family — the constraint is the *model*, not the vendor)
- `JUDGE_MODEL=moonshotai/Kimi-K3.1-Pro`
- `JUDGE_PRICE_IN=1.20`, `JUDGE_PRICE_OUT=8.00` (balanced tier)

## Smoke test results (live, 2026-11-17) — model decisions updated

The spend-gated smoke tests ran live against Sail. Total spend: **~$0.002**.
The Qwen recommendation did not survive contact with the provider; that is
exactly what the smoke test was for.

| Check | Result |
|---|---|
| Config loads through `LLMConfig.from_env` | Pass (agent + judge, correctly separate) |
| Judge: Kimi-K3.1-Pro JSON-mode call | Pass — clean JSON verdict shape, $0.0009 |
| Agent tool-calling: DeepSeek-V4.1-Flash-1017 | Pass — native tool calls, $0.00004 |
| Agent tool-calling: **Qwen3.6-35B-A3B** | **Fail — unusable synchronously** |
| Agent tool-calling: GLM-5.3-Flash | Pass — native tool calls, $0.00002 |
| Agent tool-calling: Gemma-4-31B-it | Pass — native tool calls, $0.00001 |
| Agent tool-calling: DeepSeek-V4-Flash-0731 / V4-Pro / GLM-5.3 | Pass (all emit `echo`) |

**Qwen3.6-35B-A3B findings:** Sail serves it flex-tier-only. Every
synchronous `/v1/chat/completions` request is rejected: omitted tier → 400
("does not support synchronous requests without a sync-compatible
service_tier"); `service_tier=flex` → 400 ("only available for background
responses or Batch work"); `balanced`/`asap` → 400 ("this model supports:
flex"). The only working path is `POST /v1/responses` with
`background=true` + polling (verified: it completes) — a batch shape that
cannot drive an interactive 15-turn ReAct loop where every turn waits on the
last. **Conclusion: Qwen3.6-35B-A3B cannot be an agent model on Sail.**
This also motivated a small code fix: `<PREFIX>_SERVICE_TIER` support in
`LLMClient` (omitted unless set) — useful for future tier-restricted models,
harmless otherwise.

**Revised recommendation:**

- **Agent primary:** `deepseek-ai/DeepSeek-V4.1-Flash-1017` (unchanged —
  proposal's exact tier, verified working)
- **Agent second family:** `zai-org/GLM-5.3-Flash` ($0.08/$0.28) — replaces
  Qwen. Family-disjoint from both the primary agent (DeepSeek) and the judge
  (Kimi). This means **no Qwen family in the agent set for the first time in
  the project's planning** — the proposal named a Qwen, but Sail's catalog
  offers no sync-compatible Qwen. Options if a Qwen is required for
  fidelity: (a) self-host Qwen3.5-9B on Modal via vLLM (the proposal's
  original compute plan; requires verifying the vLLM tool-call parser),
  or (b) Ollama cloud — rejected earlier on cost/concurrency, and Ollama's
  cloud catalog has no Qwen either. Given the Nov 19 freeze, GLM-5.3-Flash
  on Sail is the pragmatic second family; the Modal-Qwen path remains the
  documented fidelity fallback.
- **Judge:** `moonshotai/Kimi-K3.1-Pro` (unchanged, verified)

Remaining unverified: full-episode behavior (context handling, tool-registry
interaction) — covered by the next step, one full harness episode on an
unaudited candidate pair (~$0.02), before the trial audit.

## Fit with the proposals' compute plan

Both proposals budget **$1,700 in platform credits** with initial caps: Sail
$1,000 (cap $350), Modal $300–400 (cap $100–150), Fireworks $400 (cap $150).
Planned total spend across the full study: $230–450.

Estimated spend under this selection (all on Sail):

| Item | Estimate |
|---|---|
| Audit judge (Kimi, ~1,400 candidates, worst case) | $25–73 |
| Agent episodes (5 policies × 2 twins × 350 pairs × 2 models, flash tier) | $15–25 |
| Calibration sweeps (dev only, ~1,600 episodes) | $5–10 |
| Full-context controls | $5–10 |
| **Total** | **$50–120** |

Comfortably inside the $100–200 Sail planned spend and far under the $350 cap.
The judge dominates; if yield is poor and a re-audit (or a GLM-5.3 judge
comparison run) is needed, double the judge line — still within caps. Note the
Sail catalog lists `cached_input` prices (e.g. Qwen $0.02/M, DeepSeek-V4.1
$0.004–0.005/M); if Sail honors implicit prompt caching, the multi-turn
episode costs above are an overestimate, since the harness reinjects a stable
prefix every turn. Treat caching as a bonus, not a plan assumption.

## Modal's role (yes, it is associated with models here)

Modal is this project's **self-hosting path**: `modal/serve_vllm.py` serves
open-weight models behind an OpenAI-compatible vLLM endpoint, and
`modal/run_experiment_modal.py` runs episodes in-cloud against it. The
proposals explicitly planned it — $300–400 in credits, ~$80–150 planned spend —
for **self-hosted Qwen3.5-4B/9B on L40S (~$1.95/hr) as the "workhorse" model
and gpt-oss-20b on A100 as the second open model**. So the proposal's letter is
actually Modal-self-hosted Qwen + Sail DeepSeek; this selection instead uses
Sail-hosted Qwen3.6-35B-A3B (Sail doesn't host Qwen3.5-9B).

Decision points for Modal:

1. **Model fidelity vs. deadline risk.** Self-serving Qwen3.5-9B matches the
   proposal letter, but vLLM tool-call parsing (`--tool-call-parser hermes`) is
   explicitly unverified (2026-11-13 spec) and debugging it days before the
   Nov 19 freeze risks the whole schedule. The live smoke test should settle
   this quickly either way.
2. **Credit-pool diversification.** All spend in this selection lands on Sail.
   Modal credits are otherwise idle; if Sail tool-calling works, a reasonable
   compromise is Sail-hosted agents (this selection) and leave Modal as the
   documented fallback — or, if the team wants the proposal's exact Qwen3.5-9B,
   self-host it on Modal for one agent and accept the parser-verification step.
3. **Do not split a model across providers.** If any model runs on both Modal
   and Sail (same weights, different quantization/serving stack), treat them
   as different models in provenance; never compare or pool across them.

## Ollama subscription — considered and not adopted for experiment runs

An Ollama subscription can serve DeepSeek, Qwen, and Kimi families, so it was
evaluated as a cost-relief path. Findings (Ollama pricing/cloud docs, 2026-11-17):

1. **Ollama cloud is 3–5× *more* expensive than Sail for the same models.**
   kimi-k3.1-pro: $2.00/$10.00 per M tokens (Ollama) vs $1.20/$8.00 (Sail).
   deepseek-v4.1-flash: $0.30/$1.20 vs Sail's $0.07/$0.22. glm-5.3: $1.40/$4.40
   vs $0.50/$2.50. The $60/month Pro credits (~2 audits' worth of judge spend)
   don't offset this; the experiment is not subscription-shaped.
2. **No Qwen models in Ollama's cloud catalog at all** (verified via
   `ollama.com/api/tags`), so the primary agent model can't run there anyway.
3. **Concurrency 3 on the Pro tier** (10 on Max, $100/mo) — thousands of
   sequential multi-turn episodes would take impractically long even ignoring
   cost.
4. **Quality/integrity impact if used for experiment runs:** using Ollama
   *instead of* Sail for all runs of a model is methodologically clean
   (consistent provenance), but mixing the same model across Ollama and Sail
   within a comparison is not — different serving stacks/quantizations behave
   differently, and the comparator's provenance checks exist precisely to
   block that. Ollama cloud also lacks `tool_choice` and structured outputs;
   native tool calling is supported via `/v1/chat/completions`, so agents
   would technically run.
5. **Local Ollama (the free part of the subscription) has one legitimate role:**
   zero-credit harness debugging and smoke tests on her own hardware before
   touching paid credits. It is *not* suitable for recorded experiment runs:
   local hardware speed makes thousands of episodes impractical, and any
   quantized local model would be a third provenance variant. The test suite's
   FakeLLM already covers most of this, so the niche is small — e.g. eyeballing
   tool-call formatting against a real model without spend.

Net: keep Sail as the single experiment provider; use local Ollama only for
free eyeball testing if ever needed; do not route recorded runs through it.

## Confirmation still required (spend-gated, in order)

1. **Smoke test before the audit** (fractions of a cent): one Kimi judge call
   with a 20-paragraph pool prompt, verifying JSON-verdict parsing; one agent
   episode per agent model, verifying native tool calls parse and the harness
   sees them.
2. **Trial audit** (`--audit --n` small) to measure yield → size the real audit
   at `350 / observed_yield` per the spec.
3. If yield is unexpectedly low, suspect judge strictness first and compare a
   GLM-5.3 judge re-run on the *rejected* candidates before re-auditing blind.
