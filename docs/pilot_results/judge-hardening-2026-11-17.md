# Judge hardening — strict schema, evidence-quote validator, API compliance

**Date:** 2026-11-17
**Status:** implemented + live-verified (Phase 0–2 of the verification protocol)
**Spend:** ~$0.11 live verification (2 + 9 gate-1 calls at high effort)

## Purpose

Follow-up to [trial-audit-postmortem-2026-11-17.md](trial-audit-postmortem-2026-11-17.md).
A judge-avenue review (2026-11-17) recommended against swapping the judge
model and for hardening the existing one: (1) strict `json_schema` instead of
`json_object`, (2) an offline evidence-quote validator as the anti-parametric
backstop, (3) two API-compliance fixes from Sail's reference docs — Kimi
K3.1-Pro fixes temperature at 1.0 (do not pass it), and `max_tokens` is
deprecated in favor of `max_completion_tokens`.

## What was implemented

1. **Strict gate schema** (`LLMJudge.GATE_SCHEMA` in `src/run_experiment.py`):
   `derivable`, `answer`, `evidence_quote` are all required, no additional
   properties, `strict: true`. Prompts (`GATE1_SYS`/`GATE2_SYS`) now demand
   a verbatim pool span containing the answer when — and only when —
   `derivable` is true, and instruct the judge to judge ONLY from the pool.
2. **Offline evidence-quote validator** (`validate_evidence_quote` +
   gate-check updates in `src/pairs/audit.py`): a `derivable=true` verdict
   now fails the gate when its quote (a) is missing, (b) appears nowhere in
   the pool (normalized whitespace/case comparison — fabricated citation),
   or (c) does not contain the stated answer. Gate-2 `derivable=true`
   claims get the same scrutiny; `derivable=false` needs no quote.
3. **Temperature omission** (`src/agents/llm.py`): `temperature=None` omits
   the parameter entirely. The judge config defaults to None (Kimi fixes it
   at 1.0); `JUDGE_TEMPERATURE` set overrides. Agent configs unchanged
   (still default 0.0).
4. **`max_completion_tokens` opt-in** (`use_max_completion_tokens`): sends
   the modern parameter instead of `max_tokens`, never both. Opt-in via
   `JUDGE_USE_MAX_COMPLETION_TOKENS=1` (set in `.env`/`.env_template`).

**Honest scope note:** the validator deterministically catches answer
fabrication (the "Sophia Akuffo" shape — answer absent from the pool, no
valid quote can contain it). It does NOT catch relation-level
insufficiency (the "Barbara Marx" shape — the name appears in the pool via
an unrelated paragraph, so a quote containing it passes the check while the
spouse relation is unsupported). Relation-level sufficiency remains the
high-effort judge's job; the validator is a backstop, not the whole gate.

## Live verification (2026-11-17, Phases 0–2)

**Phase 0 (free):** the two known parametric failure shapes are now unit
tests (`test_validate_evidence_quote_rejects_fabrication`,
`test_gate1_rejects_quote_without_answer`) — the validator rejects both
deterministically.

**Phase 1 (2 calls, ~$0.02):** strict schema + `max_completion_tokens` +
temperature omission all accepted by the live Kimi endpoint. Both gate-1
verdicts schema-valid, non-empty, quotes verified in-pool offline.

**Phase 2 (9 calls, ~$0.09):** verdict stability under Kimi's fixed
temperature-1.0 sampling, 3 repeats × 3 pairs:

| Pair | Verdicts | Stable |
|---|---|---|
| p0000 | true (quote ok, answer ok) ×3 | yes |
| p0003 | false, false, true (quote ok) | **no** |
| p0006 | false ×3 | yes |

p0003 is genuinely derivable (gold "Roger Williams" supported by the pool's
History of Rhode Island paragraph) — the two `false` runs were judge errors.
Implication: per-verdict stability is high but not perfect at temp 1.0;
flips surface as explicit gate-1 rejections (with reason + raw verdict
preserved), and the audit's retry loop re-judges with a fresh distractor.
A `false` flip on a derivable pair costs a candidate (yield hit), not
correctness: a wrong `true` would need a valid in-pool quote containing a
matching answer, which the validator now checks.

**Phase 3 (Gemma probe) skipped:** not needed — no model swap under
consideration.

## Adaptations

- **2026-11-17:** judge request changed from `json_object` to strict
  `json_schema` with `evidence_quote` required; offline validator added;
  `temperature=0` no longer sent for the judge (Kimi fixes it at 1.0);
  `JUDGE_USE_MAX_COMPLETION_TOKENS=1` opts into the modern budget parameter.
  Reason: judge-avenue review found no better disjoint-family model on Sail
  and identified parametric guessing as the core risk; hardening the
  existing judge is the lowest-risk pre-deadline move.

## Open items

- Selective 3-vote re-judging for gate-1-rejected pairs (~$0.03/pair) is an
  option if the trial re-run shows a high gate-1 rejection rate on
  borderline pairs; not built speculatively.
- If Sail ever rejects the strict schema for Kimi mid-run, the fallback is
  `{"type": "json_object"}` (the prompts still demand the quote; the
  validator still checks it offline).
