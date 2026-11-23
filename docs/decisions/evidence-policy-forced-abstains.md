# Decision: evidence-policy forced abstains — 2026-11-22

**Status:** frozen; accepted by the team 2026-11-22 (see Implementation note)
**Question.** The evidence policy's forced stop fires prematurely on
answerable twins (~4/16, both models); `evidence_record` showed zero forced
abstains on DeepSeek, suggesting the record rendering matters. Keep, fix, or
drop the evidence vs evidence_record contrast, and how should forced
abstains be scored?

## Decision

1. **Keep the contrast** — it is the one condition that appears to suppress
   misfires, and the literature treats its blind spot (gate calibration) as
   an open measurement target.
2. **Fix the reporting before trusting the effect:** score a forced abstain
   on an answerable twin as a **coverage loss, its own outcome category** —
   never folded silently into accuracy. Per cell report four numbers:
   (i) answer accuracy on answerable twins; (ii) correct-abstain rate on
   missing twins; (iii) forced-abstain rate on answerable twins, with CI;
   (iv) a joint capability/reliability scalar (RA-F1-style harmonic mean or
   Effective Reliability) **alongside** the split, never instead of it.
   Use Selective Prediction Recall (fraction of originally-answerable items
   still answered) as the named misfire metric.
3. **Do not yet credit evidence_record's advantage to the mechanism.** It
   changes *rendering*, a documented confound. Before attribution: re-run
   render-controlled with adequate n, report effect sizes with CIs, and add
   item-level analysis showing the stop responds to the stated evidence
   condition rather than to prompt format. Until then the advantage is
   reported as an observed contrast, not a mechanism claim.

## Rationale

- **Every framework with a support gate reports the false-abstain direction
  as its own number.** AbstentionBench adds precision "to account for
  over-abstention" and F1 to balance it (Kirichenko et al., 2025,
  arXiv:2506.09038 **[preprint]**); the TACL abstention survey pairs
  false-answering (URUP) with false abstention (ARSP) plus coverage metrics
  and says "no single metric captures all aspects" (Wen et al., TACL 2024,
  arXiv:2407.18418); XSTest reports safe-prompt refusal rate as its own
  measure, separate from unsafe-prompt refusal
  (Röttger et al., NAACL 2024, arXiv:2308.01263); OR-Bench likewise reports
  over-refusal on benign prompts as its own number (Cui et al., ICML 2025,
  arXiv:2405.20947); BLINDSPOT makes "Over-Refusal" one of five trajectory
  labels (Asif et al., 2026, arXiv:2609.16305 **[preprint]**).
- **~4/16 misfires is expected behavior for a hard threshold, not a broken
  arm.** The reject tradeoff is classical (Chow, IEEE TIT 1970,
  https://doi.org/10.1109/TIT.1970.1054406); selective prediction
  formalizes it as a risk–coverage point (Geifman & El-Yaniv, NeurIPS 2017,
  arXiv:1705.08500). The question is where the operating point sits, not
  whether to keep the gate.
- **The canonical fix direction is "demand more evidence before abstaining"**
  — exactly what the record plausibly does. ReCoVERR recovers "up to 20%
  more questions" by gathering evidence instead of abstaining (Srinivasan
  et al., Findings ACL 2024, arXiv:2402.15610); sufficient-context work
  gates on sufficiency before answering (Joren et al., 2024,
  arXiv:2411.06037 **[preprint]**; Chen et al., 2026, arXiv:2609.37469
  **[preprint]**, which judges sufficiency before any answer exists). Post-hoc trigger mitigation is an accepted iteration route
  (Yuan et al., 2025, arXiv:2510.08158 **[preprint]**).
- **But the render confound is documented:** a 2026 study found an apparent
  gain of 0.182 where "the fine-grained mechanism residual is
  indistinguishable from zero" and concludes "evaluations should hold render
  fixed" (Jiang et al., 2026, arXiv:2607.16019 **[preprint]**). With n=16
  and zero misfires, evidence_record's advantage is not yet attributable.
- **The closest precedents support keeping abstention scored in-denominator:**
  SQuAD 2.0 gives abstention on an answerable item 0 (Rajpurkar et al., ACL
  2018, arXiv:1806.03822); MuSiQue's own twin design pairs answerable and
  unanswerable instances and scores them jointly with 0 credit for a wrong
  sufficiency call (Trivedi et al., TACL 2022, arXiv:2108.00573); a 2026
  MuSiQue search-agent paper reports Acc / Refuse rate / RA-F1 by
  configuration on MuSiQue (Appendix F)
  (Zhang et al., 2026, arXiv:2607.10738 **[preprint]**).
- **Off-the-shelf groundedness metrics don't cover this:** AIS measures
  support independent of correctness and has no refusal score (Rashkin et
  al., 2021, arXiv:2112.12870); attributed QA separates EM from attribution
  but defines no abstention category (Bohnet et al., 2022, arXiv:2212.08037
  **[preprint]**); ALCE assumes every sentence is worth citing (Gao et al.,
  EMNLP 2023, arXiv:2305.14627); Self-RAG's IsSup flag is the closest
  structural analog to our forced stop and reports no misfire rate (Asai et
  al., 2023, arXiv:2310.11511) — which is precisely the gap our contrast
  measures.
- **Near-miss context is where gates misfire by design:** frozen-RAG models
  abstain reliably on missing evidence but still answer 41.6% of misleading
  near-miss questions; tightening the gate "discards many correct answers"
  (Setiawan, AACL-IJCNLP 2026, arXiv:2608.22228). Our twins
  are deliberately near-miss, so the misfire rate is itself a finding, not a
  nuisance.

## Caveats / not verified

- Most decision-relevant recent abstention papers (AbstentionBench, BLINDSPOT,
  RINSE, Setiawan, Jiang, Zhang/AWA-RL, Sato et al.) are arXiv preprints;
  the core decisions also rest on peer-reviewed anchors (SQuAD 2.0, MuSiQue,
  Chow, Geifman & El-Yaniv, ReCoVERR, OR-Bench, XSTest, the TACL survey).
- Chow 1970's reject-function quote is from the abstract only (IEEE Xplore
  body did not render).
- Sato et al. (arXiv:2609.01687) — the closest paper to our setting
  (MuSiQue, selective answering) — reports unsupported-answer rate but no
  misfire number; cited as a gap, not a template.

## Implementation note 2026-11-22

Accepted by the team and implemented on `feat/pre-calibration-scoring` (spec
amendment 2026-11-22 §B). Point 1 (keep the contrast) needs no code change.
- The harness already recorded forced stops as `engagement.forced_abstain`.
  New tests confirm that the agent's own terminal action on the same turn still
  wins, for both the evidence and the confidence stop.
- `classify_episode`: a forced abstention on an available twin is category
  `forced_abstention`; a voluntary one stays `premature_refusal`
  (`premature_abstention` in wandb). A forced abstention on a missing twin stays
  `correct_abstention`, flagged `Outcome.forced_stop`.
- `aggregate()["selective"]` reports (i) `answer_accuracy` (lenient,
  in-denominator, plus `_strict`), (ii) `correct_abstain`, (iii) `forced_abstain`,
  and (iv) `selective_prediction_recall`, each as k/n with an `interval` slot for
  the Wilson CI, plus (v) `joint_harmonic_mean` (RA-F1-style; plus `_strict`)
  alongside the split.
- Point 3 (render-controlled re-run before crediting evidence_record) is a run
  design item and is not implemented here.
- Re-scored pilot: `forced_abstention` is 4/16 on both evidence cells and 0 on
  every other cell.
