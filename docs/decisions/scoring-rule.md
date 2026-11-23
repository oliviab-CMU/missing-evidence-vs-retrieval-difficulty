# Decision: scoring rule (strict vs lenient) — 2026-11-22

**Status:** frozen; accepted by the team 2026-11-22 (see Implementation note)
**Question.** Freeze the scoring rule before calibration. The pilot found a
strict-vs-lenient gap on available (answerable) twins only for GLM (~19% in
3 of 5 policies; `unsupported_answer` 2–3 per run), while DeepSeek is ≤6% in
4 of 5. No gap on missing twins (abstain is abstain).

## Decision

**Lenient (semantic equivalence) as the primary headline; strict as a
secondary reported everywhere; and the evidence-quote validator mandatory
under BOTH rules, so `unsupported_answer` still fails.**

Correctness and support are scored as **separate axes**:
- primary: correct answer (lenient/semantic equivalence);
- secondary (every table): strict/wording-exact score;
- support gate: the answer must be backed by the judge-validated evidence
  quote regardless of rule — a right answer with unsupported wording is a
  *support* failure, reported as such, not silently passed or failed.

## Rationale

- **A pure wording-strictness penalty is not the standard.** The
  answer-equivalence literature is convergent that strict lexical matching
  under-scores semantically correct answers: Bulian et al. (EMNLP 2022,
  arXiv:2202.07654) show token-level EM/F1 "do not distinguish between
  significant and insignificant span differences" and define an asymmetric
  equivalence (equivalent-or-better passes; *extra irrelevant* content
  fails); SAS (Risch et al., MRQA 2021, arXiv:2108.06130) — lexical metrics
  cause "treating correct answers as false"; Si et al. (EMNLP 2021,
  arXiv:2109.05289) — alias expansion raises exact match on all datasets;
  PEDANTS (Li et al., Findings EMNLP 2024, arXiv:2402.11161) — trained
  matchers beat EM and stay interpretable. MuSiQue itself scores answer
  **F1**, not EM (Trivedi et al., TACL 2022, arXiv:2108.00573).
- **But "correct yet unsupported" is a real, separately-scored failure in
  the field** — lenient scoring must not erase it. GAIA grades by
  deterministic normalized quasi-exact match (Mialon et al., 2023,
  arXiv:2311.12983 **[preprint]**); τ-bench's reward hard-requires
  "all necessary information" (Yao et al., 2024, arXiv:2406.12045
  **[preprint]**); Agent-as-a-Judge uses "explicit, binary" per-requirement
  rubrics (Zhuge et al., 2024, arXiv:2410.10934 **[preprint]**); and the
  support-verification line scores support as its own axis — ALCE citation
  recall/precision (Gao et al., EMNLP 2023, arXiv:2305.14627), FActScore
  (Min et al., EMNLP 2023, arXiv:2305.14251), Ragas faithfulness (Es et al.,
  2023, arXiv:2309.15217 **[preprint]**). **GLM's `unsupported_answer`
  pattern is exactly this axis** — the pilot's signal survives under this
  decision instead of being scored away.
- **Judge-bias literature cuts against both pure poles.** Lenient judges are
  inflated by verbosity and adversarial persuasion (Zheng et al., NeurIPS
  2023, arXiv:2306.05685; Hwang et al., 2025, arXiv:2508.07805
  **[preprint]**) and by confident hedging; judges show "a notable lack of
  robustness in the presence of epistemic markers" (Lee et al., NAACL 2025,
  arXiv:2410.20774) — wording alone is a noisy signal under either rule.
  Documented leniency is a known judge failure mode (Thakur et al., GEM²/ACL
  2025, arXiv:2406.12624). This is why correctness and support are separate
  axes rather than one blended judgment.
- **Dual reporting is the expected shape.** SQuAD EM+F1 (Rajpurkar et al.,
  EMNLP 2016, arXiv:1606.05250), HELM's multi-measure reporting (Liang et al.,
  TMLR 2023, arXiv:2211.09110), and Length-Controlled AlpacaEval's
  raw-plus-debiased pair (Dubois et al., COLM 2024, arXiv:2404.04475) all
  report a strict and a soft number together.
- **Validation obligations before calibration** (from the judge-validity
  literature): freeze the rubric text; report judge self-consistency; do a
  human spot-check; treat the strict/lenient gap itself as a
  measurement-robustness result to report (cf. FormatSpread ranges, Sclar et
  al., ICLR 2024, arXiv:2310.11324). Our judge-validity census
  (`judge-validity-census-2026-11-19.md`) is the in-house part of this.

## Caveats / not verified

- Agent-as-a-Judge, Hwang, Ragas, SimpleQA, Schroeder & Wood-Doughty, PoLL,
  and the Judge Reliability Harness are arXiv-only; no decision rests on
  them alone.
- GAIA's scorer *code* could not be fetched (404s); only the paper's
  "quasi exact match" description is cited.
- The Judge Reliability Harness citation (arXiv:2603.05399) was verified via
  the arXiv API as a 2026 workshop preprint only.

## Implementation note 2026-11-22

Implemented on `feat/pre-calibration-scoring` (spec amendment 2026-11-22 §C).
**Team interpretation (decided 2026-11-22):** the evidence-quote validator in
this decision belongs to the audit judge. Agent episodes produce no evidence
quote, so for agent scoring the "support gate" is the **separate support axis**
given by the existing evaluation-only telemetry `retrieval.all_present_support_read`
(the agent read every support paragraph present in its pool). The team chose
this interpretation. Support is reported beside correctness and is never folded
into headline success.
- **Primary = lenient:** `Outcome.success` = `answers_match` OR
  `answers_match_lenient` with the default bidirectional direction (unchanged).
  The OR only keeps exact one-character answers, which the containment guard
  skips, passing; it affects 0 pilot episodes.
- **Secondary = strict:** `Outcome.success_strict`, with `*_strict` keys in
  `aggregate`, `--compare`, calibration tables and wandb. Unsuffixed keys are
  lenient. Available answers that match only leniently get category
  `correct_lenient_only`.
- **Support axis:** `support.correct_and_support_read` and `..._strict` (k/n)
  and `correct_with_support_read_rate(_strict)`. Evaluation-only; never enters
  a prompt.
- Defaults switched: `cross_policy_ci` / `joint_policy_ci` default metric,
  `--compare` headline keys, the calibration selection objective
  (`selection.json: primary_metric`), wandb summary and `render_trace`.
- Lenient direction: 0 of 176 answered available pilot episodes change outcome
  under `require_gold_in_pred=True`, so the direction does not matter on the
  pilot.
- Re-scored pilot (lenient vs strict joint rate): GLM gains 0.06–0.19 in 5 of 6
  cells; DeepSeek gains 0–0.06. See
  `docs/pilot_results/pre-calibration-scoring-2026-11-22.md`.
