# Model-fit / difficulty review — 2026-11-17

**Question (from Olivia):** are the flash-tier agent models
(DeepSeek-V4.1-Flash-1017, GLM-5.3-Flash) too strong for MuSiQue 2-hop — a
ceiling effect where everything is answered and abstained correctly, leaving
no cross-policy signal?

**Investigation:** subagent review combining published model-card/benchmark
evidence, a sample of the cached dataset, and the proposal's own risk plan.
Web search was partially unavailable during the review; benchmark evidence
came from model cards and arXiv directly. This is a reasoned projection —
empirical grounding comes from the full-context control and the pilot.

## Findings

### "Flash" is not small

- DeepSeek-V4.1-Flash: 763B-total sparse MoE (16B active decode), 1M context,
  agentic scores in the frontier class (Terminal-Bench 2.1 ≈ 90.6).
- GLM-5.3-Flash: 320B total / 18B active (Terminal-Bench 2.1 ≈ 84.3).
- Neither card publishes MuSiQue/HotpotQA or any abstention number — there
  is no public anchor for a ceiling forecast on this exact task.

### The axis under test is not saturated

- A 2026 1,000-question MuSiQue study ("Beyond Retrieval Failure") found that
  recovering unretrieved evidence for strong models drops wrong answers only
  sub-proportionally, because premature answers and premature abstentions
  rise — sufficiency judgment is the bottleneck, and sufficiency judgment is
  what this experiment measures.
- Separate 2026 work ("Dr. No") reports absent-answer detection remains
  limited on MuSiQue for current models.

### Dataset read (6 sampled pairs)

- 20 paragraphs, exactly 2 supporting, 18 distractors; support paragraphs
  are 660–1450 chars vs 4.8k–9.5k distractor text.
- Clean 2-hop Wikipedia chains ("When was the institute that owned The
  Collegian founded?" → 1960).
- Answers are short, famous, often-unaliased (dates, countries) —
  **memorization is a live confound** (quantified by the retrieval-off
  probe, `retrieval-off-probe-2026-11-17.md`).
- Gate 3 forces the distractor into BM25 top-5 of the bridge query — a
  genuinely adversarial retrieval setup, not random deletion.

### Verdict

**Moderate risk, asymmetric.** Available-twin accuracy will probably land
0.85–0.95 (ceiling on that side), but both-decisions saturation is unlikely
because sufficiency/abstention judgment is where capable models still fail.
The paired cross-policy statistic can survive a high baseline; it cannot
survive zero variance on both sides. A abstention-side ceiling is itself a
reportable finding per the proposal's risk plan ("prompted agents abstain
well already" → main positive result + utility sweep carries novelty).

## Pilot go/no-go criteria (decide BEFORE audit spend)

Pilot is n=20 pairs — a screen, not an estimate. Gate in order:

1. **Full-context screen first.** Available ≥ 0.90 and missing-refusal ≥ 0.90
   → model capable; proceed. Available ≤ 0.60 → STOP: missing-twin
   abstention would be pessimism, not recognition.
2. **Too easy → STOP, no audit.** Every policy: available ≥ 0.95 AND
   abstention ≥ 0.90; or joint both-twin ≥ 0.85 with max−min spread 0.
3. **Good signal → proceed.** Available 0.55–0.85, abstention 0.20–0.75,
   cross-policy joint-rate spread ≥ 0.15 (≥ 3 of 20 pairs), evidence policy
   not worst on available twins.
4. **Floor → change model/scaffold.** All policies < 0.30 available or
   < 0.10 abstention.
5. **Middle → proceed, reframe.** Available ≥ 0.90 with abstention
   0.30–0.80: abstention carries the signal; report accuracy as covariate.

## Adaptations (design tweaks adopted, all config-level)

1. **`max_turns` 15 → 8** for pilot runs (decided 2026-11-17, Olivia): the
   15-turn budget over a 20-paragraph pool permits near-exhaustive scanning,
   collapsing the task into "read everything." 8 turns keeps retrieval
   selective. Full evaluation turn budget: revisit after pilot telemetry.
2. **Pilot on the hard stratum first** where available (support rank ≥ 5):
   a uniform draw may contain only ~4 hard pairs, letting easy pairs set the
   ceiling estimate. (Requires the audit/fingerprint to exist; approximate
   with the retrieval-off probe + BM25 ranks before then.)
3. **Retrieval-off probe before any other spend** — running 2026-11-17, see
   `retrieval-off-probe-2026-11-17.md`.

## Sources

- [DeepSeek-V4.1-Flash model card](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash)
- [GLM-5.3-Flash model card](https://huggingface.co/zai-org/GLM-5.3-Flash)
- [arXiv MuSiQue multi-hop search](http://export.arxiv.org/api/query?search_query=all:%22MuSiQue%22+AND+all:%22multi-hop%22&sortBy=submittedDate&sortOrder=descending&max_results=10)
- [MuSiQue dataset paper](https://arxiv.org/abs/2108.00573)
