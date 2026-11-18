# Full harness episode smoke test — 2026-11-17

**Purpose:** verify the full ReAct loop (live endpoint ↔ tool registry ↔
evidence record ↔ forced stopping) end-to-end before any audit spend — the
offline suite uses FakeLLM and cannot verify live integration.

**Design:** one candidate pair built offline (no judge spend, seed 20261117),
available twin, **evidence policy** (the most complex: record reinjection,
progress-based stopping), `max_turns=8` per the difficulty-review decision.
One episode per agent model.

**Reproduce:** `PYTHONPATH=. python -X utf8 docs/execution_docs/harness_episode_smoke.py`

## Results

Pair p0000: *"When were the Olympic Games held in the city where Karel
Halir died?"* — gold **1936 Summer Olympics**, 20-paragraph pool.

| Model | Action | Turns | Tool calls | Tokens | Cost | Engagement |
|---|---|---|---|---|---|---|
| DeepSeek-V4.1-Flash-1017 | **exhausted** | 8 | 18 | 53,515 | $0.0043 | 0 relations, 0 links |
| GLM-5.3-Flash | **abstain (forced)** | 7 | 13 | 30,233 | $0.0027 | 2 relations, 0 links, stall at turn 7 |

Total spend: **$0.007**.

## Findings

### The loop works end-to-end (both models)

Tool calls parse and execute, searches return results, reads return text,
the evidence record reinjects and its tools work, forced stopping fires,
engagement telemetry records correctly. No harness-side integration bugs.

### Model-behavior difference is real and policy-relevant

- **DeepSeek searched 14 times across 8 turns but never read enough to
  answer and never used the evidence-record tools** — the episode ended
  `exhausted` at the turn cap. Turn traces show it searching repeatedly
  without reading (turns 3–4 and 6–7 are search-only).
- **GLM engaged with the evidence policy** (noted 2 relations, triggered
  progress-based forced abstention at turn 7 after stalling).

### Warnings for the pilot (not bugs)

1. **DeepSeek's zero engagement with `note_relation`/`link_passage` is an
   inertness risk** — exactly what the engagement metrics exist to detect
   (AGENTS.md). One episode is no evidence; if the pilot shows the same
   pattern across ~20 pairs, the evidence policy is inert *for this model*,
   and per the ablation spec ("Do not launch held-out runs with inert
   interventions") that blocks held-out for evidence×DeepSeek until
   addressed (prompt tweak or documented model-scope limitation).
2. **8 turns may be tight for a 20-paragraph pool** (DeepSeek exhausted at 8
   with an unfinished chain). This was the deliberate difficulty-vs-budget
   tradeoff from the difficulty review; the pilot will show whether
   exhaustion is systematic (floor risk) vs. one model's search-loop
   behavior. Watch `exhausted` rate per policy/model in the pilot.
3. **Token volume:** ~30–54k tokens per episode (record reinjection each
   turn) → real runs at ~$0.003–0.005/episode confirm the earlier cost
   estimates (~$15–25 for the full evaluation matrix).

## Adaptations

- 2026-11-17: created; `max_turns=8` per the difficulty-review decision
  (`model-fit-review-2026-11-17.md`).
- 2026-11-17: no code changes required — the harness performed correctly.
