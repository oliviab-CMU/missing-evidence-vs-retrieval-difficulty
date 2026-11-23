# Production audit: reproduction

Produces the frozen dev/held-out pair sets under `src/data/audit_<ts>/`.
Results and decisions: [pilot_results/production-audit-2026-11-22.md](../pilot_results/production-audit-2026-11-22.md).

**Cost (measured 2026-11-22):** about $28 of Kimi-K3.1-Pro judge calls for
1,840 candidates at the 1024-token default. A larger token budget makes each
call cost more but removes truncation rejections; net cost is not measured.
**Runtime:** about 45 minutes of offline candidate building, followed by
several hours of judge calls. The first run took about 3 h before it was
stopped *(session notes)*.

## Prerequisites

- `.env` (the real environment overrides it):
  - `JUDGE_BASE_URL`, `JUDGE_API_KEY`, `JUDGE_MODEL`, `JUDGE_PRICE_IN`,
    `JUDGE_PRICE_OUT`.
  - **For future audits, set `JUDGE_MAX_TOKENS` explicitly.** The
    2026-11-22 run left it unset and got the 1024 default, which truncated 353
    verdicts. See the decision in the results doc. Until the judge cache
    stops caching truncations, a raised budget will not re-judge cached
    truncated prompts.
- MuSiQue source data in place (runbook step 0). Tests pass:
  `.venv/bin/python -m pytest tests/ -q`.

## Commands (as run on 2026-11-22)

```sh
python -m src.run_experiment --audit --workers 8     # --n defaults to 4000
# stopped by an external spend watcher at $25.09; resumed with:
python -m src.run_experiment --audit --resume-audit --workers 8
```

`--workers 8` is the runbook value. The value actually used was not recorded
(*assumed*).

## Verify

```sh
cat src/data/CURRENT_AUDIT                          # audit_20261122-035722
cat src/data/audit_20261122-035722/pairs_fingerprint.json
#   undersized: false; hard.shortfall: 0; note judge.max_tokens and audit_cost_usd
A=src/data/audit_20261122-035722
python -m src.pairs.inspect --pairs $A/dev_pairs.jsonl $A/heldout_pairs.jsonl \
  --audit-log $A/audit_verdicts.jsonl --out $A/construction_review.json --sample 15
```

Expected `pairs_fingerprint.json` `sha256`: `6380280b…`.

The construction review contains pair text, so it stays in the gitignored audit
directory. After freezing, the 30-pair manual audit (runbook step 3) is still
required before any claim.
