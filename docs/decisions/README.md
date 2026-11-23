# Pre-calibration decisions — 2026-11-22

Four team decisions were pending after the trial-pair pilot
(`trial-pair-pilot-2026-11-20.md`, Next section). On 2026-11-22 we ran a
literature review per decision (four parallel research agents), then an
independent verification agent re-checked every claim against its cited source
before anything here was frozen. Course constraints
(`course-requirements-2026.md`): workshop-level scope, report due Dec 4 2026.

| Doc | Decision | Status |
|---|---|---|
| [truncation-handling.md](truncation-handling.md) | Raise output cap to 8192; truncated episodes stay failures with a `truncated` status column | Accepted 2026-11-22; implemented (see Implementation note) |
| [scoring-rule.md](scoring-rule.md) | Lenient primary + strict secondary; support (all supporting paragraphs read) reported as a separate axis, never folded into the headline | Accepted 2026-11-22; implemented (see Implementation note) |
| [evidence-policy-forced-abstains.md](evidence-policy-forced-abstains.md) | Keep evidence/evidence_record contrast; report forced-abstain rate as its own axis; re-run render-controlled before attribution | Accepted 2026-11-22; implemented (see Implementation note) |
| [../pilot_results/production-audit-2026-11-22.md](../pilot_results/production-audit-2026-11-22.md#decision-keep-the-frozen-set-recommended-2026-11-22) | Keep `audit_20261122-035722` despite 1024-token judge truncation; report selection effect; fix cache/config before any future audit | Accepted 2026-11-22 |
| [../pilot_results/manual-audit-2026-11-23.md](../pilot_results/manual-audit-2026-11-23.md#decisions-accepted-2026-11-23) | Manual-audit gate on validity (Q1, Q2, Q4); Q3 descriptive; ignore reviewed contaminated aliases at scoring; keep degenerate pairs + sensitivity analysis | Accepted 2026-11-23 |
| [thresholds-and-statistics.md](thresholds-and-statistics.md) | Keep 0.5/0.8 engagement floors, reframed as pre-registered bounds (claim at pooled level); Wilson CIs, mid-p McNemar on twin pairs, Holm correction, stated MDE | Accepted 2026-11-22; implemented (see Implementation note) |
| [held-out-run-design-2026-11-23.md](held-out-run-design-2026-11-23.md) | Holm per model (2 families of 4); GLM primary model; core = standard/evidence/evidence_record, ablations = confidence + cap 8 on GLM; truncation diagnostic folded into calibration; controls now, calibration gated on audit; second rater before report | Accepted 2026-11-23 |

Each doc records the decision, the rationale, the citations it rests on, and
which citations could not be verified. Sources marked **[preprint]** were not
peer-reviewed at verification time; none of the decisions rests on a preprint
alone.

**Process note (for the report's method section).** The review was run before
looking at new pilot data (preregistration rationale: Nosek et al. 2018,
https://doi.org/10.1073/pnas.1708274114), and the scoring/threshold decisions
were frozen before calibration runs, so the held-out evaluation has no
researcher degrees of freedom in these choices (Simmons et al. 2011,
https://doi.org/10.1177/0956797611417632).
