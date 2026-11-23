# Decision: truncation handling — 2026-11-22

**Status:** frozen; accepted by the team 2026-11-22 (see Implementation note)
**Question.** All 25 `error` episodes in the pilot are
`finish_reason='length'` on both attempts, concentrated in GLM's long
missing-twin episodes (mean 12.6 turns). Options were (a) bump the per-call
output cap (4096 → 8192), (b) score truncated episodes as neutral/excluded,
(c) keep scoring them as failures.

## Decision

**(a) + (c): raise the cap to 8192 and keep truncated episodes counted as
failures in the headline success rate.** Add an explicit `truncated` terminal
status beside `correct`/`incorrect` and report per cell
`correct / incorrect / truncated (output-cap)`. Any cap-free number on the
non-truncated subset is a clearly labelled sensitivity analysis only.

Treat the cap bump as a **diagnostic, not a presumed fix**: the replication
literature on output-cap artifacts finds caps explain only part of apparent
"reasoning failures," so after re-running we report whether the truncated
episodes vanished (capacity artifact) or merely lengthened (genuine behavior,
now measurable).

## Rationale

- **(b) is the wrong direction for this field.** Every benchmark checked that
  faces this problem keeps failed attempts inside the denominator and adds a
  cause-specific rate beside the success metric: AgentBench reports Context
  Limit Exceeded / Task Limit Exceeded as separate terminal states (Liu et al.,
  ICLR 2024, arXiv:2308.03688); OSWorld awards 0 only when the goal is
  neither achieved nor infeasibility correctly predicted — partial credit
  exists below full completion (Xie et al., 2024, arXiv:2404.07972); WebArena reports unachievable tasks as
  their own column (Zhou et al., 2023, arXiv:2307.13854); SWE-bench scores
  failed patches 0 and only excludes at dataset construction (Jimenez et al.,
  ICLR 2024, arXiv:2310.06770); MuSiQue itself gives a pair 0 points if either
  sufficiency call is wrong — no exclusion path (Trivedi et al., TACL 2022,
  arXiv:2108.00573). HopRefusalBench names our exact failure mode
  ("Search-Exhausted Halting", SEH) and publishes per-model rates rather
  than excluding it
  (Xie et al., 2026, arXiv:2608.01358 **[preprint]**).
- **Legitimate exclusions are of defective tasks, applied uniformly** — HAL
  excluded a whole scaffold after finding a bug (Kapoor et al., 2025,
  arXiv:2510.11977 **[preprint]**), and log-analysis work excluded flawed
  benchmark tasks (Kirgis et al., 2026, arXiv:2605.08545 **[preprint]**).
  Excluding one model's cap-limited episodes is structurally different and
  asymmetrically favors the long-episode cell.
- **The field's documented sin is over-leniency** — the Agentic Benchmark
  Checklist found benchmarks counting "an agent that does nothing" as
  successful (Zhu et al., 2025, arXiv:2507.02825 **[preprint]**); moving
  errored episodes out of the denominator pushes the same way.
- **(a) is well supported:** 4096 is below every provider default for these
  models (DeepSeek defaults 8K non-thinking; GLM allows up to 128K output;
  vendor docs prescribe raising `max_tokens` over retrying at the same cap —
  DeepSeek https://api-docs.deepseek.com/api/create-chat-completion, Anthropic
  stop-reasons docs). Budget-constrained-search results show multi-hop
  synthesis specifically benefits from 4k→16k completion budgets (McCleary &
  Ghawaly, 2026, arXiv:2603.08877 **[preprint]**).
- **But caps are contested as a full explanation:** Lawsen's comment on *The
  Illusion of Thinking* shows a low cap manufacturing spurious failures
  (arXiv:2506.09250 **[preprint]**); the follow-up replication finds output
  constraints explain only part of the collapse (Dellibarda Varela et al.,
  2025, arXiv:2507.01231 **[preprint]**). Hence: raise, re-run, observe.
- **Reporting template:** a structured count per failure category, as the
  benchmark-disclosure audit demands (Moghadasi & Ghaderi, 2026,
  arXiv:2605.21404 **[preprint]**); exclusions, if any, disclosed per-arm with
  reasons, CONSORT-style (Schulz et al., BMJ 2010,
  https://doi.org/10.1136/bmj.c332). At n=16 per cell, 25 episodes
  concentrated in one model's missing twins is too large a share for a
  re-scored headline to survive scrutiny.

## Not verified / caveats

- No verified numeric convention exists for output caps in ReAct harnesses;
  defaults observed range widely (smolagents 2048–4096, vendor defaults 8K+).
- AgentBoard's per-task turn caps are verified, but an explicit exclusion
  policy in it is **not** — do not cite AgentBoard for episode handling.
- GAIA exists but no step-limit or error-handling policy could be verified in
  it; do not cite GAIA for this decision.
- Whether GLM's long episodes are *caused* by the 4096 cap or merely
  correlated is empirically undetermined by any source read; only the
  diagnostic re-run can answer it.

## Implementation note 2026-11-22

Accepted by the team and implemented on `feat/pre-calibration-scoring` (spec
amendment 2026-11-22 §A).
- **Correction to the question above:** the pilot ran at **1024** output tokens
  (`run_config.max_tokens` in every `results/pilot/*.jsonl` row; `SAIL_MAX_TOKENS`
  was unset and the code default was 1024), not 4096. The bump is 1024 → 8192.
- `AGENT_MAX_TOKENS = 8192` in `src/agents/llm.py` is the default for
  `LLMConfig` and `<PREFIX>_MAX_TOKENS`; the judge builder keeps its own default.
  The value is recorded in `run_config.max_tokens` and run metadata.
- The harness ends an episode whose completion is cut off twice
  (`LLMTruncationError`) with action `truncated`. `classify_episode` scores it
  as category/status `truncated`, a failure under every rule, and reads legacy
  `error` rows with a `finish_reason='length'` reason the same way.
- It is not an infrastructure error: no abort streak, and `--compare` /
  `--calibrate` accept it. Real `error`s are still refused.
- A separate cost guard aborts a run after 10 consecutive truncated episodes
  (pilot maximum: 2), as a likely misconfigured cap. It writes
  `<results>.jsonl.invalid.json`, which `--compare` refuses. Individual
  truncated episodes are scored the same either way.
- Per cell: `status_counts` (`correct / incorrect / truncated / error`).
  The non-truncated subset is `sensitivity_non_truncated`, labelled as a
  sensitivity analysis.
- Re-scored pilot: 25 truncated episodes (22 on missing twins, 3 on available
  twins). See `docs/pilot_results/pre-calibration-scoring-2026-11-22.md`.
