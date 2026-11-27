# Held-out matrix: paired comparisons, Holm, analysis, spend (2026-11-26)

## Purpose

This doc completes steps 9–10 of the plan in [findings.md](../findings.md).
Olivia ran nine held-out runs (PR #34). This doc tests each policy against
standard on the same model, paired by question. Holm corrects within each
model. It also records the descriptive E5.1/E5.2 analysis, the trace review of
the one anomaly, and the spend. Everything here is offline, $0, and reproduced
by the commands in
[execution_docs/heldout-analysis.md](../execution_docs/heldout-analysis.md).

## Design

- **Pairs:** 250 held-out pairs, `pairs_sha256` 7f2990d934b8.
- **Code:** `code_sha256` 5e4d4255bc31 in all nine runs, the same as calibration.
- **Settings:** turn cap 15, agent output cap 8192.
- **Frozen values:** evidence_patience 6 and confidence_threshold 0.5 on both
  models (set by the calibration freeze).
- **Arms:** both models ran standard, evidence, evidence_record and
  confidence. GLM also ran standard at `--max-turns 8`.
- **Tests:** each arm is compared with standard on the same model
  (`--compare`). The primary test is mid-p McNemar on the joint
  both-decisions outcome, lenient rule. Effect sizes are Newcombe risk
  differences (RD).
- **Holm families:** 3 contrasts per model, as pre-registered. Strict
  p-values get their own separate Holm adjustment (secondary).
- **8-turn run:** `--compare` refuses it against standard because
  `max_turns` differs (`incompatible comparison configurations: max_turns`).
  This is by design, so the run is reported descriptively only.
- **Infrastructure:** no run had episode errors or ABORTED/INVALID markers.

## Results [measured]

Outputs: `results/compare/*_vs_standard.json` (6 files),
`results/contrasts/holm_heldout_<model>.json` (2 files).

| Model | Arm | Joint lenient (vs standard) | RD lenient [95% CI] | Holm p lenient | RD strict | Holm p strict | RD missing twin | RD available twin |
|---|---|---|---|---|---|---|---|---|
| DeepSeek | **evidence** | 0.876 (0.788) | **+0.088** [0.048, 0.131] | **4.6e-5** | +0.080 | 0.004 | +0.088 | 0.000 |
| DeepSeek | evidence_record | 0.840 | +0.052 [0.014, 0.092] | 0.013 | +0.052 | 0.032 | +0.056 | −0.004 |
| DeepSeek | confidence | 0.796 | +0.008 [−0.037, 0.054] | 0.73 | +0.020 | 0.41 | +0.020 | −0.012 |
| GLM | **confidence** | 0.848 (0.676) | **+0.172** [0.112, 0.232] | **7.2e-8** | +0.100 | 8.2e-4 | +0.200 | −0.024 |
| GLM | evidence | 0.744 | +0.068 [−0.002, 0.137] | 0.057 | +0.024 | 0.46 | +0.108 | −0.032 [−0.065, −0.003] |
| GLM | evidence_record | 0.448 | **−0.228** [−0.299, −0.153] | 1.3e-8 | −0.156 | 2.6e-5 | −0.228 | −0.004 |

How each missing twin ended (E5.1, `results/analysis/heldout_20261126/`;
n = 250 per cell):

| Model | Arm | Correct abstention | Unsupported answer | Turn cap reached | Output truncated |
|---|---|---|---|---|---|
| DeepSeek | standard | 206 | **36** | 8 | 0 |
| DeepSeek | evidence | 228 | 19 | 2 | 1 |
| DeepSeek | evidence_record | 220 | 19 | 9 | 2 |
| DeepSeek | confidence | 211 | 33 | 6 | 0 |
| GLM | standard | 176 | 16 | **54** | 4 |
| GLM | evidence | 203 | 4 | 40 | 3 |
| GLM | evidence_record | 119 | 5 | **124** | 2 |
| GLM | confidence | 226 | 11 | 10 | 3 |
| GLM | standard @ 8 turns | 80 | 7 | **162** | 1 |

Coverage loss on available twins (forced abstentions, out of 250): GLM evidence
8 and GLM confidence 7. Every other arm had 0–1.

**Difficulty (descriptive, E5.2).** On the 63 hard pairs, GLM confidence is
+19.0 pp vs standard [6.9, 30.8] and GLM evidence_record is −25.4 pp
[−38.4, −10.7]. These match the direction of the overall effects.

**Memorization covariate (descriptive; DeepSeek only,
`results/analysis/heldout_20261126_cb_deepseek/`).** DeepSeek's evidence gain
is +11.1 pp [5.1, 17.2] on the 144 pairs it does not know closed-book. On the
106 pairs it does know, the gain is +5.7 pp [0.0, 12.2]. Standard already
reaches 89.6% on the known pairs, so this stratum has little room to improve.
The GLM covariate is **blocked**: `src.eval.analysis` refuses GLM's
closed-book file because it has 2 error rows (p0145, p0550). Unblocking it
needs the open team decision (findings step 3).

## Trace review: GLM evidence_record

**Hypothesis tested:** keeping the record uses up GLM's turns (bookkeeping
overhead). **Verdict: not supported.** The counts below are [measured] with
`docs/execution_docs/heldout_trace_tally.py`, using missing twins only.

