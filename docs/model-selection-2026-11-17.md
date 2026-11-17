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

## Confirmation still required (spend-gated, in order)

1. **Smoke test before the audit** (fractions of a cent): one Kimi judge call
   with a 20-paragraph pool prompt, verifying JSON-verdict parsing; one agent
   episode per agent model, verifying native tool calls parse and the harness
   sees them.
2. **Trial audit** (`--audit --n` small) to measure yield → size the real audit
   at `350 / observed_yield` per the spec.
3. If yield is unexpectedly low, suspect judge strictness first and compare a
   GLM-5.3 judge re-run on the *rejected* candidates before re-auditing blind.
