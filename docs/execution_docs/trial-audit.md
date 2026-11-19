# Trial audit — how to reproduce

Reproduces: the trial `--audit` run and the judge-truncation diagnostics from
2026-11-17 (results: `docs/pilot_results/trial-audit-postmortem-2026-11-17.md`).

## Prerequisites

- `.env` filled per `.env_template` with a judge model configured
  (`JUDGE_BASE_URL`/`JUDGE_API_KEY`/`JUDGE_MODEL`). Current judge:
  moonshotai/Kimi-K3.1-Pro with `JUDGE_REASONING_EFFORT=high`,
  `JUDGE_MAX_TOKENS=2048`, `JUDGE_USE_MAX_COMPLETION_TOKENS=1`, temperature
  unset (Kimi fixes it at 1.0; the code omits the parameter).
- No wandb needed: `--audit` is an offline construction step.

## Command

```bash
# Trial: small n, exercises all four gates end-to-end.
# Writes src/data/audit_<UTC-ts>/ (a fresh version dir per run; the
# CURRENT_AUDIT pointer is repointed only after a successful write) plus
# rejected_pairs.json inside the version dir.
python -m src.run_experiment --audit --n 12
```

Each run writes a *new* versioned directory and repoints `CURRENT_AUDIT` —
runs never overwrite each other. A crashed run leaves the previous version
active. Inspect afterwards with:

```bash
python -m src.pairs.inspect
```

## Expected cost & runtime

Trial (n=12): ~$0.05–0.10 with the high-effort judge (~700–2000 completion
tokens per verdict; ~$0.004–0.008 per call at $1.20/$8.00 per 1M tokens).
Runtime: a few minutes, sequential calls.

## Judge-config diagnostics (what we ran to find the truncation)

One-off scripts against the judge endpoint, cheapest first — replaying a
single gate-1 prompt under different `max_tokens`/`reasoning_effort`:

```python
from openai import OpenAI
client = OpenAI(base_url=<JUDGE_BASE_URL>, api_key=<JUDGE_API_KEY>)
resp = client.chat.completions.create(
    model=<JUDGE_MODEL>, messages=[<gate-1 prompt>],
    temperature=0, max_tokens=<budget>, reasoning_effort=<effort>)
print(resp.choices[0].message.content)   # None => truncated thinking
```

Ladder we ran: (1024, unset) → (2048, unset) → (3072, unset) → (2048, low) →
(2048, medium) → (2048, high) → (6144, unset). Each single call costs
$0.004–0.08 depending on budget; total diagnostics ≈ $0.35.

## Adaptations

- **2026-11-17:** `JUDGE_REASONING_EFFORT=low` was set during diagnostics to
  bound Kimi's thinking, then **raised to `high`** after live evidence showed
  low/medium verdicts answer from world knowledge instead of the pool
  (parametric guessing), which would defeat gate-1's purpose. See the
  postmortem doc for the full ladder.
- **2026-11-17 (hardening):** judge requests moved from `json_object` to a
  strict `json_schema` requiring `evidence_quote`; verdicts with
  fabricated or answer-free quotes now fail offline. Temperature no longer
  sent (Kimi fixes 1.0); budget rides `max_completion_tokens`. Repro of the
  verification: see `docs/pilot_results/judge-hardening-2026-11-17.md`.