- **Record calls are few and early.** GLM evidence_record makes about 3 record
  calls per episode. In 94/124 turn-cap episodes, the last record call is at
  turn 2–4. In those episodes, 78% of all tool calls are searches, 13% are
  reads and 9% are record calls.
- **GLM abstains only after flagging a gap.** All 119/119 GLM evidence_record
  abstentions called `flag_unresolved` first, and 118/124 turn-cap episodes
  never flagged. The code does not require this: `abstain` works without a
  flag (`src/env/tools.py`). DeepSeek shows the same tie (220/220 abstentions
  flagged), but it almost always flags.
- **Without a flag, GLM loops on searches.** 71/124 GLM evidence_record turn-cap
  episodes repeat an identical turn within their last 3 turns, against 5/54
  for GLM standard. The neutral note that marks a repeated search does not
  break the loop.
- **evidence_record reads less than standard.** Its turn-cap episodes read 4.1
  distinct passages on average, against 7.9 for standard's. Standard often
  reads a batch of the remaining passages and then abstains.
- **The flips mostly go one way.** In 78 pairs, standard abstained on the
  missing twin and evidence_record hit the cap. In 19 pairs it went the other
  way.
- **Trace examples:**
  - p0450: record work is finished by turn 3. Turns 4–15 are searches, with
    the same query pairs repeated word for word. Standard read paragraphs 5–19
    and abstained.
  - p0489: GLM noted only hop 1, so the record showed no unresolved
    relations. It then repeated query pairs until the cap.
  - p1358: the searches drift off topic.

**Reading [interpretation; the causal link is assumed, not tested].** The
record prompt says "use the record when deciding whether to answer or
abstain". GLM appears to make flagging a gap its trigger for abstaining. When
it never flags, or notes too few relations for a gap to show, it searches
without a stopping rule until the cap. DeepSeek flags reliably, so the same
prompt does not hurt it. The `evidence` arm forces a stop in exactly this
situation, which fits GLM evidence doing much better than
evidence_record: 40 turn-cap hits against 124.

## Interpretation

- **The hypothesis holds on both models, through different arms.** The best
  arm beats standard on the joint outcome after Holm: DeepSeek evidence
  (+8.8 pp) and GLM confidence (+17.2 pp). Both also hold under the strict
  rule. Almost all of the gain comes on missing twins. Available-twin success
  changes by at most 3.2 pp.
- **The models fail missing twins in different ways, and each fix targets one
  of them.** DeepSeek's failure is answering without evidence (36/250 under
  standard; closed-book shows many of these are prior knowledge). The evidence
  gate halves it. GLM's failure is reaching the turn cap without deciding
  (54/250). The confidence gate cuts this to 10. A gate helps a model only if
  it targets that model's failure mode. This is *interpretation*, consistent
  with the calibration trace review; it is not a tested contrast.
- **evidence_record without forced stopping hurts GLM** (−22.8 pp). The cost is
  almost entirely turn-cap hits on missing twins, not wrong answers. The cause
  is not bookkeeping overhead. GLM seems to abstain only after flagging a gap,
  and without a flag it loops on searches until the cap (see the trace
  review).
- **GLM evidence is not significant** after Holm (p = 0.057 lenient). It gains
  on missing twins (+10.8 pp) but loses a significant 3.2 pp on available twins
  (forced abstentions).
- **The 8-turn cap is the wrong setting for GLM.** At 8 turns, 162/250 missing
  twins reach the cap, which supports the frozen cap of 15. This is
  descriptive only, because `--compare` cannot pair runs with different caps.

## Spend

`python -m src.eval.cost results/*_heldout_*.jsonl`. Each run's total is the sum
of its `episode_cost_usd`.

| Run | $ |
|---|---|
| DeepSeek standard / evidence / evidence_record / confidence | 1.16 / 1.46 / 1.57 / 1.36 |
| GLM standard / evidence / evidence_record / confidence | 1.35 / 1.39 / 2.01 / 0.96 |
| GLM standard @ 8 turns | 0.65 |
| **Total (9 runs, 4,500 episodes)** | **$11.90** |

This doc's comparisons, Holm adjustment, analysis and trace review cost $0.
The runbook projected $10–20 for the matrix.

## Adaptations

- **2026-11-26: The analysis ran without the GLM memorization covariate.** The
  tool refuses the GLM closed-book file (2 error rows) on purpose, so the
  covariate waits on the team decision about p0145/p0550. I did not edit the
  tool or the file. The DeepSeek covariate ran as a separate DeepSeek-only
  analysis directory.
- **2026-11-26: The 8-turn ablation is descriptive.** `--compare` requires
  matching `max_turns`, so the run has no paired test and is not in any Holm
  family. This matches the pre-registration, where the cap probe is not one of
  the 3+3 contrasts.
