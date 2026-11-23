# Decision: engagement thresholds & statistics — 2026-11-22

**Status:** frozen; accepted by the team 2026-11-22 (see Implementation note)
**Two questions.** (A) Freeze engagement floors (`relation_engaged_rate`
≥ 0.5, `report_turn_rate` ≥ 0.8)? (B) What statistical reporting is
appropriate at our scale (workshop-level, ~16–200 pairs/cell)?

## Decision A: keep the floors, reframe as pre-registered bounds

**Keep 0.8 for `report_turn_rate`, 0.5 for `relation_engaged_rate`, but stop
describing pilot 1.0-vs-threshold as "pass/fail."** Instead:

1. Report each rate with a Clopper–Pearson one-sided 95% lower bound,
   per cell and **pooled**. At 16 episodes/cell an observed 1.0 has a
   one-sided 95% lower bound of 0.83 (two-sided 0.79) — per cell it does
   **not** certify 0.8; pooled across 10 cells (n=160) the bound is 0.98,
   which certifies it comfortably. **Make the claim at the pooled level;
   report per-cell 1.0 as feasibility, not certification.**
2. Do **not** use engagement as an exclusion criterion. Analyze
   as-assigned (intention-to-treat); an engaged-only analysis is a
   sensitivity check (Hollis & Campbell, BMJ 1999,
   https://doi.org/10.1136/bmj.319.7211.670).
3. Do not argue from the pilot's point estimates (Leon, Davis & Kraemer,
   J. Psychiatr. Res. 2011, https://doi.org/10.1016/j.jpsychires.2010.10.008:
   a pilot "does not provide a meaningful effect size estimate"; Kraemer et
   al., Arch. Gen. Psychiatry 2006,
   https://doi.org/10.1001/archpsyc.63.5.484).
4. Defend 0.5/0.8 as **pre-registered conservative floors**, not as a
   literature convention — no primary source for a universal 80%/60%
   fidelity cutoff could be verified (flagged below). The freeze itself is
   the preregistration move (Nosek et al., PNAS 2018,
   https://doi.org/10.1073/pnas.1708274114; Simmons et al., Psych. Sci.
   2011, https://doi.org/10.1177/0956797611417632).

**Framing for the paper:** these are *implementation-fidelity / adherence*
measures (Carroll et al., Implementation Science 2007,
https://doi.org/10.1186/1748-5908-2-40; Bellg et al., Health Psychology
2004, https://doi.org/10.1037/0278-6133.23.5.443) — behavioral and
trace-derived rather than asked-of-the-model, which is the less-problematic
check style (Hauser et al., Frontiers in Psychology 2018,
https://doi.org/10.3389/fpsyg.2018.00998) and matches the
validate-before-implement pattern our audit stage performs (Chester & Lasko,
Perspectives on Psych. Science 2021,
https://doi.org/10.1177/1745691620950684). `report_turn_rate` (did it emit a
report) is a weaker check than `relation_engaged_rate` (did it query the
bridge) because stated reasoning can be unfaithful (Turpin et al., NeurIPS
2023, arXiv:2305.04388; Lanham et al., 2023, arXiv:2307.13702
**[preprint]**) — say so explicitly.

## Decision B: statistics

1. **Per-cell rates with Wilson 95% CIs** — Wilson (or Jeffreys) is the
   recommendation at small n (Brown, Cai & DasGupta, Statistical Science
   2001, https://doi.org/10.1214/ss/1009213286; cf. Agresti & Coull 1998,
   https://doi.org/10.1080/00031305.1998.10480550). No Wald intervals.
   This also satisfies ACL's responsible-NLP checklist item C3, which
   requires error bars and offers Clopper–Pearson intervals as one option
   (https://aclrollingreview.org/responsibleNLPresearch/).
2. **Primary test: exact + mid-p McNemar on the twin pair** (the 2×2 of
   original-correct × twin-abstained per pair), leading with mid-p at small
   n because the exact conditional test is overly conservative (McNemar,
   Psychometrika 1947, https://doi.org/10.1007/bf02295996; Fagerland,
   Lydersen & Laake, BMC Med. Res. Methodology 2013,
   https://doi.org/10.1186/1471-2288-13-91). Paired, question-level
   inference is the explicit recommendation of Miller's error-bars paper
   (arXiv:2411.00640); clustered SEs can be >3× naive.
3. **Effect size: paired risk difference with a Newcombe interval**
   (Statistics in Medicine 1998; Agresti & Min 2005,
   https://doi.org/10.1002/sim.1781 as the clean-DOI alternative).
4. **No t-tests on binary outcomes** — t-testing categorical outcomes is
   classified as misuse; at small n, Dror et al.'s decision tree recommends
   bootstrap or randomization tests, with paired bootstrap as our
   robustness line only (Dror,
   Baumer, Shlomov & Reichart, ACL 2018, https://aclanthology.org/P18-1128/;
   paired-bootstrap precedent: Koehn, EMNLP 2004,
   https://aclanthology.org/W04-3250/).
5. **Multiplicity: Holm across the 8 policy-vs-standard contrasts** (Holm
   1979 — see verification caveat below; Benjamini & Hochberg 1995,
   https://doi.org/10.1111/j.2517-6161.1995.tb02031.x if the grid is framed
   exploratory).
6. **State the MDE.** McNemar power (α=.05, two-sided), stated for the
   **mid-p** test we lead with (exact-test power is lower): at 16
   pairs/cell only large strongly-directional effects are detectable
   (π_d≈0.30 with 85% of discordant pairs favoring the intervention →
   ≈0.24 power; 32 pairs → ≈0.60; exact-test ≈0.12 / ≈0.49). Effects where
   ~65% of discordant pairs favor the intervention need n≈100 for 80%
   power (mid-p) — near the edge of budget. Wilson half-width at p=.5:
   ±0.220 at 16 pairs, ±0.164 at 32, ±0.077 at 160, ±0.069 at 200. The
   production plan (160–200 pairs/cell) is adequately powered; the 16-pair
   pilot configuration was not — so null pilot results must not be read as
   equivalence.
7. **Report per-episode cost alongside accuracy** (Kapoor et al., 2024,
   arXiv:2407.01502 **[preprint]**) — `episode_cost_usd` makes this free.
8. **Scale context:** 160–200 pairs/cell meets or exceeds per-condition n
   in comparable agent benchmarks — τ-bench 50–115 tasks/domain
   (arXiv:2406.12045), ScienceAgentBench 102 (arXiv:2410.05080), GAIA 466
   total (arXiv:2311.12983) — which report no uncertainty at all
   (BetterBench, arXiv:2411.12990). Our CI reporting is a differentiator,
   not a baseline expectation (Card et al., EMNLP 2020, arXiv:2010.06595 for
   the power-reporting norm).
9. **Keep the held-out split free of any threshold or test selection.**

## Verification caveats

- **"80% adherence" as a convention is UNVERIFIED** — no primary source
  endorsing a universal 60%/80% fidelity cutoff was found; Dane & Schneider
  (1998) and Durlak & DuPre (2008) are real but must be cited only for
  "implementation level affects outcomes," never for a number.
- **Holm (1979) has no Crossref DOI**; the volume/pages (6(2):65–70) are the
  widely used citation but should be verified against a library record
  before the report — or substitute BH + Bonferroni as a bound.
- Newcombe (1998) has a legacy SICI DOI that some reference managers mangle;
  prefer Agresti & Min (2005) as the single paired-CI citation.
- MuSiQue-Full's unanswerable-question count could not be verified; don't
  state one.
- All zero-failure lower bounds and power/MDE numbers in this doc are
  computed (Clopper–Pearson / exact McNemar), not quoted from a paper.

## Implementation note 2026-11-22

Decision A is implemented on `feat/pre-calibration-scoring` (spec amendment
2026-11-22 §D). Engagement rates are reported unchanged and never exclude
episodes. `engagement_summary` adds k/n counts `relation_engaged`,
`report_turns` and `forced_abstain`, and `pool_engagement` sums them across
cells for the pooled claim. The interval slot is tagged
`clopper_pearson_one_sided_lower_95`. Decision B's statistics (Wilson, mid-p
McNemar, Newcombe, Holm) come from `src/eval/stats.py` (`feat/paired-statistics`,
merged into this branch). Every k/n in a report passes through one integration
point, `src/eval/report.py: _interval()`: Wilson 95% for rates, one-sided 95%
Clopper–Pearson lower bound for the engagement floors (per cell and pooled).
`--compare` reports the paired 2×2, exact and mid-p McNemar, the Newcombe
paired-difference CI and per-arm Wilson CIs. `python -m src.eval.contrasts`
applies Holm across the policy-vs-standard contrasts (spec amendment
2026-11-22, "Paired inference"). Re-scored pilot, pooled over all cells:
`relation_engaged` 128/128, `report_turns` 443/443.

## Erratum 2026-11-22 (power figure)

Recomputed with `src/eval/stats.mcnemar_power` (exact enumeration) and
checked by an independent script. The 85%-favoring figures reproduce:
mid-p 0.235 at 16 pairs and 0.601 at 32; exact 0.123 and 0.491. **The
"~65% favoring needs n≈100 for 80% power" figure does not.** At the same
π_d = 0.30, 80% mid-p power needs **287 pairs** (exact test: 306). About 100
holds only if n counts *discordant* pairs (82 at π_d = 1) or if π_d ≈ 0.85.

Mid-p power at the held-out size of **250 pairs per cell**:

| Discordant share favoring | π_d = 0.2 | π_d = 0.3 |
|---|---|---|
| 65% | 0.57 | 0.74 |
| 75% | 0.96 | 0.99 |

For the hard stratum (63 pairs), power is 0.17–0.24 at 65% favoring and
0.42–0.59 at 75%.

**Consequence.** The held-out matrix is adequately powered for moderate
directional effects (75/25), not for modest ones (65/35). The hard stratum is
powered only for large effects. A null result on the hard stratum must not be
read as equivalence. State the MDE this way in the paper. The decision itself
is unchanged.
